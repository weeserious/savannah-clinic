#!/usr/bin/env bash
# Runs ON the VM as root (via SSM Run Command), from inside the extracted release.
# Usage: bash scripts/deploy.sh <git-sha>
set -euo pipefail
SHA="$1"

# Public hostname for HTTPS. Its DNS record (Cloudflare, proxied) points at the
# Elastic IP. Cloudflare's SSL mode must be "Full (strict)": this VM has its own
# Let's Encrypt certificate for the name.
HTTPS_DOMAIN="clinic.elkardev.co.ke"

ln -sfn "/opt/app/releases/$SHA" /opt/app/current
cd /opt/app/current

# Keep Nginx's static landing page in step with the repo. (Cloud-init only
# installs it on first boot, so later changes would otherwise never arrive.)
install -m 0644 infra/vm/landing/index.html /var/www/landing/index.html

# HTTPS before the app starts, because it updates /opt/app/.env (allowed hosts,
# secure cookies) and the app reads that at start. Falls back to HTTP on failure.
bash scripts/setup-https.sh "$HTTPS_DOMAIN"

# Build first, then migrate as a separate step BEFORE the running app is touched.
# If the migration fails, set -e stops the deploy here and the current app keeps
# serving. (Letting `up` do it would remove the old app container first.)
docker compose --env-file /opt/app/.env build
docker compose --env-file /opt/app/.env up -d db
docker compose --env-file /opt/app/.env run --rm migrate
docker compose --env-file /opt/app/.env up -d

# Monitoring joins the app's network, so it starts after the app stack.
if [ -f monitoring/docker-compose.yml ]; then
  # 0711: the Alertmanager container runs as a different user and must be able
  # to traverse this folder to read the webhook URL file.
  install -d -m 0711 /opt/app/secrets
  if [ ! -f /opt/app/secrets/alert_webhook ]; then
    echo "https://example.invalid/replace-me" > /opt/app/secrets/alert_webhook
    chmod 644 /opt/app/secrets/alert_webhook
  fi
  # node-exporter reads the backup script's metrics from here (alert BackupMissing).
  install -d -m 0755 /var/lib/node_exporter/textfile
  docker compose -f monitoring/docker-compose.yml --env-file /opt/app/.env up -d
fi

# Nightly database backups: install or refresh the systemd timer. The first time,
# also take a backup straight away so the setup is proven on this deploy.
# A backup problem never fails the deploy; the BackupMissing alert reports it.
install_backups() {
  install -m 0644 infra/vm/systemd/db-backup.service infra/vm/systemd/db-backup.timer /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --now db-backup.timer
  if [ ! -f /var/lib/node_exporter/textfile/db_backup.prom ]; then
    systemctl start --no-block db-backup.service
    echo "first database backup started (journalctl -u db-backup)"
  fi
}

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health; then
    echo
    install_backups || echo "WARNING: could not set up database backups" >&2
    echo "deploy ok: $SHA"
    exit 0
  fi
  sleep 2
done
echo "health check failed after deploy of $SHA" >&2
exit 1
