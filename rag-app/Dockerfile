# syntax=docker/dockerfile:1.7

# ---- Stage 1: Dependency Builder ----
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt


# ---- Stage 2: Hardened Non-Root Runtime ----
FROM python:3.11-slim AS runtime

LABEL org.opencontainers.image.title="multimodal-rag" \
      org.opencontainers.image.description="Standalone Multimodal RAG FastAPI Service" \
      org.opencontainers.image.source="https://github.com/UddiptChoudhary/RAGops"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    DATA_DIR=/app/data \
    FAISS_INDEX_DIR=/app/data/faiss_index \
    UPLOAD_DIR=/app/data/uploads

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 raggroup \
    && useradd --uid 10001 --gid raggroup --shell /usr/sbin/nologin --create-home raguser

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=raguser:raggroup app/ /app/app/
COPY --chown=raguser:raggroup pyproject.toml /app/pyproject.toml

RUN mkdir -p /app/data/faiss_index /app/data/uploads \
    && chown -R raguser:raggroup /app/data

USER raguser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
