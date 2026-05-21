# Internal AI Knowledge Platform

Production-style FastAPI backend for uploading documents and source code, indexing semantic chunks with `sentence-transformers`, and retrieving relevant context via ChromaDB vector search.

## Project Overview

Developers upload PDF, TXT, MD, or Python files. The API stores files locally, extracts text asynchronously, chunks content, generates embeddings (`all-MiniLM-L6-v2`), and stores vectors in ChromaDB. Natural-language queries return ranked chunks with metadata.

**No frontend** — REST APIs only.

## Architecture

```
Client → FastAPI → BackgroundTasks (ingest)
                 → SQLite (documents, chunks, query_logs)
                 → ChromaDB (vectors + chunk metadata)
                 → SentenceTransformer (embeddings)
                 → AI Gateway (/gateway/chat) → optional OpenAI-compatible LLM
```

See [architecture.md](architecture.md), [database.md](database.md), and [API.md](API.md) for full design deliverables.

## Setup

### Prerequisites

- Python 3.11+
- ~2 GB disk for embedding model (first run downloads `all-MiniLM-L6-v2`)

### Install

```bash
cd project
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

### Run

```bash
uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

Health check: `GET /health`

### Optional: sample PDF

Upload any text-based PDF, or generate one from the included markdown guide:

```bash
pip install fpdf2
python scripts/generate_sample_pdf.py
```

## API Documentation

### 1. Upload Document

`POST /documents` — `multipart/form-data`, field name `file`

**Supported types:** `.pdf`, `.txt`, `.md`, `.py`

**Response (202):**

```json
{
  "document_id": "8f2c1b4a-9e3d-4a1f-b2c8-1d4e5f6a7b8c",
  "filename": "api_design_guide.pdf",
  "status": "processing"
}
```

Processing runs in a **BackgroundTask**: extract → chunk → embed → store. Wait a few seconds before querying.

Check status: `GET /documents/{document_id}` → `status: ready`.

### 2. Semantic Query

`POST /query`

**Request:**

```json
{
  "query": "How does proxy failure handling work?",
  "top_k": 5,
  "document_id": null,
  "file_type": ".py"
}
```

Optional metadata filters: `document_id`, `file_type`. Each query is logged to SQLite `query_logs`.

**Response:**

```json
{
  "query": "How does proxy failure handling work?",
  "results": [
    {
      "chunk": "def report_failure(self, proxy: ProxyEndpoint...",
      "score": 0.87,
      "metadata": {
        "filename": "proxy_manager.py",
        "document_id": "...",
        "file_type": ".py",
        "chunk_index": 2
      }
    }
  ]
}
```

Scores are similarity values derived from Chroma cosine distance: `score ≈ 1 - distance`.

### 3. Delete Document

`DELETE /documents/{document_id}`

**Response:**

```json
{
  "message": "Document deleted successfully"
}
```

Uses **soft delete** by default (see below). Delete steps are isolated; partial failures are logged without failing the HTTP response when possible.

### 4. AI Gateway

`POST /gateway/chat` — centralized LLM access with RAG context from semantic search.

```json
{
  "message": "Explain proxy failure handling",
  "top_k": 5,
  "use_retrieval": true
}
```

Set `OPENAI_API_KEY` in `.env` for full LLM responses; without it, returns retrieval-only context (works offline).

## Chunking Strategy

| Parameter | Value |
|-----------|-------|
| Chunk size | 500 characters |
| Overlap | 50 characters |

Implementation: `app/utils/chunking.py`

- **PDF / TXT / MD:** paragraph-aware buffering, then sentence-friendly splits for long sections
- **Python (`.py`):** line-boundary aware chunks to preserve readability

## Embedding Lifecycle

1. **Upload** — file saved under `uploads/{document_id}_{filename}`
2. **Extract** — PyPDF2 for PDF; UTF-8 text for other types
3. **Chunk** — overlapping segments with type-specific logic
4. **Embed** — `SentenceTransformer("all-MiniLM-L6-v2")` encodes each chunk
5. **Store** — ChromaDB collection `knowledge_chunks` with metadata (`filename`, `document_id`, `file_type`, `chunk_index`, `is_deleted`)
6. **Query** — query string embedded with the same model; cosine similarity search returns top-K

