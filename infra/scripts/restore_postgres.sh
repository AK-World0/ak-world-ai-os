#!/bin/sh
set -eu

: "${POSTGRES_HOST:=postgres}"
: "${POSTGRES_PORT:=5432}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
: "${RESTORE_FILE:?RESTORE_FILE must point to a .dump file inside /backups}"

if [ "${CONFIRM_RESTORE:-}" != "YES_RESTORE_STAGING" ]; then
  echo "Restore refused. Set CONFIRM_RESTORE=YES_RESTORE_STAGING after reviewing the target database." >&2
  exit 2
fi

case "$RESTORE_FILE" in
  /backups/*.dump) ;;
  *) echo "RESTORE_FILE must be an absolute /backups/*.dump path" >&2; exit 2 ;;
esac

[ -f "$RESTORE_FILE" ] || { echo "Restore file not found: $RESTORE_FILE" >&2; exit 2; }
if [ -f "$RESTORE_FILE.sha256" ]; then
  (cd /backups && sha256sum -c "$(basename "$RESTORE_FILE.sha256")")
fi

export PGPASSWORD="$POSTGRES_PASSWORD"
pre_restore="/backups/${POSTGRES_DB}_pre_restore_$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --host "$POSTGRES_HOST" --port "$POSTGRES_PORT" --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" --format custom --compress 9 --no-owner --no-acl --file "$pre_restore"
sha256sum "$pre_restore" > "$pre_restore.sha256"

pg_restore \
  --host "$POSTGRES_HOST" \
  --port "$POSTGRES_PORT" \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --clean \
  --if-exists \
  --no-owner \
  --no-acl \
  "$RESTORE_FILE"

echo "Restore complete. Pre-restore safety backup: $pre_restore"
