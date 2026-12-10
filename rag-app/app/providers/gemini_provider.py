"""Google Gemini multimodal provider via REST API."""

import base64

import httpx
import numpy as np

from app.providers.base import BaseRAGProvider, build_grounded_prompt, fit_embedding_matrix


class GeminiProvider(BaseRAGProvider):
    """Gemini provider for embeddings, vision captioning, and grounded generation."""

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        chat_model: str = "gemini-2.0-flash",
        embed_model: str = "text-embedding-004",
        embedding_dim: int = 384,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_seconds: float = 30.0,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required when RAG_PROVIDER=gemini")
        self.api_key = api_key
        self.chat_model = chat_model
        self.embed_model = embed_model
        self.embedding_dim = embedding_dim
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout_seconds

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)

        requests_body = [
            {
                "model": f"models/{self.embed_model}",
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": self.embedding_dim,
            }
            for text in texts
        ]
        url = f"{self.base_url}/models/{self.embed_model}:batchEmbedContents"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                url,
                params={"key": self.api_key},
                json={"requests": requests_body},
            )
            resp.raise_for_status()
            embeddings = [item["values"] for item in resp.json()["embeddings"]]

        return fit_embedding_matrix(embeddings, self.embedding_dim)

    def describe_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        user_caption: str | None = None,
    ) -> str:
        encoded = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            f"Describe this image ('{filename}') concisely for semantic search retrieval, "
            "including visible text, diagrams, objects, and layout."
        )
        if user_caption:
            prompt += f" User caption: {user_caption}"

        url = f"{self.base_url}/models/{self.chat_model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime_type, "data": encoded}},
                    ]
                }
            ]
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, params={"key": self.api_key}, json=payload)
            resp.raise_for_status()
            candidates = resp.json()["candidates"]
            return candidates[0]["content"]["parts"][0]["text"].strip()

    def generate_answer(self, question: str, contexts: list[dict]) -> str:
        if not contexts:
            return "No relevant context was found in the indexed documents."

        prompt = build_grounded_prompt(question, contexts)
        url = f"{self.base_url}/models/{self.chat_model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600},
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, params={"key": self.api_key}, json=payload)
            resp.raise_for_status()
            candidates = resp.json()["candidates"]
            return candidates[0]["content"]["parts"][0]["text"].strip()
