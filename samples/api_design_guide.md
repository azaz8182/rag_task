# Internal API Design Guide

## Overview

The Internal AI Knowledge Platform exposes REST APIs for document ingestion and semantic search.
This guide describes authentication, upload flow, and operational constraints for service teams.

## Authentication

All API requests require an `X-API-Key` header. Keys are scoped per team and rotated quarterly.
Rate limiting applies at 100 requests per minute per key. Exceeded limits return HTTP 429.

## Upload API Design

`POST /documents` accepts PDF, TXT, MD, and PY files.

The upload flow:

1. Validate file extension and size
2. Persist the raw file under `uploads/`
3. Return `document_id` immediately with status `processing`
4. Background worker extracts text, chunks content, generates embeddings
5. Vectors and metadata are stored in ChromaDB; status becomes `ready`

Clients should poll document status or retry queries after a short delay while processing completes.

## Query API Design

`POST /query` accepts a natural language question and `top_k` (default 5).

The service embeds the query with `all-MiniLM-L6-v2`, runs cosine similarity search in ChromaDB,
and returns ranked chunks with filename and document identifiers in metadata.

Optional filters: `document_id`, `file_type`. Queries are audited in `query_logs`.

## AI Gateway

`POST /gateway/chat` provides centralized LLM access. It retrieves context via semantic search,
then calls an OpenAI-compatible API when `OPENAI_API_KEY` is configured.

## Error Handling

- Invalid file types return HTTP 400
- Missing documents return HTTP 404 on delete
- Processing failures set document status to `failed` with an error message in metadata store

## Scaling Notes

For ~100 developers, a single API instance with background tasks is sufficient.
Horizontal scaling would separate upload workers and shared vector storage.
