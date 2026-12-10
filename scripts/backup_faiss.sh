#!/usr/bin/env bash
# Automated backup of FAISS persistent volume & uploaded documents with SHA-256 verification
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/ragops}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
CONTAINER_NAME="${RAG_CONTAINER_NAME:-ragops-api}"
TS="$(date -u +%Y%m%d_%H%M%S)"
ARCHIVE_NAME="ragops_data_${TS}.tar.gz"

mkdir -p "$BACKUP_DIR"

echo "[$TS] Creating backup $BACKUP_DIR/$ARCHIVE_NAME from $CONTAINER_NAME:/app/data..."

if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  docker exec "$CONTAINER_NAME" tar -czf - -C /app/data faiss_index uploads > "$BACKUP_DIR/$ARCHIVE_NAME"
elif [[ -d /var/lib/ragops/faiss_index ]]; then
  tar -czf "$BACKUP_DIR/$ARCHIVE_NAME" -C /var/lib/ragops faiss_index uploads
else
  echo "ERROR: Neither running container '$CONTAINER_NAME' nor /var/lib/ragops found." >&2
  exit 1
fi

sha256sum "$BACKUP_DIR/$ARCHIVE_NAME" > "$BACKUP_DIR/${ARCHIVE_NAME}.sha256"

# Prune old backups
find "$BACKUP_DIR" -name "ragops_data_*.tar.gz*" -mtime +"$RETENTION_DAYS" -delete

echo "[$TS] Backup completed: $BACKUP_DIR/$ARCHIVE_NAME ($(du -h "$BACKUP_DIR/$ARCHIVE_NAME" | cut -f1))"
