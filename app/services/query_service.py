import logging
import time

from app.config import Settings
from app.db.metadata_store import MetadataStore, get_metadata_store
from app.db.vector_store import VectorStore, get_vector_store
from app.schemas.query import ChunkMetadata, QueryRequest, QueryResponse, QueryResultItem
from app.services.embedding_service import EmbeddingService, get_embedding_service

logger = logging.getLogger(__name__)


class QueryService:
    def __init__(
        self,
        vector_store: VectorStore,
        embedding_service: EmbeddingService,
        metadata_store: MetadataStore,
    ) -> None:
        self.vectors = vector_store
        self.embeddings = embedding_service
        self.metadata = metadata_store

    def search(self, request: QueryRequest) -> QueryResponse:
        started = time.perf_counter()
        query_embedding = self.embeddings.embed_query(request.query)
        raw = self.vectors.query(
            query_embedding=query_embedding,
            top_k=request.top_k,
            document_id=request.document_id,
            file_type=request.file_type,
        )

        results: list[QueryResultItem] = []
        documents = raw.get("documents", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]
        distances = raw.get("distances", [[]])[0]

        for chunk, meta, distance in zip(documents, metadatas, distances):
            if not chunk or not meta:
                continue
            score = round(max(0.0, 1.0 - float(distance)), 4)
            results.append(
                QueryResultItem(
                    chunk=chunk,
                    score=score,
                    metadata=ChunkMetadata(
                        filename=str(meta.get("filename", "")),
                        document_id=str(meta.get("document_id", "")),
                        file_type=str(meta.get("file_type", "")),
                        chunk_index=int(meta.get("chunk_index", 0)),
                    ),
                )
            )

        latency_ms = int((time.perf_counter() - started) * 1000)
        self.metadata.log_query(
            request.query,
            request.top_k,
            len(results),
            document_id_filter=request.document_id,
            file_type_filter=request.file_type,
            latency_ms=latency_ms,
        )
        logger.info(
            "Query '%s' returned %d results in %dms",
            request.query[:80],
            len(results),
            latency_ms,
        )
        return QueryResponse(query=request.query, results=results)


def get_query_service(settings: Settings | None = None) -> QueryService:
    from app.config import get_settings

    cfg = settings or get_settings()
    return QueryService(
        vector_store=get_vector_store(cfg),
        embedding_service=get_embedding_service(),
        metadata_store=get_metadata_store(cfg),
    )
