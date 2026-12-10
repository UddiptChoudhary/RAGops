#!/usr/bin/env bash
# Restore FAISS index and uploads from a verified backup archive
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <path-to-ragops_data_TIMESTAMP.tar.gz>" >&2
  exit 1
fi

ARCHIVE_PATH="$1"
CONTAINER_NAME="${RAG_CONTAINER_NAME:-ragops-api}"
BASE_URL="${RAGOPS_BASE_URL:-http://127.0.0.1}"

if [[ ! -f "$ARCHIVE_PATH" ]]; then
  echo "ERROR: Backup archive not found: $ARCHIVE_PATH" >&2
  exit 1
fi

if [[ -f "${ARCHIVE_PATH}.sha256" ]]; then
  echo "Verifying SHA-256 checksum..."
  (cd "$(dirname "$ARCHIVE_PATH")" && sha256sum -c "$(basename "${ARCHIVE_PATH}.sha256")")
fi

echo "Restoring persistent data into $CONTAINER_NAME:/app/data..."
docker cp "$ARCHIVE_PATH" "$CONTAINER_NAME:/tmp/restore_payload.tar.gz"
docker exec -u root "$CONTAINER_NAME" sh -c \
  "rm -rf /app/data/faiss_index/* /app/data/uploads/* && \
   tar -xzf /tmp/restore_payload.tar.gz -C /app/data && \
   chown -R raguser:raggroup /app/data && \
   rm -f /tmp/restore_payload.tar.gz"

echo "Restarting $CONTAINER_NAME to reload FAISS index cleanly..."
docker restart "$CONTAINER_NAME"

for i in $(seq 1 15); do
  if curl -fsS "$BASE_URL/readyz"; then
    echo ""
    echo "Restore verified healthy via /readyz!"
    exit 0
  fi
  sleep 2
done

echo "ERROR: Service did not become ready after restore." >&2
exit 1
