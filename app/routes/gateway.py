import logging

from fastapi import APIRouter, HTTPException

from app.schemas.gateway import GatewayChatRequest, GatewayChatResponse
from app.services.gateway_service import get_gateway_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/gateway", tags=["ai-gateway"])


@router.post("/chat", response_model=GatewayChatResponse)
async def gateway_chat(request: GatewayChatRequest) -> GatewayChatResponse:
    try:
        return get_gateway_service().chat(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Gateway chat failed")
        raise HTTPException(status_code=500, detail="Gateway request failed") from exc
