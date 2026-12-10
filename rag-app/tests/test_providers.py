"""Tests for provider implementations and factory selection."""

from pathlib import Path

import numpy as np
import pytest

from app.config import Settings
from app.providers.factory import create_provider
from app.providers.local import LocalProvider


def test_local_provider_embeddings_are_normalized() -> None:
    provider = LocalProvider(embedding_dim=128)
    vecs = provider.embed_texts(["Docker container healthcheck", "Systemd service unit"])
    assert vecs.shape == (2, 128)
    norms = np.linalg.norm(vecs, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)


def test_factory_requires_api_key_for_cloud_providers(tmp_path: Path) -> None:
    settings_openai = Settings(rag_provider="openai", openai_api_key="", data_dir=tmp_path)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        create_provider(settings_openai)

    settings_gemini = Settings(rag_provider="gemini", gemini_api_key="", data_dir=tmp_path)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        create_provider(settings_gemini)
