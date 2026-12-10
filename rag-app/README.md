# Multimodal RAG (Standalone Service)

A self-contained, production-ready **Multimodal RAG** FastAPI application supporting text, Markdown, PDF, and image ingestion with persistent **FAISS** vector storage, pluggable AI providers (`local`, `openai`, `gemini`), API key authentication, structured JSON logging, and Prometheus metrics.

This directory can be deployed **completely on its own** as a standalone project, and also serves as the core application workload inside the **RAGOps** infrastructure platform.

## Features

- **Multimodal Ingestion**: `.txt`, `.md`, `.pdf` (`pypdf`), and images (`.png`, `.jpg`, `.webp`, `.bmp`, `.gif`) with Pillow inspection + vision captioning.
- **Persistent Vector Store**: Thread-safe `faiss.IndexFlatIP` with atomic disk writes (`vectors.faiss` + `metadata.json`), modality filtering, and document deletion.
- **Pluggable Providers**:
  - `local`: Deterministic offline embeddings + grounded extractive synthesis (zero API keys required).
  - `openai`: OpenAI Embeddings + GPT-4o Vision & Chat.
  - `gemini`: Google Gemini Embeddings + Gemini Vision & Generation.
- **Observability Ready**: `/healthz`, `/readyz`, and `/metrics` (HTTP latency, error counts, embedding time, FAISS retrieval time, generation time, indexed chunk count).
- **Hardened Container**: Multi-stage Docker build, non-root `raguser` (`10001`), `read_only` root filesystem, dropped Linux capabilities, and built-in `HEALTHCHECK`.

## Standalone Quick Start

### Option A: Run with Docker Compose (Standalone)

```bash
cd rag-app
cp .env.example .env
docker compose up --build -d
curl http://localhost:8000/healthz
```

### Option B: Run Locally with Python

```bash
cd rag-app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

## Run Tests & Linting

```bash
cd rag-app
ruff check .
pytest --cov=app
```

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness and storage health status |
| `GET` | `/readyz` | Readiness probe (returns `503` if FAISS storage is missing) |
| `GET` | `/metrics` | Prometheus metrics endpoint |
| `POST` | `/api/v1/ingest/text` | Ingest raw text/markdown JSON payload |
| `POST` | `/api/v1/ingest/file` | Ingest `.txt`, `.md`, `.pdf`, or image upload with optional `caption` |
| `POST` | `/api/v1/query` | Semantic search + grounded answer (`top_k`, `modality_filter`) |
| `GET` | `/api/v1/documents` | List indexed documents |
| `DELETE` | `/api/v1/documents/{document_id}` | Remove a document from FAISS and rebuild index |
| `POST` | `/api/v1/admin/reload-index` | Reload FAISS index from disk (used after backup restore) |
