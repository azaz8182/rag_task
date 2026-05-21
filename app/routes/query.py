import logging

from fastapi import APIRouter, HTTPException

from app.schemas.query import QueryRequest, QueryResponse
from app.services.query_service import get_query_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["query"])


@router.post("/query", response_model=QueryResponse)
async def semantic_query(request: QueryRequest) -> QueryResponse:
    try:
        return get_query_service().search(request)
    except Exception as exc:
        logger.exception("Query failed")
        raise HTTPException(status_code=500, detail="Search failed") from exc
