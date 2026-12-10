"""OpenAI multimodal provider via REST API."""

import base64

import httpx
import numpy as np

from app.providers.base import BaseRAGProvider, build_grounded_prompt, fit_embedding_matrix


class OpenAIProvider(BaseRAGProvider):
    """OpenAI provider for embeddings, vision captioning, and grounded chat."""

    name = "openai"

    def __init__(
        self,
        api_key: str,
        chat_model: str = "gpt-4o-mini",
        embed_model: str = "text-embedding-3-small",
        embedding_dim: int = 384,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 30.0,
    ) -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required when RAG_PROVIDER=openai")
        self.api_key = api_key
        self.chat_model = chat_model
        self.embed_model = embed_model
        self.embedding_dim = embedding_dim
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout_seconds

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)

        payload: dict[str, object] = {
            "model": self.embed_model,
            "input": texts,
        }
        if self.embed_model.startswith("text-embedding-3"):
            payload["dimensions"] = self.embedding_dim

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/embeddings",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()["data"]

        vectors = [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
        return fit_embedding_matrix(vectors, self.embedding_dim)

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

        payload = {
            "model": self.chat_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
                        },
                    ],
                }
            ],
            "max_tokens": 300,
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()

    def generate_answer(self, question: str, contexts: list[dict]) -> str:
        if not contexts:
            return "No relevant context was found in the indexed documents."

        prompt = build_grounded_prompt(question, contexts)
        payload = {
            "model": self.chat_model,
            "messages": [
                {"role": "system", "content": "You are a precise multimodal RAG assistant."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 600,
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
