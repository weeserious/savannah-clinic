#!/usr/bin/env bash
# Sets up HTTPS with a free Let's Encrypt certificate. Runs ON the VM as root,
# from deploy.sh, on every deploy. Safe to re-run: once the certificate exists
# it only re-installs the Nginx config.
#
# It never leaves the site down: if anything fails it falls back to the
# plain-HTTP config and prints a WARNING, and the deploy carries on.
#
# Usage: bash scripts/setup-https.sh <domain>
set -euo pipefail
DOMAIN="$1"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
APP_ENV=/opt/app/.env
SITE=/etc/nginx/sites-available/app
WEBROOT=/var/www/certbot
CERT="/etc/letsencrypt/live/$DOMAIN/fullchain.pem"

# Set KEY=VALUE in the app's .env, replacing any existing value.
set_env() {
  if grep -q "^$1=" "$APP_ENV"; then
    sed -i "s|^$1=.*|$1=$2|" "$APP_ENV"
  else
    echo "$1=$2" >> "$APP_ENV"
  fi
}

# Install an Nginx config; if Nginx rejects it, put the previous one back.
apply_nginx() {
  cp "$SITE" "$SITE.previous"
  install -m 0644 "$1" "$SITE"
  if nginx -t; then
    systemctl reload nginx
  else
    echo "nginx rejected the new config; restoring the previous one" >&2
    cp "$SITE.previous" "$SITE"
    systemctl reload nginx
    return 1
  fi
}

fall_back_to_http() {
  echo "WARNING: HTTPS not enabled: $1" >&2
  echo "WARNING: the site keeps serving plain HTTP. See README > HTTPS." >&2
  apply_nginx "$REPO/infra/vm/nginx-app.conf" || true
  set_env DJANGO_HTTPS 0
  exit 0
}

install -d -m 0755 "$WEBROOT"

# Django must accept requests for the domain name, not just the IP.
if ! grep -q "^DJANGO_ALLOWED_HOSTS=" "$APP_ENV"; then
  set_env DJANGO_ALLOWED_HOSTS "localhost,127.0.0.1,app,$DOMAIN"
elif ! grep -qE "^DJANGO_ALLOWED_HOSTS=(.*,)?${DOMAIN//./\\.}(,.*)?$" "$APP_ENV"; then
  sed -i "s|^DJANGO_ALLOWED_HOSTS=\(.*\)$|DJANGO_ALLOWED_HOSTS=\1,$DOMAIN|" "$APP_ENV"
fi

if ! command -v certbot >/dev/null; then
  DEBIAN_FRONTEND=noninteractive apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq certbot
fi

if [ ! -f "$CERT" ]; then
  # The HTTP config serves the challenge folder that Let's Encrypt checks.
  apply_nginx "$REPO/infra/vm/nginx-app.conf" || fall_back_to_http "nginx config invalid"
  # Renewals run automatically (certbot's systemd timer) and reload Nginx.
  certbot certonly --webroot -w "$WEBROOT" -d "$DOMAIN" \
    --non-interactive --agree-tos --register-unsafely-without-email \
    --deploy-hook "systemctl reload nginx" \
    || fall_back_to_http "certbot could not get a certificate for $DOMAIN"
fi

RENDERED="$(mktemp)"
sed "s/__DOMAIN__/$DOMAIN/g" "$REPO/infra/vm/nginx-app-https.conf" > "$RENDERED"
apply_nginx "$RENDERED" || fall_back_to_http "HTTPS nginx config invalid"
rm -f "$RENDERED"

# Check HTTPS is reachable from outside (through the public address, so this
# also catches port 443 being closed in the AWS security group). The landing
# page is served by Nginx itself, so this doesn't depend on the app.
if ! curl -fsS -o /dev/null --max-time 15 "https://$DOMAIN/"; then
  fall_back_to_http "https://$DOMAIN/ is not reachable (is port 443 open in the security group?)"
fi

set_env DJANGO_HTTPS 1
echo "HTTPS ok: https://$DOMAIN/"
