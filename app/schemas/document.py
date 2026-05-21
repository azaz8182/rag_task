from typing import Literal

from pydantic import BaseModel, Field


DocumentStatus = Literal["processing", "ready", "failed", "deleted"]


class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus = "processing"


class DocumentDeleteResponse(BaseModel):
    message: str = "Document deleted successfully"


class DocumentDetailResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    status: DocumentStatus
    chunk_count: int = 0
    error_message: str | None = None
    created_at: str
    updated_at: str
    deleted_at: str | None = None
