"""Tests for chunking and multimodal file loaders."""

from io import BytesIO

import pytest
from PIL import Image

from app.ingestion.chunker import chunk_text
from app.ingestion.loaders import load_file_bytes


def test_chunk_text_splits_with_overlap() -> None:
    text = " ".join(f"sentence{i}." for i in range(60))
    chunks = chunk_text(text, chunk_size=120, chunk_overlap=20)
    assert len(chunks) > 2
    assert all(len(c) <= 120 for c in chunks)


def test_chunk_text_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError):
        chunk_text("hello world", chunk_size=50, chunk_overlap=50)


def test_load_markdown_file() -> None:
    doc = load_file_bytes("architecture.md", b"# RAGOps\nDocker Compose and FAISS.")
    assert doc.modality == "text"
    assert "RAGOps" in doc.text


def test_load_image_file_with_caption() -> None:
    buf = BytesIO()
    Image.new("RGB", (64, 48), color=(12, 120, 220)).save(buf, format="PNG")
    doc = load_file_bytes("diagram.png", buf.getvalue(), caption="NGINX reverse proxy diagram")
    assert doc.modality == "image"
    assert doc.metadata["width"] == 64
    assert doc.metadata["height"] == 48
    assert "NGINX reverse proxy diagram" in doc.text


def test_load_unsupported_extension_raises() -> None:
    with pytest.raises(ValueError):
        load_file_bytes("binary.exe", b"\x00\x01\x02")
