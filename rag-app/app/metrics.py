"""Prometheus metrics definitions for HTTP and RAG-specific observability."""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "rag_http_requests_total",
    "Total HTTP requests handled by the RAG API",
    ["method", "endpoint", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "rag_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

EMBEDDING_DURATION_SECONDS = Histogram(
    "rag_embedding_duration_seconds",
    "Time spent generating embeddings in seconds",
    ["provider", "modality"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

RETRIEVAL_DURATION_SECONDS = Histogram(
    "rag_retrieval_duration_seconds",
    "Time spent searching FAISS index in seconds",
    buckets=(0.0005, 0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5),
)

GENERATION_DURATION_SECONDS = Histogram(
    "rag_generation_duration_seconds",
    "Time spent generating final answer from context in seconds",
    ["provider"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

INGESTED_DOCUMENTS_TOTAL = Counter(
    "rag_ingested_documents_total",
    "Total documents ingested by modality",
    ["modality"],
)

VECTOR_STORE_CHUNKS = Gauge(
    "rag_vector_store_chunks",
    "Current number of indexed chunks in the FAISS vector store",
)

VECTOR_STORE_HEALTHY = Gauge(
    "rag_vector_store_healthy",
    "1 when FAISS vector store is accessible and healthy, 0 otherwise",
)
