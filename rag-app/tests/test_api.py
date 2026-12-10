"""End-to-end API tests for the standalone Multimodal RAG FastAPI service."""

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def test_health_ready_and_metrics_endpoints(client: TestClient) -> None:
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["storage_healthy"] is True

    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "rag_http_requests_total" in metrics.text
    assert "rag_vector_store_chunks" in metrics.text


def test_ingest_text_image_query_and_delete(client: TestClient) -> None:
    ingest_res = client.post(
        "/api/v1/ingest/text",
        json={
            "title": "systemd-runbook.md",
            "content": (
                "Use systemctl restart ragops-api and journalctl -u ragops-api "
                "to inspect crashes."
            ),
            "metadata": {"team": "sre"},
        },
    )
    assert ingest_res.status_code == 201
    doc_id = ingest_res.json()["document_id"]
    assert ingest_res.json()["chunks_added"] >= 1

    # Upload an image with a caption
    img_buf = BytesIO()
    Image.new("RGB", (100, 80), color=(30, 144, 255)).save(img_buf, format="PNG")
    img_res = client.post(
        "/api/v1/ingest/file",
        files={"file": ("topology.png", img_buf.getvalue(), "image/png")},
        data={"caption": "NGINX routes traffic to FastAPI on port 8000"},
    )
    assert img_res.status_code == 201
    assert img_res.json()["modality"] == "image"

    # Query across multimodal index
    query_res = client.post(
        "/api/v1/query",
        json={"question": "How do I inspect crashes with journalctl?", "top_k": 2},
    )
    assert query_res.status_code == 200
    body = query_res.json()
    assert len(body["sources"]) >= 1
    assert any("journalctl" in s["text"] for s in body["sources"])

    # Filter query strictly to image modality
    img_query = client.post(
        "/api/v1/query",
        json={"question": "NGINX port 8000", "top_k": 2, "modality_filter": "image"},
    )
    assert img_query.status_code == 200
    assert img_query.json()["sources"][0]["modality"] == "image"

    # List and delete
    docs_res = client.get("/api/v1/documents")
    assert docs_res.status_code == 200
    assert docs_res.json()["total_documents"] == 2

    del_res = client.delete(f"/api/v1/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["chunks_removed"] >= 1


def test_api_key_auth_enforced_when_configured(auth_client: TestClient) -> None:
    unauth = auth_client.get("/api/v1/documents")
    assert unauth.status_code == 401

    wrong = auth_client.get("/api/v1/documents", headers={"X-API-Key": "wrong"})
    assert wrong.status_code == 401

    valid = auth_client.get("/api/v1/documents", headers={"X-API-Key": "super-secret-test-key"})
    assert valid.status_code == 200


def test_fault_injection_disabled_by_default(client: TestClient) -> None:
    res = client.post("/api/v1/debug/fault?mode=latency")
    assert res.status_code == 403
