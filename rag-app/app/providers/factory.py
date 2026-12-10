"""Provider factory resolving configuration into an active RAG provider."""

from app.config import Settings
from app.providers.base import BaseRAGProvider
from app.providers.gemini_provider import GeminiProvider
from app.providers.local import LocalProvider
from app.providers.openai_provider import OpenAIProvider


def create_provider(settings: Settings) -> BaseRAGProvider:
    """Instantiate the configured multimodal RAG provider."""
    provider_name = settings.rag_provider.lower()
    if provider_name == "local":
        return LocalProvider(embedding_dim=settings.embedding_dim)
    if provider_name == "openai":
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            chat_model=settings.openai_chat_model,
            embed_model=settings.openai_embed_model,
            embedding_dim=settings.embedding_dim,
            base_url=settings.openai_base_url,
        )
    if provider_name == "gemini":
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            chat_model=settings.gemini_chat_model,
            embed_model=settings.gemini_embed_model,
            embedding_dim=settings.embedding_dim,
            base_url=settings.gemini_base_url,
        )
    raise ValueError(f"Unsupported RAG provider: {settings.rag_provider}")
