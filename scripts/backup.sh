#!/usr/bin/env bash
# Back up the ArchMind PostgreSQL database from the compose stack.
# Usage: scripts/backup.sh [OUTPUT_DIR]      (default: ./backups)
# Writes three files next to each other:
#   archmind-<UTC time>.dump         pg_dump custom format (compressed)
#   archmind-<UTC time>.dump.sha256  checksum of the dump
#   archmind-<UTC time>.counts       Alembic revision and row count per table
# All application data is in this one database. There is no object store to copy.
# Backups hold user e-mails, password hashes and project data: keep them private.
set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE=(docker compose -f infra/docker-compose.yml)
DB_USER="${ARCHMIND_PG_USER:-archmind}"
DB_NAME="${ARCHMIND_PG_DB:-archmind}"
OUT="${1:-backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BASE="$OUT/archmind-$STAMP"

psql_q() { "${COMPOSE[@]}" exec -T postgres psql -U "$DB_USER" -d "$1" -At -c "$2"; }

COUNTS_SQL="select table_name || '|' || (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text
from information_schema.tables where table_schema = 'public' and table_type = 'BASE TABLE' order by table_name"

umask 077
mkdir -p "$OUT"

# Write to a temporary name so a failed dump never looks like a good backup.
"${COMPOSE[@]}" exec -T postgres pg_dump -U "$DB_USER" -d "$DB_NAME" --format=custom --no-owner >"$BASE.dump.part"
mv "$BASE.dump.part" "$BASE.dump"

{
  echo "alembic_revision|$(psql_q "$DB_NAME" 'select version_num from alembic_version')"
  psql_q "$DB_NAME" "$COUNTS_SQL"
} >"$BASE.counts"

(cd "$OUT" && shasum -a 256 "$(basename "$BASE.dump")" >"$(basename "$BASE.dump.sha256")")

echo "backup written: $BASE.dump"
echo "tables recorded: $(($(wc -l <"$BASE.counts") - 1))"
