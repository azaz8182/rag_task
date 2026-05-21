from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import Settings


class VectorStore:
    def __init__(self, settings: Settings) -> None:
        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(
        self,
        document_id: str,
        chunks: list[str],
        embeddings: list[list[float]],
        metadata_base: dict[str, Any],
    ) -> None:
        ids = [f"{document_id}_{i}" for i in range(len(chunks))]
        metadatas = [
            {
                **metadata_base,
                "document_id": document_id,
                "chunk_index": i,
                "is_deleted": False,
            }
            for i in range(len(chunks))
        ]
        self._collection.add(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    @staticmethod
    def _build_where_filter(
        *,
        document_id: str | None = None,
        file_type: str | None = None,
    ) -> dict[str, Any]:
        clauses: list[dict[str, Any]] = [{"is_deleted": {"$eq": False}}]
        if document_id:
            clauses.append({"document_id": {"$eq": document_id}})
        if file_type:
            clauses.append({"file_type": {"$eq": file_type}})
        return clauses[0] if len(clauses) == 1 else {"$and": clauses}

    def query(
        self,
        query_embedding: list[float],
        top_k: int,
        *,
        document_id: str | None = None,
        file_type: str | None = None,
    ) -> dict[str, Any]:
        where = self._build_where_filter(
            document_id=document_id,
            file_type=file_type,
        )

        return self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

    def soft_delete_document(self, document_id: str) -> int:
        """Mark all chunks for a document as deleted (vectors remain for audit/recovery)."""
        existing = self._collection.get(
            where={"document_id": document_id},
            include=["metadatas"],
        )
        if not existing["ids"]:
            return 0

        updated_metadatas = []
        for meta in existing["metadatas"]:
            updated = dict(meta)
            updated["is_deleted"] = True
            updated_metadatas.append(updated)

        self._collection.update(
            ids=existing["ids"],
            metadatas=updated_metadatas,
        )
        return len(existing["ids"])

    def hard_delete_document(self, document_id: str) -> None:
        existing = self._collection.get(where={"document_id": document_id})
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])


_vector_store: VectorStore | None = None


def get_vector_store(settings: Settings | None = None) -> VectorStore:
    global _vector_store
    if _vector_store is None:
        from app.config import get_settings

        _vector_store = VectorStore(settings or get_settings())
    return _vector_store
