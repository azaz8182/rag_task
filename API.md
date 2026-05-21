# API Specification

Base URL: `http://127.0.0.1:8000`  
Interactive docs: `/docs`

## Health

### `GET /health`

```json
{ "status": "ok" }
```

---

## Documents

### `POST /documents`

Upload a file for async indexing.

- **Content-Type:** `multipart/form-data`
- **Field:** `file`
- **Types:** `.pdf`, `.txt`, `.md`, `.py`
- **Response:** `202 Accepted`

```json
{
  "document_id": "uuid",
  "filename": "example.py",
  "status": "processing"
}
```

### `GET /documents/{document_id}`

Check processing status.

```json
{
  "document_id": "uuid",
  "filename": "example.py",
  "file_type": ".py",
  "status": "ready",
  "chunk_count": 17,
  "error_message": null,
  "created_at": "2026-05-21T08:00:00+00:00",
  "updated_at": "2026-05-21T08:00:05+00:00",
  "deleted_at": null
}
```

### `DELETE /documents/{document_id}`

Soft-delete document (metadata + vector flags). Partial step failures are logged but do not fail the HTTP response when metadata is updated.

```json
{ "message": "Document deleted successfully" }
```

---

## Semantic Search

### `POST /query`

Retrieve ranked chunks by natural language similarity.

**Request:**

```json
{
  "query": "How does proxy failure handling work?",
  "top_k": 5,
  "document_id": null,
  "file_type": ".py"
}
```

| Field | Required | Description |
|-------|----------|-------------|
| query | yes | Natural language question |
| top_k | no | Default 5, max 50 |
| document_id | no | Limit to one document |
| file_type | no | Filter e.g. `.pdf`, `.py` |

**Response:**

```json
{
  "query": "...",
  "results": [
    {
      "chunk": "code or text excerpt",
      "score": 0.46,
      "metadata": {
        "filename": "proxy_manager.py",
        "document_id": "uuid",
        "file_type": ".py",
        "chunk_index": 2
      }
    }
  ]
}
```

Each query is written to `query_logs` in SQLite.

---

## AI Gateway

Centralized LLM access with optional RAG context.

### `POST /gateway/chat`

**Request:**

```json
{
  "message": "Explain proxy failure handling in our codebase",
  "top_k": 5,
  "document_id": null,
  "file_type": ".py",
  "use_retrieval": true
}
```

**Response (without `OPENAI_API_KEY`):**

```json
{
  "message": "[Retrieval-only mode ...] Relevant context...",
  "model": "retrieval-only",
  "context_chunks": [ "...QueryResultItem..." ],
  "retrieval_used": true,
  "llm_used": false
}
```

**Response (with `OPENAI_API_KEY`):**

```json
{
  "message": "LLM-generated answer using retrieved context",
  "model": "gpt-4o-mini",
  "context_chunks": [ "..." ],
  "retrieval_used": true,
  "llm_used": true
}
```

**Errors:** `502` when upstream LLM fails.

---

## Error Codes

| Code | When |
|------|------|
| 400 | Invalid upload type/size |
| 404 | Unknown document |
| 500 | Internal processing error |
| 502 | AI Gateway upstream failure |
