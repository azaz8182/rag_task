from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    document_id: str | None = Field(
        default=None,
        description="Optional: restrict search to a single document",
    )
    file_type: str | None = Field(
        default=None,
        description="Optional: filter by extension e.g. .py, .pdf, .md",
    )


class ChunkMetadata(BaseModel):
    filename: str
    document_id: str
    file_type: str
    chunk_index: int


class QueryResultItem(BaseModel):
    chunk: str
    score: float
    metadata: ChunkMetadata


class QueryResponse(BaseModel):
    query: str
    results: list[QueryResultItem]
