"""Tests for persistent FAISS vector store operations."""

from pathlib import Path

import numpy as np

from app.providers.local import LocalProvider
from app.vectorstore.faiss_store import FaissVectorStore


def test_faiss_persistence_and_reload(tmp_path: Path) -> None:
    index_dir = tmp_path / "faiss_index"
    provider = LocalProvider(embedding_dim=128)
    store = FaissVectorStore(index_dir=index_dir, embedding_dim=128)

    texts = ["Prometheus scrapes metrics from FastAPI", "Grafana visualizes latency dashboards"]
    vecs = provider.embed_texts(texts)
    added = store.add_chunks(
        document_id="doc-1",
        source="monitoring.md",
        modality="text",
        texts=texts,
        embeddings=vecs,
    )
    assert added == 2
    assert store.total_chunks == 2
    assert store.is_healthy()

    # Reopen from disk to prove persistence across restarts
    reloaded = FaissVectorStore(index_dir=index_dir, embedding_dim=128)
    assert reloaded.total_chunks == 2
    query_vec = provider.embed_texts(["Prometheus metrics"])[0]
    results = reloaded.search(query_vec, top_k=1)
    assert len(results) == 1
    assert "Prometheus" in results[0][0].text


def test_faiss_delete_document(tmp_path: Path) -> None:
    index_dir = tmp_path / "faiss_index"
    provider = LocalProvider(embedding_dim=128)
    store = FaissVectorStore(index_dir=index_dir, embedding_dim=128)

    store.add_chunks(
        "doc-a",
        "a.txt",
        "text",
        ["alpha document"],
        provider.embed_texts(["alpha document"]),
    )
    store.add_chunks(
        "doc-b",
        "b.txt",
        "text",
        ["beta document"],
        provider.embed_texts(["beta document"]),
    )
    assert store.total_chunks == 2

    removed = store.delete_document("doc-a")
    assert removed == 1
    assert store.total_chunks == 1
    docs = store.list_documents()
    assert len(docs) == 1
    assert docs[0]["document_id"] == "doc-b"


def test_faiss_detects_missing_index_file(tmp_path: Path) -> None:
    index_dir = tmp_path / "faiss_index"
    store = FaissVectorStore(index_dir=index_dir, embedding_dim=128)
    assert store.is_healthy()
    store.index_path.unlink()
    assert not store.is_healthy()
    assert np.isfinite(0.0)
