# Failure Simulation & Incident Recovery Runbooks

This runbook documents how to diagnose and recover from each of the 7 production failure scenarios covered by `scripts/simulate_failures.sh`.

---

## 1. RAG API Process Crashes (`api-crash`)

- **Symptom**: Temporary `502 Bad Gateway` from NGINX; container restart count increases.
- **Diagnose**:
  ```bash
  docker ps -a --filter "name=ragops-api"
  docker logs --tail 100 ragops-api
  journalctl -u ragops-compose.service -n 50 --no-pager
  ```
- **Recovery**: Docker `restart: unless-stopped` (or `systemd` `Restart=always` for native mode) restarts the process automatically. Verify with `curl -fsS http://127.0.0.1/readyz`.

## 2. Docker Container Stops (`container-stop`)

- **Symptom**: Prometheus alert `RagApiDown` fires (`up{job="rag-api"} == 0`); NGINX returns `502`.
- **Diagnose**:
  ```bash
  docker inspect --format='{{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' ragops-api
  ```
- **Recovery**:
  ```bash
  docker compose up -d rag-api
  bash scripts/healthcheck.sh
  ```

## 3. FAISS Index Disappears (`faiss-missing`)

- **Symptom**: `/readyz` returns `HTTP 503`; Prometheus `FaissVectorStoreUnhealthy` fires (`rag_vector_store_healthy == 0`).
- **Diagnose**:
  ```bash
  docker exec ragops-api ls -la /app/data/faiss_index
  ```
- **Recovery**:
  ```bash
  ls -lh /var/backups/ragops/
  bash scripts/restore_faiss.sh /var/backups/ragops/ragops_data_<TIMESTAMP>.tar.gz
  ```

## 4. Disk Usage Reaches 90% (`disk-90`)

- **Symptom**: Prometheus `DiskUsageCritical90Percent` fires; `scripts/healthcheck.sh` exits with code `2`.
- **Diagnose**:
  ```bash
  df -h
  du -sh /var/lib/docker/* /var/log/ragops/* /var/backups/ragops/* | sort -hr | head -n 10
  ```
- **Recovery**:
  ```bash
  sudo logrotate -f /etc/logrotate.d/ragops
  docker image prune -af --filter "until=168h"
  ```

## 5. Invalid Deployment (`bad-deploy`)

- **Symptom**: New container fails `/healthz` or `/readyz` smoke check during GitHub Actions deploy.
- **Recovery**: `.github/workflows/ci-cd.yml` automatically detects the failed smoke test, restores the previous `RAG_IMAGE` in `/opt/ragops/.env`, and restarts `rag-api` on the last known good image.

## 6. High API Latency (`high-latency`)

- **Symptom**: `HighApiLatencyP95` alert fires; Grafana shows elevated `rag_http_request_duration_seconds` or `rag_generation_duration_seconds`.
- **Diagnose**:
  - Check Grafana **RAG Pipeline Latency** panel to isolate whether latency is in **Embedding**, **FAISS Retrieval**, or **LLM Generation**.
  - Inspect NGINX `upstream_response_time` in `docker logs ragops-nginx`.
  - Check host CPU/RAM pressure via `htop` / `docker stats`.

## 7. Storage Unavailable / Read-Only (`storage-readonly`)

- **Symptom**: Writes fail cleanly with `HTTP 503`; `/readyz` returns `503` instead of silently losing vectors.
- **Diagnose**:
  ```bash
  docker exec ragops-api ls -ld /app/data/faiss_index
  dmesg -T | tail -n 30
  ```
- **Recovery**: Fix ownership/permissions (`chown -R raguser:raggroup /app/data && chmod 750 /app/data/faiss_index`) or remount the EBS/persistent volume, then call `POST /api/v1/admin/reload-index` or restart `ragops-api`.
