#!/usr/bin/env bash
# Ubuntu 22.04/24.04 LTS Server Bootstrap for RAGOps
# Run as root or with sudo: sudo bash infra/linux/setup_ubuntu.sh
set -euo pipefail

APP_USER="ragops"
APP_GROUP="ragops"
APP_DIR="/opt/ragops"
DATA_DIR="/var/lib/ragops"
BACKUP_DIR="/var/backups/ragops"
LOG_DIR="/var/log/ragops"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: Run this script as root (sudo)." >&2
  exit 1
fi

echo "[1/7] Installing base system administration & security packages..."
apt-get update -y
apt-get install -y --no-install-recommends \
  ca-certificates curl gnupg ufw fail2ban jq logrotate rsync tar

echo "[2/7] Creating dedicated service user and group ($APP_USER)..."
if ! getent group "$APP_GROUP" >/dev/null; then
  groupadd --system "$APP_GROUP"
fi
if ! id -u "$APP_USER" >/dev/null 2>&1; then
  useradd --system --gid "$APP_GROUP" --home-dir "$APP_DIR" --shell /bin/bash "$APP_USER"
fi
if getent group docker >/dev/null; then
  usermod -aG docker "$APP_USER"
fi

echo "[3/7] Configuring filesystem hierarchy and strict permissions..."
mkdir -p "$APP_DIR" "$DATA_DIR/faiss_index" "$DATA_DIR/uploads" "$BACKUP_DIR" "$LOG_DIR"
chown -R "$APP_USER:$APP_GROUP" "$APP_DIR" "$DATA_DIR" "$BACKUP_DIR" "$LOG_DIR"
chmod 750 "$APP_DIR" "$DATA_DIR" "$BACKUP_DIR" "$LOG_DIR"
chmod 750 "$DATA_DIR/faiss_index" "$DATA_DIR/uploads"

if [[ -f "$APP_DIR/.env" ]]; then
  chown "$APP_USER:$APP_GROUP" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
fi

echo "[4/7] Hardening SSH configuration (key-only auth, no root login)..."
mkdir -p /etc/ssh/sshd_config.d
cat >/etc/ssh/sshd_config.d/99-ragops-hardening.conf <<'EOF'
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
ChallengeResponseAuthentication no
X11Forwarding no
MaxAuthTries 3
EOF
sshd -t && systemctl reload ssh || systemctl reload sshd || true

echo "[5/7] Configuring UFW firewall (allow SSH 22, HTTP 80, HTTPS 443)..."
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'SSH'
ufw allow 80/tcp comment 'HTTP NGINX'
ufw allow 443/tcp comment 'HTTPS NGINX'
ufw --force enable

echo "[6/7] Installing systemd units, logrotate, and cron jobs..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
install -m 0644 "$SCRIPT_DIR/systemd/ragops-compose.service" /etc/systemd/system/ragops-compose.service
install -m 0644 "$SCRIPT_DIR/systemd/ragops-native-api.service" /etc/systemd/system/ragops-native-api.service
install -m 0644 "$SCRIPT_DIR/logrotate/ragops" /etc/logrotate.d/ragops
install -m 0644 "$SCRIPT_DIR/cron/ragops-backup" /etc/cron.d/ragops-backup

systemctl daemon-reload
systemctl enable ragops-compose.service

echo "[7/7] Setup complete!"
echo "Next steps:"
echo "  1. Copy repository files into $APP_DIR"
echo "  2. Create $APP_DIR/.env (chmod 600) from .env.example"
echo "  3. Start stack with: sudo systemctl start ragops-compose.service"
