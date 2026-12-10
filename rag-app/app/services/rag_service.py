"""Core Multimodal RAG orchestration service."""

import time
import uuid
from pathlib import Path
from typing import Any

from app.config import Settings
from app.ingestion.chunker import chunk_text
from app.ingestion.loaders import load_file_bytes
from app.metrics import (
    EMBEDDING_DURATION_SECONDS,
    GENERATION_DURATION_SECONDS,
    INGESTED_DOCUMENTS_TOTAL,
    RETRIEVAL_DURATION_SECONDS,
    VECTOR_STORE_CHUNKS,
    VECTOR_STORE_HEALTHY,
)
from app.providers.base import BaseRAGProvider
from app.schemas import (
    DeleteResponse,
    DocumentListResponse,
    DocumentSummary,
    IngestResponse,
    QueryResponse,
    RetrievedChunk,
)
from app.vectorstore.faiss_store import FaissVectorStore


class MultimodalRAGService:
    """Coordinates multimodal ingestion, FAISS indexing, retrieval, and generation."""

    def __init__(
        self,
        settings: Settings,
        provider: BaseRAGProvider,
        vector_store: FaissVectorStore,
    ) -> None:
        self.settings = settings
        self.provider = provider
        self.vector_store = vector_store
        self.settings.upload_dir.mkdir(parents=True, exist_ok=True)
        self.refresh_storage_metrics()

    def refresh_storage_metrics(self) -> bool:
        healthy = self.vector_store.is_healthy()
        VECTOR_STORE_HEALTHY.set(1 if healthy else 0)
        VECTOR_STORE_CHUNKS.set(self.vector_store.total_chunks)
        return healthy

    def ingest_text(
        self,
        title: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> IngestResponse:
        chunks = chunk_text(
            content,
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )
        if not chunks:
            raise ValueError("Content produced no indexable text chunks.")

        doc_id = str(uuid.uuid4())
        t0 = time.perf_counter()
        embeddings = self.provider.embed_texts(chunks)
        EMBEDDING_DURATION_SECONDS.labels(
            provider=self.provider.name,
            modality="text",
        ).observe(time.perf_counter() - t0)

        added = self.vector_store.add_chunks(
            document_id=doc_id,
            source=title,
            modality="text",
            texts=chunks,
            embeddings=embeddings,
            metadata=metadata,
        )
        INGESTED_DOCUMENTS_TOTAL.labels(modality="text").inc()
        self.refresh_storage_metrics()

        return IngestResponse(
            document_id=doc_id,
            source=title,
            modality="text",
            chunks_added=added,
            total_chunks=self.vector_store.total_chunks,
        )

    def ingest_file(
        self,
        filename: str,
        raw_bytes: bytes,
        caption: str | None = None,
    ) -> IngestResponse:
        if len(raw_bytes) > self.settings.max_upload_bytes:
            raise ValueError(
                f"File exceeds max_upload_bytes ({self.settings.max_upload_bytes} bytes)."
            )

        loaded = load_file_bytes(filename=filename, raw_bytes=raw_bytes, caption=caption)
        doc_id = str(uuid.uuid4())

        # Persist raw uploaded artifact under UPLOAD_DIR for auditability and backups
        safe_name = Path(filename).name
        target_path = self.settings.upload_dir / f"{doc_id}_{safe_name}"
        target_path.write_bytes(raw_bytes)

        text_for_indexing = loaded.text
        if loaded.modality == "image" and loaded.image_bytes and loaded.image_mime:
            description = self.provider.describe_image(
                image_bytes=loaded.image_bytes,
                mime_type=loaded.image_mime,
                filename=safe_name,
                user_caption=caption,
            )
            text_for_indexing = f"{loaded.text} {description}".strip()

        chunks = chunk_text(
            text_for_indexing,
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )
        if not chunks:
            raise ValueError(f"File '{safe_name}' produced no indexable chunks.")

        t0 = time.perf_counter()
        embeddings = self.provider.embed_texts(chunks)
        EMBEDDING_DURATION_SECONDS.labels(
            provider=self.provider.name,
            modality=loaded.modality,
        ).observe(time.perf_counter() - t0)

        meta = dict(loaded.metadata)
        meta["stored_path"] = str(target_path)

        added = self.vector_store.add_chunks(
            document_id=doc_id,
            source=safe_name,
            modality=loaded.modality,
            texts=chunks,
            embeddings=embeddings,
            metadata=meta,
        )
        INGESTED_DOCUMENTS_TOTAL.labels(modality=loaded.modality).inc()
        self.refresh_storage_metrics()

        return IngestResponse(
            document_id=doc_id,
            source=safe_name,
            modality=loaded.modality,
            chunks_added=added,
            total_chunks=self.vector_store.total_chunks,
        )

    def query(
        self,
        question: str,
        top_k: int | None = None,
        modality_filter: str | None = None,
    ) -> QueryResponse:
        k = top_k or self.settings.top_k_default

        t_embed = time.perf_counter()
        query_vec = self.provider.embed_texts([question])[0]
        EMBEDDING_DURATION_SECONDS.labels(
            provider=self.provider.name,
            modality="query",
        ).observe(time.perf_counter() - t_embed)

        t_ret = time.perf_counter()
        matches = self.vector_store.search(
            query_embedding=query_vec,
            top_k=k,
            modality_filter=modality_filter,
        )
        retrieval_sec = time.perf_counter() - t_ret
        RETRIEVAL_DURATION_SECONDS.observe(retrieval_sec)

        contexts = [
            {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "source": chunk.source,
                "modality": chunk.modality,
                "score": round(score, 4),
                "text": chunk.text,
                "metadata": chunk.metadata,
            }
            for chunk, score in matches
        ]

        t_gen = time.perf_counter()
        answer = self.provider.generate_answer(question=question, contexts=contexts)
        generation_sec = time.perf_counter() - t_gen
        GENERATION_DURATION_SECONDS.labels(provider=self.provider.name).observe(generation_sec)

        return QueryResponse(
            question=question,
            answer=answer,
            provider=self.provider.name,
            retrieval_ms=round(retrieval_sec * 1000.0, 2),
            generation_ms=round(generation_sec * 1000.0, 2),
            sources=[RetrievedChunk(**ctx) for ctx in contexts],
        )

    def list_documents(self) -> DocumentListResponse:
        docs = [DocumentSummary(**doc) for doc in self.vector_store.list_documents()]
        return DocumentListResponse(
            total_documents=len(docs),
            total_chunks=self.vector_store.total_chunks,
            documents=docs,
        )

    def delete_document(self, document_id: str) -> DeleteResponse:
        removed = self.vector_store.delete_document(document_id)
        self.refresh_storage_metrics()
        return DeleteResponse(
            deleted_document_id=document_id,
            chunks_removed=removed,
            total_chunks=self.vector_store.total_chunks,
        )

    def reload_vector_store(self) -> int:
        count = self.vector_store.reload_from_disk()
        self.refresh_storage_metrics()
        return count
