#!/usr/bin/env bash
# Restore a dump made by scripts/backup_db.sh into the Postgres database.
#
# Usage:
#   scripts/restore_db.sh backups/travel-20261019-120000.dump          # via docker compose exec db
#   DATABASE_URL=postgresql://... scripts/restore_db.sh <file>          # direct pg_restore
#
# This REPLACES the current data: existing tables are dropped (--clean --if-exists) before the
# dump is loaded. Stop the api and worker services first so no run writes mid-restore:
#   docker compose stop api worker && scripts/restore_db.sh <file> && docker compose start api worker
# Then run `docker compose run --rm migrate` if the dump predates the current migrations.
set -euo pipefail

FILE="${1:-}"
if [[ -z "$FILE" || ! -f "$FILE" ]]; then
  echo "usage: $0 <backup.dump>" >&2
  exit 2
fi
COMPOSE_SERVICE="${COMPOSE_SERVICE:-db}"
PGUSER="${PGUSER:-travel}"
PGDATABASE="${PGDATABASE:-travel}"

if [[ "${CONFIRM:-}" != "yes" ]]; then
  read -r -p "This will DROP and replace all data in '$PGDATABASE' with $FILE. Type 'yes' to continue: " ans
  [[ "$ans" == "yes" ]] || { echo "aborted"; exit 1; }
fi

if [[ -n "${DATABASE_URL:-}" ]]; then
  url="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
  echo "pg_restore via DATABASE_URL <- $FILE"
  pg_restore --clean --if-exists --no-owner --no-privileges --dbname="$url" "$FILE"
else
  echo "pg_restore via docker compose exec $COMPOSE_SERVICE <- $FILE"
  docker compose exec -T "$COMPOSE_SERVICE" \
    pg_restore --clean --if-exists --no-owner --no-privileges -U "$PGUSER" -d "$PGDATABASE" < "$FILE"
fi
echo "restore complete"
