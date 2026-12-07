#!/usr/bin/env bash
# Runs once, from cloud-init, after packages are installed.
set -euo pipefail
PUBLIC_IP="$1"

systemctl enable --now docker nginx
snap list aws-cli >/dev/null 2>&1 || snap install aws-cli --classic

# 2 GB of swap so the app plus monitoring stack survive memory spikes.
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

install -d -m 0755 /opt/app/releases
# 0711: the Alertmanager container runs as a different user and must be able
# to traverse this folder to read the webhook URL file (same as scripts/deploy.sh).
install -d -m 0711 /opt/app/secrets

# Nginx: serve the landing page, proxy everything else to the app container.
ln -sf /etc/nginx/sites-available/app /etc/nginx/sites-enabled/app
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

# Secrets are generated here, once. They never appear in git or Terraform code.
# "app" is allowed so the monitoring probe (http://app:8000/health) is accepted.
if [ ! -f /opt/app/.env ]; then
  umask 077
  {
    echo "DJANGO_SECRET_KEY=$(openssl rand -hex 50)"
    echo "DB_PASSWORD=$(openssl rand -hex 24)"
    echo "GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 16)"
    echo "DJANGO_ALLOWED_HOSTS=${PUBLIC_IP},localhost,127.0.0.1,app"
  } > /opt/app/.env
fi

# Placeholder so Alertmanager can load later; replace with a real webhook URL.
# monitoring/alertmanager.yml reads this exact file name.
if [ ! -f /opt/app/secrets/alert_webhook ]; then
  echo "https://example.invalid/replace-me" > /opt/app/secrets/alert_webhook
  chmod 644 /opt/app/secrets/alert_webhook
fi
