import logging

import httpx

from app.config import Settings
from app.schemas.gateway import GatewayChatRequest, GatewayChatResponse
from app.schemas.query import QueryRequest
from app.services.query_service import QueryService

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an internal assistant for developers. Answer using the provided "
    "context from uploaded documents and code. If context is insufficient, say so."
)


class GatewayService:
    def __init__(self, settings: Settings, query_service: QueryService) -> None:
        self.settings = settings
        self.query_service = query_service

    def chat(self, request: GatewayChatRequest) -> GatewayChatResponse:
        context_chunks = []
        context_text = ""

        if request.use_retrieval:
            search = self.query_service.search(
                QueryRequest(
                    query=request.message,
                    top_k=min(request.top_k, self.settings.gateway_max_context_chunks),
                    document_id=request.document_id,
                    file_type=request.file_type,
                )
            )
            context_chunks = search.results
            if context_chunks:
                parts = []
                for i, item in enumerate(context_chunks, start=1):
                    parts.append(
                        f"[{i}] ({item.metadata.filename}, score={item.score})\n{item.chunk}"
                    )
                context_text = "\n\n".join(parts)

        if not self.settings.openai_api_key:
            reply = self._fallback_reply(request.message, context_text)
            return GatewayChatResponse(
                message=reply,
                model="retrieval-only",
                context_chunks=context_chunks,
                retrieval_used=request.use_retrieval,
                llm_used=False,
            )

        reply = self._call_llm(request.message, context_text)
        return GatewayChatResponse(
            message=reply,
            model=self.settings.gateway_model,
            context_chunks=context_chunks,
            retrieval_used=request.use_retrieval,
            llm_used=True,
        )

    def _fallback_reply(self, message: str, context_text: str) -> str:
        if not context_text:
            return (
                "No relevant context found in the knowledge base. "
                "Upload documents first, or set OPENAI_API_KEY in .env to enable LLM responses."
            )
        return (
            f"[Retrieval-only mode — set OPENAI_API_KEY for full LLM answers]\n\n"
            f"Question: {message}\n\n"
            f"Relevant context from knowledge base:\n\n{context_text}"
        )

    def _call_llm(self, message: str, context_text: str) -> str:
        user_content = message
        if context_text:
            user_content = f"Context:\n{context_text}\n\nQuestion: {message}"

        payload = {
            "model": self.settings.gateway_model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.settings.gateway_base_url.rstrip('/')}/chat/completions"

        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            logger.exception("AI Gateway LLM call failed")
            raise RuntimeError(f"AI Gateway request failed: {exc}") from exc


def get_gateway_service(settings: Settings | None = None) -> GatewayService:
    from app.config import get_settings
    from app.services.query_service import get_query_service

    cfg = settings or get_settings()
    return GatewayService(cfg, get_query_service(cfg))
