# RAGOps — Production Infrastructure & Reliability Engineering for Multimodal RAG

**RAGOps** transforms a standalone **Multimodal RAG** FastAPI application (`rag-app/`) into a production-style system engineered with **Linux system administration, hardened Docker containers, NGINX reverse proxying, GitHub Actions CI/CD with Trivy security scanning, Prometheus + Grafana observability, automated backup/restore, failure simulation, Kubernetes/Helm/Argo CD, and Terraform**.

> **Dual-Project Design**: [`rag-app/`](./rag-app/README.md) is completely self-contained with its own `pyproject.toml`, `Dockerfile`, `docker-compose.yml`, `tests/`, and `.env.example`. You can copy or deploy `rag-app/` independently as a standalone Multimodal RAG project, while the rest of this repository provides the **RAGOps** infrastructure around it.

---

## Architecture

```mermaid
flowchart LR
    Dev["Developer Push"] --> GHA["GitHub Actions CI/CD<br/>pytest · ruff · pip-audit · Docker · Trivy · GHCR"]
    GHA -->|SSH Deploy + Healthcheck + Auto-Rollback| Host["Ubuntu Linux Server"]
    Client["Client / User"] -->|HTTP :80| NGINX["NGINX Reverse Proxy<br/>Rate Limit · Security Headers"]
    NGINX --> API["rag-api (FastAPI)<br/>Non-root UID 10001 · Read-Only FS"]
    API --> FAISS["FAISS Persistent Volume<br/>vectors.faiss + metadata.json"]
    Prom["Prometheus"] -->|Scrape /metrics| API
    Prom --> NodeExp["Node Exporter<br/>CPU · RAM · Disk"]
    Prom --> cAdv["cAdvisor<br/>Container Health & cgroups"]
    Prom --> NginxExp["NGINX Exporter"]
    Grafana["Grafana Dashboards"] --> Prom
```

---

## Repository Layout

| Path | Purpose |
| --- | --- |
| [`rag-app/`](./rag-app/) | **Standalone Multimodal RAG** service (FastAPI, FAISS, text/PDF/image ingestion, pluggable `local`/`openai`/`gemini` providers, Prometheus metrics, pytest suite, standalone `Dockerfile` & `docker-compose.yml`) |
| [`docker-compose.yml`](./docker-compose.yml) | Production RAGOps stack: `rag-api`, `nginx`, `nginx-exporter`, `prometheus`, `node-exporter`, `cadvisor`, `grafana` |
| [`nginx/nginx.conf`](./nginx/nginx.conf) | Reverse proxy with rate limiting (`10r/s`), 20 MB upload cap, security headers, and `/metrics` protection |
| [`monitoring/`](./monitoring/) | Prometheus scrape configs, alert rules, and auto-provisioned Grafana dashboard (`ragops-overview.json`) |
| [`.github/workflows/`](./.github/workflows/) | CI/CD pipeline (tests, Ruff lint, `pip-audit`, multi-stage build, Trivy scan, GHCR push, SSH deploy + rollback) & standalone verification workflow |
| [`infra/linux/`](./infra/linux/) | Ubuntu bootstrap script, dedicated `ragops` user, UFW firewall, SSH hardening, `systemd` services, `logrotate`, and `cron` |
| [`scripts/`](./scripts/) | Bash scripts for health checks, FAISS backup/restore with SHA-256 verification, and 7-scenario failure simulation |
| [`infra/k8s/`](./infra/k8s/) | Helm chart (Deployment, Service, PVC, HPA autoscaling, NGINX Ingress, ServiceMonitor) and Argo CD `Application` |
| [`infra/terraform/`](./infra/terraform/) | AWS Ubuntu host + encrypted persistent EBS volume provisioning |
| [`docs/FAILURE_RUNBOOKS.md`](./docs/FAILURE_RUNBOOKS.md) | Incident diagnosis and recovery runbooks |

---

## Quick Start

### 1. Run Only the Standalone Multimodal RAG App

```bash
cd rag-app
cp .env.example .env
docker compose up --build -d
curl http://localhost:8000/healthz
```

### 2. Run the Full RAGOps Stack (Docker Compose + NGINX + Prometheus + Grafana)

```bash
cp .env.example .env
# Edit .env and set API_KEY and GRAFANA_ADMIN_PASSWORD
docker compose up --build -d
```

Endpoints:
- **RAG API (via NGINX)**: `http://localhost/healthz`, `http://localhost/readyz`, `http://localhost/docs`
- **Prometheus**: `http://127.0.0.1:9090`
- **Grafana**: `http://127.0.0.1:3000` (pre-loaded **RAGOps - System & Multimodal RAG Observability** dashboard)

### 3. Bootstrap an Ubuntu Linux Production Server

```bash
sudo bash infra/linux/setup_ubuntu.sh
sudo systemctl status ragops-compose.service
```

---

## Observability & Alerting

| Metric | Collector | Alert Rule |
| --- | --- | --- |
| CPU utilization | Node Exporter | `HighCpuUtilization` (> 85% for 5m) |
| RAM utilization | Node Exporter | `HighMemoryUtilization` (> 85% for 3m) |
| Disk utilization | Node Exporter | `DiskUsageCritical90Percent` (> 90%) |
| API latency (p50/p95/p99) | FastAPI `/metrics` | `HighApiLatencyP95` (> 1.5s) |
| HTTP error rate | FastAPI `/metrics` | `HighHttpErrorRate` (5xx > 5%) |
| Request count | FastAPI + NGINX Exporter | — |
| Container & service availability | Prometheus `up` + cAdvisor | `RagApiDown` |
| FAISS storage health & chunks | FastAPI `/metrics` | `FaissVectorStoreUnhealthy` |
| Embedding / Retrieval / LLM latency | FastAPI `/metrics` | — |

---

## Failure Simulation & Recovery

Run any of the 7 automated failure drills via [`scripts/simulate_failures.sh`](./scripts/simulate_failures.sh):

```bash
bash scripts/simulate_failures.sh api-crash
bash scripts/simulate_failures.sh container-stop
bash scripts/simulate_failures.sh faiss-missing
bash scripts/simulate_failures.sh disk-90
bash scripts/simulate_failures.sh bad-deploy
bash scripts/simulate_failures.sh high-latency
bash scripts/simulate_failures.sh storage-readonly
```

See [`docs/FAILURE_RUNBOOKS.md`](./docs/FAILURE_RUNBOOKS.md) for diagnosis commands and recovery steps.

---

## Kubernetes, Helm, Argo CD & Terraform

- **Terraform**: `cd infra/terraform && cp terraform.tfvars.example terraform.tfvars && terraform init && terraform apply`
- **Helm**: `helm upgrade --install ragops infra/k8s/helm/ragops --namespace ragops --create-namespace`
- **Argo CD**: `kubectl apply -f infra/k8s/argocd/application.yaml`
