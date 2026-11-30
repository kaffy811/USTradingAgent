#!/usr/bin/env bash
set -euo pipefail
umask 077
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
backup_env="${US_BACKUP_ENV:-/etc/ustradingagent/backup.env}"
set -a
source "$backup_env"
set +a
: "${RESTIC_REPOSITORY:?Configure an off-host restic repository}"
: "${RESTIC_PASSWORD_FILE:?Configure the separately stored restic password}"
case "$RESTIC_REPOSITORY" in
  s3:https://*|sftp:*) ;;
  *)
    # Only the isolated CI restore drill may use an on-host temporary repository.
    if [[ "${CI:-}" != true || "${US_BACKUP_LOCAL_DRILL:-}" != 1 ]]; then
      echo 'An off-host encrypted backup destination is required.' >&2; exit 1
    fi ;;
esac
exec 9>"${backup_env}.lock"
flock -n 9 || exit 0
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
docker compose --env-file "$root/deploy/demo.env" -f "$root/compose.demo.yaml" exec -T postgres \
  sh -c 'exec pg_dump --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" --format=custom --no-owner --no-acl' > "$stage/database.dump"
cp -- "$root/deploy/demo.env" "$stage/demo.env"
printf '%s\n' '{"format":"us-demo-backup-v1","mode":"demo","lineage":"us_fresh_20261130_01"}' > "$stage/manifest.json"
# Bundle includes signing/mail configuration, encrypted by restic before upload.
# Keep the restic password in a separate password manager as well as on-server.
tar -C "$stage" -cf - database.dump demo.env manifest.json | \
  restic backup --stdin --stdin-filename us-demo-backup.tar --host us-demo --tag us-demo
restic check --read-data
# Do not automatically forget/prune remote data. Retention is an explicit admin
# action, after a verified remote restore, to avoid deleting the only good copy.
