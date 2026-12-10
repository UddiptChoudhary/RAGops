"""Abstract base interface for multimodal RAG providers."""

from abc import ABC, abstractmethod

import numpy as np


def fit_embedding_matrix(vectors: list[list[float]], target_dim: int) -> np.ndarray:
    """Align provider embedding matrix to target_dim and L2-normalize each row."""
    if not vectors:
        return np.zeros((0, target_dim), dtype=np.float32)

    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)

    current_dim = arr.shape[1]
    if current_dim > target_dim:
        arr = arr[:, :target_dim]
    elif current_dim < target_dim:
        pad = np.zeros((arr.shape[0], target_dim - current_dim), dtype=np.float32)
        arr = np.hstack([arr, pad])

    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return (arr / norms).astype(np.float32)


def build_grounded_prompt(question: str, contexts: list[dict]) -> str:
    """Build a concise grounded RAG prompt from retrieved chunks."""
    if not contexts:
        return (
            f"Question: {question}\n\n"
            "No indexed context was found. Explain clearly that the knowledge base "
            "has no matching documents."
        )

    formatted_ctx = "\n\n".join(
        f"[{idx}] source={ctx.get('source', 'unknown')} "
        f"modality={ctx.get('modality', 'text')}\n{ctx.get('text', '')}"
        for idx, ctx in enumerate(contexts, start=1)
    )
    return (
        "Answer the user question strictly using the multimodal context below. "
        "Cite sources by [number] and state clearly if information is missing.\n\n"
        f"Context:\n{formatted_ctx}\n\n"
        f"Question: {question}"
    )


class BaseRAGProvider(ABC):
    """Unified interface for text embedding, image description, and grounded generation."""

    name: str = "base"

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalized float32 embeddings with shape (len(texts), dim)."""

    @abstractmethod
    def describe_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        user_caption: str | None = None,
    ) -> str:
        """Generate a searchable text description of an image."""

    @abstractmethod
    def generate_answer(self, question: str, contexts: list[dict]) -> str:
        """Generate a grounded answer from retrieved multimodal contexts."""
