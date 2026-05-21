# Assignment Checklist — System Design Requirements

Use this when submitting the repo or folder to the hiring team.

## Required deliverables

| # | Requirement | Location |
|---|-------------|----------|
| 1 | System architecture diagram | [architecture.md](architecture.md) |
| 2 | API design / specification | [API.md](API.md) + Swagger `/docs` |
| 3 | Database schema design | [database.md](database.md) |
| 4 | Scaling strategy | [README.md](README.md), [architecture.md](architecture.md) |
| 5 | Assumptions / tradeoffs | [README.md](README.md) |
| 6 | Runnable implementation | `app/`, [requirements.txt](requirements.txt) |

## Platform capabilities (assignment overview)

| Capability | Implemented |
|------------|-------------|
| Upload documents/code | `POST /documents` |
| Query with natural language | `POST /query` |
| Delete documents | `DELETE /documents/{id}` |
| Semantic search | ChromaDB + sentence-transformers |
| AI Gateway (centralized LLM) | `POST /gateway/chat` |
| ~100 developers (scaling doc) | README + architecture |

## Part 1 — Document APIs

| API | Endpoint | Status |
|-----|----------|--------|
| Upload | `POST /documents` | Yes — async BackgroundTasks |
| Query | `POST /query` | Yes — top-K, metadata filters, query logs |
| Delete | `DELETE /documents/{id}` | Yes — soft delete + partial failure handling |
| Status (bonus) | `GET /documents/{id}` | Yes |

## Part 2 — Semantic search

| Topic | Documented | Implemented |
|-------|------------|-------------|
| Query embeddings | architecture.md | Yes |
| Vector similarity | architecture.md | Yes (Chroma cosine) |
| Top-K | API.md | Yes |
| Metadata filtering | API.md | `document_id`, `file_type`, `is_deleted` |
| Chunking strategy | README, database.md | 500 / 50, prose vs code |
| Embedding lifecycle | README | Yes |
| Vector DB choice | database.md | ChromaDB |
| Ranking / reranking | architecture.md | Similarity now; reranking as future |
| Failure handling | architecture.md | Yes |

## Part 3 — Database design

| Entity | Storage |
|--------|---------|
| Documents | SQLite `documents` |
| Chunks | SQLite `chunks` + Chroma documents |
| Embeddings | Chroma vectors |
| Query logs | SQLite `query_logs` |

## What NOT to commit (see `.gitignore`)

- `.env` (secrets)
- `.venv/`
- `uploads/` (test uploads)
- `chroma_db/` (local index)
- `metadata.db` (local SQLite)

## Quick demo for reviewers

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Upload `samples/proxy_manager.py` → wait for `ready` → `POST /query` in `/docs`.
