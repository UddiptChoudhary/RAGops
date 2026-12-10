"""FastAPI entrypoint for the standalone Multimodal RAG service."""

import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.auth import verify_api_key
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL
from app.providers.factory import create_provider
from app.schemas import (
    DeleteResponse,
    DocumentListResponse,
    HealthResponse,
    IngestResponse,
    QueryRequest,
    QueryResponse,
    TextIngestRequest,
)
from app.services.rag_service import MultimodalRAGService
from app.vectorstore.faiss_store import FaissVectorStore

logger = logging.getLogger(__name__)


def build_rag_service(settings: Settings) -> MultimodalRAGService:
    """Create the service container from Settings."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.faiss_index_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)

    provider = create_provider(settings)
    vector_store = FaissVectorStore(
        index_dir=settings.faiss_index_dir,
        embedding_dim=settings.embedding_dim,
    )
    return MultimodalRAGService(
        settings=settings,
        provider=provider,
        vector_store=vector_store,
    )


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Application factory enabling clean standalone execution and isolated testing."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        service = build_rag_service(settings)
        application.state.rag_service = service
        application.state.settings = settings
        logger.info(
            "Started %s v%s with provider=%s",
            settings.app_name,
            settings.app_version,
            settings.rag_provider,
        )
        yield
        logger.info("Shutting down %s", settings.app_name)

    app = FastAPI(
        title="Multimodal RAG API",
        version=settings.app_version,
        description="Production-grade standalone Multimodal RAG service with FAISS & Prometheus.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def observability_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        response: Response | None = None
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duration = time.perf_counter() - start
            route = request.scope.get("route")
            endpoint = route.path if route else request.url.path
            if endpoint != "/metrics":
                HTTP_REQUESTS_TOTAL.labels(
                    method=request.method,
                    endpoint=endpoint,
                    status_code=str(status_code),
                ).inc()
                HTTP_REQUEST_DURATION_SECONDS.labels(
                    method=request.method,
                    endpoint=endpoint,
                ).observe(duration)
            logger.info(
                "http_request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": round(duration * 1000.0, 2),
                },
            )

    def get_service(request: Request) -> MultimodalRAGService:
        return request.app.state.rag_service

    ServiceDep = Annotated[MultimodalRAGService, Depends(get_service)]

    @app.get("/healthz", response_model=HealthResponse, tags=["observability"])
    def healthz(service: ServiceDep) -> HealthResponse:
        storage_ok = service.refresh_storage_metrics()
        return HealthResponse(
            status="ok" if storage_ok else "degraded",
            app=settings.app_name,
            version=settings.app_version,
            provider=service.provider.name,
            indexed_chunks=service.vector_store.total_chunks,
            storage_healthy=storage_ok,
        )

    @app.get("/readyz", response_model=HealthResponse, tags=["observability"])
    def readyz(service: ServiceDep) -> HealthResponse:
        storage_ok = service.refresh_storage_metrics()
        if not storage_ok:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="FAISS persistent storage is missing or unreadable",
            )
        return HealthResponse(
            status="ready",
            app=settings.app_name,
            version=settings.app_version,
            provider=service.provider.name,
            indexed_chunks=service.vector_store.total_chunks,
            storage_healthy=True,
        )

    @app.get("/metrics", tags=["observability"])
    def metrics(service: ServiceDep) -> Response:
        service.refresh_storage_metrics()
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post(
        "/api/v1/ingest/text",
        response_model=IngestResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(verify_api_key)],
        tags=["rag"],
    )
    def ingest_text(payload: TextIngestRequest, service: ServiceDep) -> IngestResponse:
        try:
            return service.ingest_text(
                title=payload.title,
                content=payload.content,
                metadata=payload.metadata,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
            ) from exc

    @app.post(
        "/api/v1/ingest/file",
        response_model=IngestResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(verify_api_key)],
        tags=["rag"],
    )
    async def ingest_file(
        service: ServiceDep,
        file: UploadFile = File(...),
        caption: str | None = Form(default=None),
    ) -> IngestResponse:
        raw_bytes = await file.read()
        if not file.filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing filename")
        try:
            return service.ingest_file(
                filename=file.filename,
                raw_bytes=raw_bytes,
                caption=caption,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
            ) from exc

    @app.post(
        "/api/v1/query",
        response_model=QueryResponse,
        dependencies=[Depends(verify_api_key)],
        tags=["rag"],
    )
    def query_rag(payload: QueryRequest, service: ServiceDep) -> QueryResponse:
        try:
            return service.query(
                question=payload.question,
                top_k=payload.top_k,
                modality_filter=payload.modality_filter,
            )
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
            ) from exc

    @app.get(
        "/api/v1/documents",
        response_model=DocumentListResponse,
        dependencies=[Depends(verify_api_key)],
        tags=["rag"],
    )
    def list_documents(service: ServiceDep) -> DocumentListResponse:
        return service.list_documents()

    @app.delete(
        "/api/v1/documents/{document_id}",
        response_model=DeleteResponse,
        dependencies=[Depends(verify_api_key)],
        tags=["rag"],
    )
    def delete_document(document_id: str, service: ServiceDep) -> DeleteResponse:
        result = service.delete_document(document_id)
        if result.chunks_removed == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found",
            )
        return result

    @app.post(
        "/api/v1/admin/reload-index",
        dependencies=[Depends(verify_api_key)],
        tags=["admin"],
    )
    def reload_index(service: ServiceDep) -> dict[str, int]:
        count = service.reload_vector_store()
        return {"indexed_chunks": count}

    @app.post(
        "/api/v1/debug/fault",
        dependencies=[Depends(verify_api_key)],
        tags=["fault-injection"],
    )
    def inject_fault(
        mode: str = "latency",
        delay_seconds: float = 2.5,
    ) -> dict[str, str]:
        if not settings.allow_fault_injection:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Fault injection is disabled",
            )
        if mode == "latency":
            time.sleep(min(max(delay_seconds, 0.0), 30.0))
            return {"status": "delayed", "delay_seconds": str(delay_seconds)}
        if mode == "crash":
            logger.critical("Fault injection triggered immediate process exit")
            os._exit(1)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown mode: {mode}")

    return app


app = create_app()
