# Security Controls in RAGOps

1. **Secrets Management**: All API keys (`API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `GRAFANA_ADMIN_PASSWORD`) are injected exclusively via environment variables / `.env` (gitignored, `chmod 600`, owned by `ragops:ragops`). Zero secrets exist in source code or Docker images.
2. **Non-Root Execution**: `rag-app/Dockerfile` creates dedicated `raguser` (`UID 10001`) with `/usr/sbin/nologin` and runs the container with `read_only: true`, `cap_drop: [ALL]`, and `no-new-privileges: true`.
3. **API Authentication & Rate Limiting**:
   - FastAPI validates `X-API-Key` using constant-time `hmac.compare_digest` when `API_KEY` is configured.
   - NGINX enforces `limit_req_zone` (`10r/s`, `burst=20`, HTTP `429`), strips `Server` version tokens, sets security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and blocks public access to `/metrics` and `/stub_status`.
4. **Network Isolation**: `rag-api` binds no host ports in `docker-compose.yml`; ingress passes strictly through NGINX (`80/443`), while Ubuntu `ufw` restricts inbound host access to SSH (`22`), HTTP (`80`), and HTTPS (`443`).
5. **Supply Chain & Vulnerability Scanning**:
   - `pip-audit` checks Python dependencies on every push/PR.
   - `aquasecurity/trivy-action` scans the built Docker image for `CRITICAL` and `HIGH` CVEs and uploads SARIF reports to GitHub Security.
