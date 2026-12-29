#!/usr/bin/env bash
# Dump the Postgres database to backups/travel-<UTC timestamp>.dump (pg_dump custom format).
#
# Usage:
#   scripts/backup_db.sh                 # via `docker compose exec db` (default)
#   DATABASE_URL=postgresql://user:pass@host:5432/travel scripts/backup_db.sh   # direct pg_dump
#   BACKUP_DIR=/mnt/backups KEEP=14 scripts/backup_db.sh
#
# Env: BACKUP_DIR (./backups), KEEP (number of newest dumps to keep, default 30, 0 = keep all),
#      COMPOSE_SERVICE (db), PGUSER/PGDATABASE for the compose path (travel/travel).
# Restore with scripts/restore_db.sh <file>.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-$(cd "$(dirname "$0")/.." && pwd)/backups}"
KEEP="${KEEP:-30}"
COMPOSE_SERVICE="${COMPOSE_SERVICE:-db}"
PGUSER="${PGUSER:-travel}"
PGDATABASE="${PGDATABASE:-travel}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/travel-$STAMP.dump"

mkdir -p "$BACKUP_DIR"
tmp="$OUT.part"

if [[ -n "${DATABASE_URL:-}" ]]; then
  # SQLAlchemy URLs carry a driver suffix that libpq does not understand.
  url="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
  echo "pg_dump via DATABASE_URL -> $OUT"
  pg_dump --format=custom --no-owner --no-privileges --dbname="$url" --file="$tmp"
else
  echo "pg_dump via docker compose exec $COMPOSE_SERVICE -> $OUT"
  docker compose exec -T "$COMPOSE_SERVICE" \
    pg_dump --format=custom --no-owner --no-privileges -U "$PGUSER" "$PGDATABASE" > "$tmp"
fi

mv "$tmp" "$OUT"
size=$(du -h "$OUT" | cut -f1)
echo "wrote $OUT ($size)"

if [[ "$KEEP" -gt 0 ]]; then
  # Keep the newest $KEEP dumps; delete the rest.
  ls -1t "$BACKUP_DIR"/travel-*.dump 2>/dev/null | tail -n +"$((KEEP + 1))" | while read -r old; do
    echo "pruning $old"
    rm -f -- "$old"
  done
fi
