from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Internal AI Knowledge Platform"
    debug: bool = False

    base_dir: Path = Path(__file__).resolve().parent.parent
    uploads_dir: Path = base_dir / "uploads"
    chroma_dir: Path = base_dir / "chroma_db"
    metadata_db_path: Path = base_dir / "metadata.db"

    embedding_model: str = "all-MiniLM-L6-v2"
    chroma_collection: str = "knowledge_chunks"

    chunk_size: int = 500
    chunk_overlap: int = 50

    allowed_extensions: set[str] = {".pdf", ".txt", ".md", ".py"}
    max_upload_size_mb: int = 25

    # AI Gateway (OpenAI-compatible API)
    openai_api_key: str | None = None
    gateway_base_url: str = "https://api.openai.com/v1"
    gateway_model: str = "gpt-4o-mini"
    gateway_max_context_chunks: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
