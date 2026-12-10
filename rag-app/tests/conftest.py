"""Shared pytest fixtures with isolated temporary storage."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_name="multimodal-rag-test",
        environment="test",
        rag_provider="local",
        api_key="",
        data_dir=tmp_path / "data",
        faiss_index_dir=tmp_path / "data" / "faiss_index",
        upload_dir=tmp_path / "data" / "uploads",
        embedding_dim=128,
        chunk_size=200,
        chunk_overlap=30,
        allow_fault_injection=False,
    )


@pytest.fixture()
def client(test_settings: Settings):
    app = create_app(settings_override=test_settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_client(tmp_path: Path):
    settings = Settings(
        app_name="multimodal-rag-auth-test",
        environment="test",
        rag_provider="local",
        api_key="super-secret-test-key",
        data_dir=tmp_path / "data",
        faiss_index_dir=tmp_path / "data" / "faiss_index",
        upload_dir=tmp_path / "data" / "uploads",
        embedding_dim=128,
        allow_fault_injection=False,
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as test_client:
        yield test_client
