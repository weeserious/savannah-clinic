#!/usr/bin/env bash
# Runs ON the VM as root (via SSM Run Command), from inside the extracted release.
# Usage: bash scripts/deploy.sh <git-sha>
set -euo pipefail
SHA="$1"

ln -sfn "/opt/app/releases/$SHA" /opt/app/current
cd /opt/app/current

docker compose --env-file /opt/app/.env up -d --build

# Monitoring joins the app's network, so it starts after the app stack.
if [ -f monitoring/docker-compose.yml ]; then
  # Placeholder so Alertmanager can load; replace it with a real receiver URL on the VM.
  install -d -m 0711 /opt/app/secrets
  if [ ! -f /opt/app/secrets/alert_webhook ]; then
    echo "https://example.invalid/replace-me" > /opt/app/secrets/alert_webhook
    chmod 644 /opt/app/secrets/alert_webhook
  fi
  docker compose -f monitoring/docker-compose.yml --env-file /opt/app/.env up -d
fi

for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health; then
    echo
    echo "deploy ok: $SHA"
    exit 0
  fi
  sleep 2
done
echo "health check failed after deploy of $SHA" >&2
exit 1
