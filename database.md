# Database Design — Internal AI Knowledge Platform

## Overview

Hybrid storage for ~100 internal developers:

| Layer | Technology | Purpose |
|-------|------------|---------|
| Relational metadata | SQLite (`metadata.db`) | Documents, chunk previews, query audit logs |
| Vector store | ChromaDB (`chroma_db/`) | Embeddings + full chunk text + search metadata |
| Object storage | Local `uploads/` | Raw uploaded files |

## Entity Relationship (logical)

```
documents (1) ──< chunks
     │
     └── referenced by Chroma vectors (document_id in metadata)

query_logs (standalone audit)
```

## SQLite Schema

### `documents`

| Column | Type | Description |
|--------|------|-------------|
| document_id | TEXT PK | UUID |
| filename | TEXT | Original name |
| file_type | TEXT | `.pdf`, `.py`, etc. |
| file_path | TEXT | Path under `uploads/` |
| status | TEXT | `processing`, `ready`, `failed`, `deleted` |
| chunk_count | INTEGER | Chunks indexed |
| error_message | TEXT | Set when `status=failed` |
| created_at | TEXT ISO | Upload time |
| updated_at | TEXT ISO | Last change |
| deleted_at | TEXT ISO | Soft delete timestamp |

**Index:** `idx_documents_status` on `status`

### `chunks`

| Column | Type | Description |
|--------|------|-------------|
| chunk_id | TEXT PK | UUID |
| document_id | TEXT FK | Parent document |
| chunk_index | INTEGER | Order in document |
| preview | TEXT | First 200 chars |
| created_at | TEXT ISO | Insert time |

**Index:** `idx_chunks_document_id` on `document_id`

### `query_logs`

| Column | Type | Description |
|--------|------|-------------|
| log_id | TEXT PK | UUID |
| query_text | TEXT | User query |
| top_k | INTEGER | Requested K |
| document_id_filter | TEXT | Optional filter |
| file_type_filter | TEXT | Optional filter |
| result_count | INTEGER | Chunks returned |
| latency_ms | INTEGER | End-to-end search ms |
| created_at | TEXT ISO | Query time |

**Index:** `idx_query_logs_created_at` on `created_at`

## ChromaDB (embeddings)

**Collection:** `knowledge_chunks`

| Field | Description |
|-------|-------------|
| id | `{document_id}_{chunk_index}` |
| embedding | 384-d float vector (`all-MiniLM-L6-v2`) |
| document | Full chunk text |
| metadata.filename | Source filename |
| metadata.document_id | SQLite FK |
| metadata.file_type | Extension |
| metadata.chunk_index | int |
| metadata.is_deleted | bool — soft delete flag |

**Index:** HNSW cosine similarity (Chroma-managed)

## Query Patterns

| Pattern | Store | Example |
|---------|-------|---------|
| Upload status | SQLite | `GET /documents/{id}` |
| Semantic search | Chroma | `POST /query` with optional filters |
| Audit analytics | SQLite | `SELECT * FROM query_logs ORDER BY created_at DESC` |
| List chunks for doc | SQLite + Chroma | `chunks` table + `get(where document_id)` |
| Active vectors only | Chroma | `where is_deleted = false` |

## Metadata Modeling

- **Document-level** fields live in SQLite (source of truth for lifecycle).
- **Chunk-level** search fields duplicated in Chroma for filter + retrieval.
- **Soft delete:** SQLite `status=deleted` + Chroma `is_deleted=true` (keeps audit trail).
- **Hard delete:** removes SQLite rows, Chroma IDs, and file on disk.

## Indexing Strategy

1. SQLite B-tree indexes on foreign keys and `query_logs.created_at` for admin queries.
2. Chroma HNSW index on embeddings for approximate nearest neighbor search.
3. Chroma metadata indexes on `document_id`, `file_type`, `is_deleted` for pre-filtering.

## Partitioning (at scale)

| Scale | Strategy |
|-------|----------|
| Current | Single SQLite file + single Chroma collection |
| Growth | Shard Chroma by `team_id` or hash(document_id) |
| Query logs | Partition `query_logs` monthly into separate tables or warehouse |

## Caching

| Data | Cache | Invalidation |
|------|-------|----------------|
| Query results | Redis (future) | TTL 5–15 min; invalidate on document delete |
| Embedding model | In-process singleton | Process lifetime |
| Document status | Optional short TTL | On upload complete / delete |

## Embeddings Lifecycle

1. **Ingest:** chunk text → `SentenceTransformer.encode` → Chroma `add`
2. **Query:** query text → same model → Chroma `query`
3. **Delete soft:** metadata flag only
4. **Delete hard:** `collection.delete(ids)`

See [architecture.md](architecture.md) for pipeline diagrams.
