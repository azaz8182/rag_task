import logging
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.config import Settings
from app.db.metadata_store import MetadataStore, get_metadata_store
from app.db.vector_store import VectorStore, get_vector_store
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.utils.chunking import chunk_text
from app.utils.text_extractor import TextExtractionError, extract_text

logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(
        self,
        settings: Settings,
        metadata_store: MetadataStore,
        vector_store: VectorStore,
        embedding_service: EmbeddingService,
    ) -> None:
        self.settings = settings
        self.metadata = metadata_store
        self.vectors = vector_store
        self.embeddings = embedding_service
        self.settings.uploads_dir.mkdir(parents=True, exist_ok=True)

    def validate_upload(self, filename: str, size_bytes: int) -> str:
        suffix = Path(filename).suffix.lower()
        if suffix not in self.settings.allowed_extensions:
            raise ValueError(
                f"Unsupported file type '{suffix}'. "
                f"Allowed: {', '.join(sorted(self.settings.allowed_extensions))}"
            )
        max_bytes = self.settings.max_upload_size_mb * 1024 * 1024
        if size_bytes > max_bytes:
            raise ValueError(
                f"File exceeds maximum size of {self.settings.max_upload_size_mb} MB"
            )
        return suffix

    async def save_upload(self, file: UploadFile) -> tuple[str, Path, str]:
        content = await file.read()
        if not file.filename:
            raise ValueError("Filename is required")

        file_type = self.validate_upload(file.filename, len(content))
        document_id = str(uuid4())
        safe_name = Path(file.filename).name
        dest = self.settings.uploads_dir / f"{document_id}_{safe_name}"
        dest.write_bytes(content)

        self.metadata.create_document(
            filename=safe_name,
            file_type=file_type,
            file_path=str(dest),
            document_id=document_id,
        )
        return document_id, dest, file_type

    def process_document(self, document_id: str) -> None:
        doc = self.metadata.get_document(document_id)
        if not doc:
            logger.error("Document %s not found for processing", document_id)
            return

        file_path = Path(doc["file_path"])
        file_type = doc["file_type"]

        try:
            text = extract_text(file_path, file_type)
            is_code = file_type == ".py"
            chunks = chunk_text(
                text,
                chunk_size=self.settings.chunk_size,
                overlap=self.settings.chunk_overlap,
                is_code=is_code,
            )
            if not chunks:
                raise TextExtractionError("No content to index after chunking")

            vectors = self.embeddings.embed_documents(chunks)
            self.vectors.add_chunks(
                document_id=document_id,
                chunks=chunks,
                embeddings=vectors,
                metadata_base={
                    "filename": doc["filename"],
                    "file_type": file_type,
                },
            )
            self.metadata.delete_chunks(document_id)
            self.metadata.insert_chunks(document_id, chunks)
            self.metadata.update_document(
                document_id,
                status="ready",
                chunk_count=len(chunks),
            )
            logger.info(
                "Indexed document %s (%s) with %d chunks",
                document_id,
                doc["filename"],
                len(chunks),
            )
        except Exception as exc:
            logger.exception("Failed to process document %s", document_id)
            self.metadata.update_document(
                document_id,
                status="failed",
                error_message=str(exc),
            )

    def delete_document(self, document_id: str, *, hard: bool = False) -> bool:
        doc = self.metadata.get_document(document_id)
        if not doc:
            return False
        if doc.get("deleted_at") and not hard:
            return True

        errors: list[str] = []
        if hard:
            try:
                self.vectors.hard_delete_document(document_id)
            except Exception as exc:
                errors.append(f"vector hard delete: {exc}")
                logger.exception("Hard delete vectors failed for %s", document_id)
            try:
                self.metadata.hard_delete_document(document_id)
            except Exception as exc:
                errors.append(f"metadata hard delete: {exc}")
                logger.exception("Hard delete metadata failed for %s", document_id)
            try:
                file_path = Path(doc["file_path"])
                if file_path.exists():
                    file_path.unlink()
            except Exception as exc:
                errors.append(f"file delete: {exc}")
                logger.exception("File delete failed for %s", document_id)
        else:
            try:
                self.vectors.soft_delete_document(document_id)
            except Exception as exc:
                errors.append(f"vector soft delete: {exc}")
                logger.exception("Soft delete vectors failed for %s", document_id)
            try:
                self.metadata.soft_delete_document(document_id)
            except Exception as exc:
                errors.append(f"metadata soft delete: {exc}")
                logger.exception("Soft delete metadata failed for %s", document_id)

        if errors:
            logger.warning(
                "Partial delete for %s (%s): %s",
                document_id,
                "hard" if hard else "soft",
                "; ".join(errors),
            )
        else:
            logger.info(
                "%s delete for document %s",
                "Hard" if hard else "Soft",
                document_id,
            )
        return True


def get_document_service(settings: Settings | None = None) -> DocumentService:
    from app.config import get_settings

    cfg = settings or get_settings()
    return DocumentService(
        settings=cfg,
        metadata_store=get_metadata_store(cfg),
        vector_store=get_vector_store(cfg),
        embedding_service=get_embedding_service(),
    )
