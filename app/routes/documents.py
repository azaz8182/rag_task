import logging

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentDetailResponse,
    DocumentUploadResponse,
)
from app.db.metadata_store import get_metadata_store
from app.services.document_service import get_document_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentUploadResponse, status_code=202)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> DocumentUploadResponse:
    service = get_document_service()
    try:
        document_id, _, _ = await service.save_upload(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Upload failed")
        raise HTTPException(status_code=500, detail="Failed to save upload") from exc

    background_tasks.add_task(service.process_document, document_id)
    return DocumentUploadResponse(
        document_id=document_id,
        filename=file.filename or "unknown",
        status="processing",
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(document_id: str) -> DocumentDetailResponse:
    doc = get_metadata_store().get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentDetailResponse(
        document_id=doc["document_id"],
        filename=doc["filename"],
        file_type=doc["file_type"],
        status=doc["status"],
        chunk_count=doc.get("chunk_count") or 0,
        error_message=doc.get("error_message"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
        deleted_at=doc.get("deleted_at"),
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
async def delete_document(document_id: str) -> DocumentDeleteResponse:
    service = get_document_service()
    deleted = service.delete_document(document_id, hard=False)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentDeleteResponse()
