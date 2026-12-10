"""Pydantic schemas for API requests and responses."""

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    provider: str
    indexed_chunks: int
    storage_healthy: bool


class TextIngestRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestResponse(BaseModel):
    document_id: str
    source: str
    modality: str
    chunks_added: int
    total_chunks: int


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=20)
    modality_filter: str | None = Field(default=None, description="Optional: text, pdf, or image")


class RetrievedChunk(BaseModel):
    chunk_id: str
    document_id: str
    source: str
    modality: str
    score: float
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class QueryResponse(BaseModel):
    question: str
    answer: str
    provider: str
    retrieval_ms: float
    generation_ms: float
    sources: list[RetrievedChunk]


class DocumentSummary(BaseModel):
    document_id: str
    source: str
    modality: str
    chunk_count: int
    created_at: str


class DocumentListResponse(BaseModel):
    total_documents: int
    total_chunks: int
    documents: list[DocumentSummary]


class DeleteResponse(BaseModel):
    deleted_document_id: str
    chunks_removed: int
    total_chunks: int