## Vector Search

- Engine: ChromaDB persistent client (`chroma_db/`)
- Space: cosine (HNSW index)
- Filtering: `is_deleted`, optional `document_id`, `file_type`
- Ranking: cosine similarity (`score ≈ 1 - distance`); cross-encoder reranking noted as future improvement in [architecture.md](architecture.md)

## Scaling Strategy

| Stage | Approach |
|-------|----------|
| ~100 developers | Single FastAPI process, BackgroundTasks, local Chroma + SQLite |
| Growth | Dedicated worker queue (Celery/RQ), object storage for uploads, managed vector DB |
| High QPS | Cache frequent queries (Redis), read replicas, batch embedding |

## Soft Delete vs Hard Delete

| | Soft delete (default) | Hard delete |
|---|----------------------|-------------|
| API | `DELETE /documents/{id}` | Not exposed; internal `hard=True` in service |
| Metadata | `status=deleted`, `deleted_at` set in SQLite | Row removed |
| Vectors | `is_deleted=true` in Chroma metadata; excluded from queries | IDs deleted from collection |
| Files | Kept on disk | Removed from `uploads/` |
| Use case | Audit, recovery, compliance | GDPR erasure, storage reclamation |

Soft delete keeps vectors for potential re-index or audit while ensuring deleted content never appears in search results.

## Example Requests

### Upload PDF (curl)

```bash
curl -X POST "http://127.0.0.1:8000/documents" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@samples/api_design_guide.pdf"
```

### Upload Python

```bash
curl -X POST "http://127.0.0.1:8000/documents" \
  -F "file=@samples/proxy_manager.py"
```

### Query — PDF / API design

```bash
curl -X POST "http://127.0.0.1:8000/query" \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"How does the upload API authenticate requests?\", \"top_k\": 5}"
```

Expected: chunks mentioning `X-API-Key`, rate limiting, or `POST /documents` from the design guide.

### Query — Python / proxy logic

```bash
curl -X POST "http://127.0.0.1:8000/query" \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"What happens when a proxy fails repeatedly?\", \"top_k\": 5}"
```

Expected: chunks about `report_failure`, quarantine, `max_failures`, and `disabled` proxies.

## Semantic Retrieval Examples

| Source file | Example query | Expected topic |
|-------------|---------------|----------------|
| `api_design_guide.pdf` | "What rate limit applies per API key?" | 100 requests/minute |
| `api_design_guide.md` | "Describe the background upload flow" | validate → save → chunk → embed |
| `proxy_manager.py` | "How does proxy rotation work?" | round-robin `get_next_proxy` |
| `proxy_manager.py` | "How are failed proxies recovered?" | cooldown quarantine release |

## Tradeoffs and Assumptions

- **BackgroundTasks** are in-process; not durable across restarts (acceptable for local/demo; use a job queue in production).
- **Single embedding model** keeps ops simple; multilingual or code-specific models would improve some queries.
- **Character-based chunking** is simple and predictable; token-based chunking may align better with model limits at scale.
- **Chroma metadata** stores scalar fields only; large payloads live in chunk `documents`.
- **First query** after startup loads the transformer model (10–30s depending on hardware).
- **PDF quality** depends on text extraction; scanned images without OCR are not supported.

## Submission Deliverables (assignment alignment)

| Deliverable | Location |
|-------------|----------|
| Architecture diagram & flows | [architecture.md](architecture.md) |
| API specification | [API.md](API.md) + `/docs` |
| Database schema design | [database.md](database.md) |
| Scaling & tradeoffs | README + architecture.md |
| Runnable implementation | `app/` |

## Project Structure

```
project/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── db/           # SQLite + ChromaDB
│   ├── routes/       # documents, query, gateway
│   ├── schemas/      # Pydantic models
│   ├── services/     # business logic
│   └── utils/        # chunking, extraction
├── uploads/
├── chroma_db/
├── samples/
├── requirements.txt
├── README.md
├── architecture.md
├── database.md
├── API.md
└── .env.example
```
