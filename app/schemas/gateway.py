from pydantic import BaseModel, Field

from app.schemas.query import QueryResultItem


class GatewayChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_id: str | None = Field(default=None)
    file_type: str | None = Field(default=None)
    use_retrieval: bool = Field(
        default=True,
        description="When true, inject semantically retrieved chunks as context",
    )


class GatewayChatResponse(BaseModel):
    message: str
    model: str
    context_chunks: list[QueryResultItem] = Field(default_factory=list)
    retrieval_used: bool = True
    llm_used: bool = False
