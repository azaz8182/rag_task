# Architecture — Internal AI Knowledge Platform

## 1. High-Level Architecture

```
┌─────────────┐     HTTP      ┌────────────────────────────────────────────────────┐
│   Client    │──────────────▶│                    FastAPI (app.main)             │
│  (curl/SDK) │◀──────────────│  /documents  /query  /gateway/chat  /health       │
└─────────────┘               └────────────┬──────────────────┬──────────────────┘
                                             │                  │
                                BackgroundTasks│                  │
                                             ▼                  ▼
                              ┌────────────────────┐   ┌─────────────────┐
                              │ DocumentService    │   │  QueryService   │
                              │  ingest pipeline   │   │  semantic search│
                              └─────────┬──────────┘   └────────┬────────┘
                                        │                         │
                    ┌───────────────────┼─────────────────────────┤
                    ▼                   ▼                         ▼
           ┌──────────────┐    ┌─────────────────┐    ┌──────────────────┐
           │ uploads/     │    │ MetadataStore   │    │   VectorStore    │
           │ raw files    │    │ SQLite          │    │   ChromaDB       │
           └──────────────┘    │ docs/chunks/logs│    └──────────────────┘
                               └────────┬────────┘
                                        │
                                        ▼
                              ┌─────────────────┐
                              │ EmbeddingService│
                              │ all-MiniLM-L6-v2│
                              └─────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│ AI Gateway (POST /gateway/chat)                                              │
│   1. QueryService → retrieve top-K chunks (RAG context)                      │
│   2. GatewayService → OpenAI-compatible LLM (if OPENAI_API_KEY set)          │
│   3. Else retrieval-only summary for local/demo use                          │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 2. Upload Flow

```
POST /documents
    │
    ├─▶ Validate extension + size
    ├─▶ Save file → uploads/{document_id}_{filename}
    ├─▶ Insert SQLite row (status=processing)
    ├─▶ Return 202 { document_id, status: processing }
    │
    └─▶ BackgroundTask: process_document(document_id)
            │
            ├─▶ extract_text (PyPDF2 or UTF-8 read)
            ├─▶ chunk_text (500 / 50 overlap, code vs prose)
            ├─▶ embed_documents (SentenceTransformer)
            ├─▶ vector_store.add_chunks (ChromaDB)
            ├─▶ metadata_store.insert_chunks (previews)
            └─▶ update status=ready | failed
```

## 3. Query Flow

```
POST /query { query, top_k, document_id?, file_type? }
    │
    ├─▶ embed_query (same model as ingestion)
    ├─▶ ChromaDB.query(where: is_deleted=false + optional filters)
    ├─▶ Map distance → score (1 - distance)
    ├─▶ Insert query_logs row (latency, filters, result_count)
    └─▶ Return ranked { chunk, score, metadata }
```

## 3b. AI Gateway Flow

```
POST /gateway/chat { message, use_retrieval, filters... }
    │
    ├─▶ (optional) QueryService.search → context chunks
    ├─▶ Build prompt with context
    ├─▶ If OPENAI_API_KEY → POST /v1/chat/completions
    └─▶ Else return retrieval-only answer + context_chunks
```

## 3c. Ranking / Reranking

**Current (MVP):** Single-stage ranking by cosine similarity (`score = 1 - distance`).

**Future reranking:** Cross-encoder (e.g. `ms-marco-MiniLM`) on top-50 vector hits → rerank to top-5 for higher precision on code/documents.

## 4. Embedding Pipeline

| Step | Component | Output |
|------|-----------|--------|
| Normalize | `text_extractor` | Plain text string |
| Segment | `chunking.chunk_text` | List[str] length N |
| Encode | `EmbeddingService.embed_documents` | N × 384-d vectors |
| Persist | `VectorStore.add_chunks` | IDs `{doc_id}_{i}`, metadata |
| Query encode | `embed_query` | 1 × 384-d vector |
| Retrieve | Chroma cosine HNSW | top-K documents + distances |

Model load is lazy-singleton via `@lru_cache` on first upload or query.

## 5. Scaling Strategy

**Vertical (current):** One uvicorn worker; CPU-bound embedding serialized per process.

**Horizontal:**

1. Stateless API replicas behind load balancer
2. Shared Chroma server or managed vector DB (Pinecone, Weaviate, pgvector)
3. Object storage (S3) for `uploads/` instead of local disk
4. Worker pool for ingestion (Celery + Redis) replacing BackgroundTasks
5. Batch embedding (mini-batches of 32–64 chunks) for throughput

**100 developers:** ~GB-scale corpus; single node with persistent Chroma is practical.

## 6. Failure Handling

| Failure | Behavior |
|---------|----------|
| Invalid file type / size | HTTP 400 at upload |
| PDF parse error | `status=failed`, `error_message` in SQLite |
| Empty extraction | processing fails gracefully |
| Chroma/SQLite error | logged; HTTP 500 on query |
| Missing document on delete | HTTP 404 |
| Background task crash | document stays `processing`; manual re-upload |

Logging: structured timestamps via `logging` module at INFO/ERROR.

## 7. Caching Strategy

**Current:** No cache (simplicity).

**Recommended at scale:**

| Cache | Key | TTL |
|-------|-----|-----|
| Query results | hash(query + top_k + filters) | 5–15 min |
| Embedding model | process memory | lifetime |
| Document status | document_id | short, invalidate on update |

Invalidate cache entries on soft/hard delete for affected `document_id`.

## 8. Metadata Modeling

**SQLite `documents`**

- `document_id`, `filename`, `file_type`, `file_path`
- `status`: processing | ready | failed | deleted
- `chunk_count`, `error_message`, timestamps, `deleted_at`

**SQLite `chunks`**

- `chunk_id`, `document_id`, `chunk_index`, `preview` (first 200 chars)

**Chroma chunk metadata**

- `filename`, `document_id`, `file_type`, `chunk_index`, `is_deleted`

Vectors and full chunk text live in Chroma `documents` field.

## 9. Indexing Strategy

- One Chroma collection: `knowledge_chunks`
- ID format: `{document_id}_{chunk_index}` (idempotent per document)
- Cosine space HNSW (Chroma default for cosine)
- Metadata filters pre-filter deleted chunks before ANN search
- Re-index: hard-delete old IDs, re-run pipeline (future endpoint)

## 10. Future Improvements

- Durable job queue and retry with exponential backoff
- Cross-encoder reranking stage
- OCR pipeline for scanned PDFs
- Token-based chunking aligned to model context
- Hybrid search (BM25 + dense vectors)
- Hard-delete admin API and retention policies
- Prometheus metrics (ingest latency, query P99, chunk counts)
- API key auth middleware (described in sample docs)
