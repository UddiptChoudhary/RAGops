#!/usr/bin/env bash
# Health check script for RAGOps stack (API, FAISS storage, containers, disk)
set -euo pipefail

BASE_URL="${RAGOPS_BASE_URL:-http://127.0.0.1}"
DISK_WARN_PCT="${DISK_WARN_PCT:-80}"
DISK_CRIT_PCT="${DISK_CRIT_PCT:-90}"

timestamp() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }

echo "[$(timestamp)] Running RAGOps health check against $BASE_URL"

# 1. Check /healthz and /readyz via NGINX
health_json=$(curl -fsS --max-time 5 "$BASE_URL/healthz")
echo "[$(timestamp)] /healthz -> $health_json"

ready_json=$(curl -fsS --max-time 5 "$BASE_URL/readyz")
echo "[$(timestamp)] /readyz  -> $ready_json"

# 2. Check Docker container statuses if docker is available
if command -v docker >/dev/null 2>&1; then
  unhealthy=$(docker ps --filter "name=ragops-" --format "{{.Names}}:{{.Status}}" | grep -E "unhealthy|Exited|Restarting" || true)
  if [[ -n "$unhealthy" ]]; then
    echo "[$(timestamp)] CRITICAL: Unhealthy container(s) detected: $unhealthy" >&2
    exit 1
  fi
  echo "[$(timestamp)] Docker containers healthy."
fi

# 3. Check root disk utilization
disk_pct=$(df -P / | awk 'NR==2 {gsub("%",""); print $5}')
echo "[$(timestamp)] Root filesystem utilization: ${disk_pct}%"

if (( disk_pct >= DISK_CRIT_PCT )); then
  echo "[$(timestamp)] CRITICAL: Disk usage ${disk_pct}% >= ${DISK_CRIT_PCT}%" >&2
  exit 2
elif (( disk_pct >= DISK_WARN_PCT )); then
  echo "[$(timestamp)] WARNING: Disk usage ${disk_pct}% >= ${DISK_WARN_PCT}%" >&2
fi

echo "[$(timestamp)] All health checks passed."
