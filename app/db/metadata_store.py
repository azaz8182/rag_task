import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.config import Settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MetadataStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    chunk_count INTEGER DEFAULT 0,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    deleted_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    preview TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(document_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS query_logs (
                    log_id TEXT PRIMARY KEY,
                    query_text TEXT NOT NULL,
                    top_k INTEGER NOT NULL,
                    document_id_filter TEXT,
                    file_type_filter TEXT,
                    result_count INTEGER NOT NULL,
                    latency_ms INTEGER,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_query_logs_created_at ON query_logs(created_at)"
            )

    def create_document(
        self,
        filename: str,
        file_type: str,
        file_path: str,
        *,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        doc_id = document_id or str(uuid4())
        now = _utc_now()
        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    document_id, filename, file_type, file_path,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'processing', ?, ?)
                """,
                (doc_id, filename, file_type, file_path, now, now),
            )
        return self.get_document(doc_id)

    def update_document(
        self,
        document_id: str,
        *,
        status: str | None = None,
        chunk_count: int | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any] | None:
        fields: list[str] = ["updated_at = ?"]
        values: list[Any] = [_utc_now()]

        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if chunk_count is not None:
            fields.append("chunk_count = ?")
            values.append(chunk_count)
        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)

        values.append(document_id)
        with self._connection() as conn:
            conn.execute(
                f"UPDATE documents SET {', '.join(fields)} WHERE document_id = ?",
                values,
            )
        return self.get_document(document_id)

    def soft_delete_document(self, document_id: str) -> bool:
        now = _utc_now()
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE documents
                SET status = 'deleted', deleted_at = ?, updated_at = ?
                WHERE document_id = ? AND deleted_at IS NULL
                """,
                (now, now, document_id),
            )
            return cursor.rowcount > 0

    def hard_delete_document(self, document_id: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "DELETE FROM chunks WHERE document_id = ?",
                (document_id,),
            )
            conn.execute(
                "DELETE FROM documents WHERE document_id = ?",
                (document_id,),
            )

    def delete_chunks(self, document_id: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "DELETE FROM chunks WHERE document_id = ?",
                (document_id,),
            )

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        return dict(row) if row else None

    def log_query(
        self,
        query_text: str,
        top_k: int,
        result_count: int,
        *,
        document_id_filter: str | None = None,
        file_type_filter: str | None = None,
        latency_ms: int | None = None,
    ) -> str:
        log_id = str(uuid4())
        now = _utc_now()
        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO query_logs (
                    log_id, query_text, top_k, document_id_filter,
                    file_type_filter, result_count, latency_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log_id,
                    query_text,
                    top_k,
                    document_id_filter,
                    file_type_filter,
                    result_count,
                    latency_ms,
                    now,
                ),
            )
        return log_id

    def insert_chunks(
        self,
        document_id: str,
        chunk_previews: list[str],
    ) -> None:
        now = _utc_now()
        with self._connection() as conn:
            for index, preview in enumerate(chunk_previews):
                conn.execute(
                    """
                    INSERT INTO chunks (chunk_id, document_id, chunk_index, preview, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (str(uuid4()), document_id, index, preview[:200], now),
                )


_metadata_store: MetadataStore | None = None


def get_metadata_store(settings: Settings | None = None) -> MetadataStore:
    global _metadata_store
    if _metadata_store is None:
        from app.config import get_settings

        cfg = settings or get_settings()
        cfg.metadata_db_path.parent.mkdir(parents=True, exist_ok=True)
        _metadata_store = MetadataStore(cfg.metadata_db_path)
    return _metadata_store
