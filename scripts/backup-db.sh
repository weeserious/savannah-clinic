#!/usr/bin/env bash
# Database backup. Runs ON the VM as root, nightly, from the db-backup systemd
# timer (infra/vm/systemd/). Run it by hand any time: sudo systemctl start db-backup
#
#  1. pg_dump from the running Postgres container (compressed custom format).
#  2. Check the dump is a readable archive containing the clinic tables, so a
#     broken or half-written dump is never stored as if it were good.
#  3. Upload it to the backup bucket in S3 (kept 30 days, see Terraform).
#  4. Keep the newest copy on the VM as /opt/app/backups/latest.dump for a fast restore.
#  5. Record the success time for Prometheus (alert BackupMissing).
#
# Settings (environment, optional):
#   BACKUP_BUCKET    S3 bucket. Default: sav-db-backups-<aws account id>.
#                    "none" skips the upload (local testing only).
#   COMPOSE_PROJECT  App compose project (default savannah-app).
#   BACKUP_DIR       Local folder (default /opt/app/backups).
#   METRICS_DIR      node-exporter textfile folder (default /var/lib/node_exporter/textfile).
set -euo pipefail

PROJECT="${COMPOSE_PROJECT:-savannah-app}"
BACKUP_DIR="${BACKUP_DIR:-/opt/app/backups}"
METRICS_DIR="${METRICS_DIR:-/var/lib/node_exporter/textfile}"
BUCKET="${BACKUP_BUCKET:-}"

log() { echo "[db-backup] $*"; }
fail() { echo "[db-backup] FAILED: $*" >&2; exit 1; }

# Same naming as Terraform: ${name_prefix}-db-backups-${account_id}.
if [ -z "$BUCKET" ]; then
  token=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 60") || fail "cannot reach instance metadata; set BACKUP_BUCKET"
  account=$(curl -fsS -H "X-aws-ec2-metadata-token: $token" \
    http://169.254.169.254/latest/dynamic/instance-identity/document \
    | grep -o '"accountId"[^,]*' | grep -o '[0-9]\{12\}') || fail "cannot read AWS account id"
  BUCKET="sav-db-backups-$account"
fi

db=$(docker ps -q -f "label=com.docker.compose.project=$PROJECT" -f "label=com.docker.compose.service=db")
[ -n "$db" ] || fail "database container for project '$PROJECT' is not running"

install -d -m 0700 "$BACKUP_DIR"
stamp=$(date -u +%Y-%m-%dT%H%M%SZ)
work="$BACKUP_DIR/in-progress.dump"

log "dumping database ($PROJECT)"
docker exec "$db" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$work" \
  || fail "pg_dump failed"

# A valid archive lists its contents; ours must include the clinic tables.
listing=$(docker exec -i "$db" pg_restore --list < "$work") || fail "dump is not a readable archive"
for table in visits_patient visits_visit auth_user; do
  grep -q "TABLE DATA public $table " <<<"$listing" || fail "dump is missing table $table"
done
size=$(wc -c < "$work" | tr -d ' ')
log "dump ok: $size bytes"

if [ "$BUCKET" != "none" ]; then
  key="daily/clinic-$stamp.dump"
  aws s3 cp "$work" "s3://$BUCKET/$key" --only-show-errors || fail "upload to s3://$BUCKET failed"
  log "uploaded s3://$BUCKET/$key"
fi

mv -f "$work" "$BACKUP_DIR/latest.dump"

# Prometheus reads this through node-exporter's textfile collector.
# Written to a temp file and renamed, so it is never read half-written.
if install -d -m 0755 "$METRICS_DIR" 2>/dev/null; then
  cat > "$METRICS_DIR/db_backup.prom.tmp" <<EOF
# HELP clinic_db_backup_last_success_timestamp_seconds Unix time of the last successful database backup.
# TYPE clinic_db_backup_last_success_timestamp_seconds gauge
clinic_db_backup_last_success_timestamp_seconds $(date +%s)
# HELP clinic_db_backup_size_bytes Size of the last successful database backup.
# TYPE clinic_db_backup_size_bytes gauge
clinic_db_backup_size_bytes $size
EOF
  mv -f "$METRICS_DIR/db_backup.prom.tmp" "$METRICS_DIR/db_backup.prom"
fi

log "backup complete: $stamp"
