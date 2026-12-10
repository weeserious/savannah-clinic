#!/usr/bin/env bash
# Runs ON the VM as root (via SSM Run Command), from inside the extracted release.
# Usage: bash scripts/deploy.sh <git-sha>
set -euo pipefail
SHA="$1"

# Public hostname for HTTPS. sslip.io resolves it to the Elastic IP, no DNS setup
# needed. To move to your own domain, point its A record at the IP and change this.
HTTPS_DOMAIN="13-247-132-41.sslip.io"

ln -sfn "/opt/app/releases/$SHA" /opt/app/current
cd /opt/app/current

# Keep Nginx's static landing page in step with the repo. (Cloud-init only
# installs it on first boot, so later changes would otherwise never arrive.)
install -m 0644 infra/vm/landing/index.html /var/www/landing/index.html

# HTTPS before the app starts, because it updates /opt/app/.env (allowed hosts,
# secure cookies) and the app reads that at start. Falls back to HTTP on failure.
bash scripts/setup-https.sh "$HTTPS_DOMAIN"

docker compose --env-file /opt/app/.env up -d --build

# Monitoring joins the app's network, so it starts after the app stack.
if [ -f monitoring/docker-compose.yml ]; then
  # 0711: the Alertmanager container runs as a different user and must be able
  # to traverse this folder to read the webhook URL file.
  install -d -m 0711 /opt/app/secrets
  if [ ! -f /opt/app/secrets/alert_webhook ]; then
    echo "https://example.invalid/replace-me" > /opt/app/secrets/alert_webhook
    chmod 644 /opt/app/secrets/alert_webhook
  fi
  docker compose -f monitoring/docker-compose.yml --env-file /opt/app/.env up -d
fi

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health; then
    echo
    echo "deploy ok: $SHA"
    exit 0
  fi
  sleep 2
done
echo "health check failed after deploy of $SHA" >&2
exit 1
