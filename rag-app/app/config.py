"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Multimodal RAG service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "multimodal-rag"
    app_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    rag_provider: Literal["local", "openai", "gemini"] = "local"
    api_key: str = ""

    data_dir: Path = Field(default=Path("./data"))
    faiss_index_dir: Path = Field(default=Path("./data/faiss_index"))
    upload_dir: Path = Field(default=Path("./data/uploads"))

    embedding_dim: int = Field(default=384, ge=64, le=4096)
    chunk_size: int = Field(default=500, ge=50, le=8000)
    chunk_overlap: int = Field(default=80, ge=0, le=2000)
    top_k_default: int = Field(default=4, ge=1, le=20)
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024)

    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embed_model: str = "text-embedding-3-small"
    openai_base_url: str = "https://api.openai.com/v1"

    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-2.0-flash"
    gemini_embed_model: str = "text-embedding-004"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    allow_fault_injection: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
