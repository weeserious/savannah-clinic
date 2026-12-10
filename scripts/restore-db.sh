#!/usr/bin/env bash
# Restore the clinic database from a backup. Runs ON the VM as root.
#
#   sudo bash scripts/restore-db.sh latest                        # newest local copy
#   sudo bash scripts/restore-db.sh s3://<bucket>/daily/<file>    # a specific day
#   sudo bash scripts/restore-db.sh /path/to/file.dump
#
# List backups in S3:  aws s3 ls s3://<bucket>/daily/
#
# What it does:
#  1. Checks the backup is a readable archive BEFORE touching anything.
#  2. Asks you to type RESTORE to confirm (or pass --yes).
#  3. Saves the CURRENT database to /opt/app/backups/pre-restore-<time>.dump,
#     so the restore itself can be undone.
#  4. Stops the app, replaces the database contents in one transaction (if
#     anything fails, nothing changes), starts the app, checks /health.
#
# Settings (environment, optional): COMPOSE_PROJECT (default savannah-app),
# BACKUP_DIR (default /opt/app/backups), HEALTH_URL (default http://127.0.0.1:8000/health).
set -euo pipefail

SOURCE="${1:-}"
CONFIRMED="${2:-}"
PROJECT="${COMPOSE_PROJECT:-savannah-app}"
BACKUP_DIR="${BACKUP_DIR:-/opt/app/backups}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8000/health}"

fail() { echo "[restore] FAILED: $*" >&2; exit 1; }
[ -n "$SOURCE" ] || fail "usage: restore-db.sh <latest | s3://bucket/key | file.dump> [--yes]"

container() {
  docker ps -aq -f "label=com.docker.compose.project=$PROJECT" -f "label=com.docker.compose.service=$1"
}
db=$(container db); app=$(container app)
[ -n "$db" ] || fail "database container for project '$PROJECT' not found"
[ -n "$app" ] || fail "app container for project '$PROJECT' not found"
docker exec "$db" true 2>/dev/null || fail "database container is not running"

install -d -m 0700 "$BACKUP_DIR"
case "$SOURCE" in
  latest) file="$BACKUP_DIR/latest.dump" ;;
  s3://*) file="$BACKUP_DIR/restore-download.dump"
          aws s3 cp "$SOURCE" "$file" --only-show-errors || fail "download failed" ;;
  *)      file="$SOURCE" ;;
esac
[ -s "$file" ] || fail "backup file $file is missing or empty"

docker exec -i "$db" pg_restore --list < "$file" > /dev/null || fail "$file is not a readable backup"
echo "[restore] backup OK: $file"
docker exec -i "$db" pg_restore --list < "$file" | grep -m1 "Archive created at" || true

if [ "$CONFIRMED" != "--yes" ]; then
  echo "This REPLACES all data in the '$PROJECT' database with the backup."
  read -r -p "Type RESTORE to continue: " answer
  [ "$answer" = "RESTORE" ] || fail "not confirmed, nothing changed"
fi

safety="$BACKUP_DIR/pre-restore-$(date -u +%Y-%m-%dT%H%M%SZ).dump"
docker exec "$db" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$safety" \
  || fail "could not save the current database first; nothing changed"
echo "[restore] current database saved to $safety (restore it the same way to undo)"

docker stop "$app" > /dev/null
echo "[restore] app stopped; restoring"
if ! docker exec -i "$db" sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --single-transaction' < "$file"; then
  docker start "$app" > /dev/null
  fail "pg_restore failed; the transaction was rolled back and the database is unchanged"
fi
docker start "$app" > /dev/null

for _ in $(seq 1 30); do
  if curl -fsS "$HEALTH_URL" > /dev/null 2>&1; then
    echo "[restore] done: app healthy"
    exit 0
  fi
  sleep 2
done
fail "restore finished but $HEALTH_URL is not healthy; check: docker logs $app"
