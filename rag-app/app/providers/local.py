"""Zero-dependency local/offline provider for CI tests and air-gapped demos."""

import hashlib
import re

import numpy as np

from app.ingestion.loaders import extract_image_metadata
from app.providers.base import BaseRAGProvider

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalize_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return (matrix / norms).astype(np.float32)


class LocalProvider(BaseRAGProvider):
    """Deterministic feature-hashing embeddings and extractive answer synthesis."""

    name = "local"

    def __init__(self, embedding_dim: int = 384) -> None:
        self.embedding_dim = embedding_dim

    def _embed_single(self, text: str) -> np.ndarray:
        vec = np.zeros(self.embedding_dim, dtype=np.float32)
        lowered = text.lower()
        tokens = _TOKEN_RE.findall(lowered)

        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) >= 3:
                for i in range(len(tok) - 2):
                    features.append((f"c:{tok[i : i + 3]}", 0.5))
        for i in range(len(tokens) - 1):
            features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 1.5))

        if not features:
            features.append((f"raw:{lowered[:64]}", 1.0))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            raw_int = int.from_bytes(digest, "little")
            idx = raw_int % self.embedding_dim
            sign = 1.0 if ((raw_int >> 63) & 1) == 0 else -1.0
            vec[idx] += sign * weight

        return vec

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)
        rows = np.vstack([self._embed_single(t) for t in texts])
        return _normalize_rows(rows)

    def describe_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        user_caption: str | None = None,
    ) -> str:
        summary, _ = extract_image_metadata(image_bytes, filename)
        if user_caption and user_caption.strip():
            return f"{summary} Visual notes: {user_caption.strip()}"
        return summary

    def generate_answer(self, question: str, contexts: list[dict]) -> str:
        if not contexts:
            return "No relevant context was found in the indexed documents."

        snippets: list[str] = []
        for idx, ctx in enumerate(contexts[:3], start=1):
            source = ctx.get("source", "unknown")
            modality = ctx.get("modality", "text")
            text = ctx.get("text", "").strip()
            excerpt = text[:280] + ("..." if len(text) > 280 else "")
            snippets.append(f"[{idx}] ({modality}: {source}) {excerpt}")

        return (
            f"Based on the retrieved multimodal context for '{question}':\n"
            + "\n".join(snippets)
        )
