#!/usr/bin/env bash
# Restore an ArchMind backup made by scripts/backup.sh into the compose Postgres.
# Usage: scripts/restore.sh BACKUP.dump [TARGET_DB]
#   TARGET_DB defaults to archmind_restore, a scratch database. The live database
#   is not touched. Use it to prove a backup works.
#   To replace the live database, stop the api first, then pass TARGET_DB=archmind
#   and set ARCHMIND_RESTORE_CONFIRM=replace. The target is dropped and recreated.
# After restoring, the Alembic revision and row counts are compared with
# BACKUP.counts (written by backup.sh). Exit code 0 means they match.
set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE=(docker compose -f infra/docker-compose.yml)
DB_USER="${ARCHMIND_PG_USER:-archmind}"
LIVE_DB="${ARCHMIND_PG_DB:-archmind}"
DUMP="${1:?usage: scripts/restore.sh BACKUP.dump [TARGET_DB]}"
TARGET="${2:-archmind_restore}"
BASE="${DUMP%.dump}"

[[ -f "$DUMP" ]] || { echo "no such file: $DUMP" >&2; exit 1; }
[[ "$TARGET" =~ ^[a-z_][a-z0-9_]*$ ]] || { echo "bad database name: $TARGET" >&2; exit 1; }
if [[ "$TARGET" == "$LIVE_DB" && "${ARCHMIND_RESTORE_CONFIRM:-}" != "replace" ]]; then
  echo "refusing to replace the live database $LIVE_DB." >&2
  echo "Stop the api, then run again with ARCHMIND_RESTORE_CONFIRM=replace." >&2
  exit 1
fi

psql_q() { "${COMPOSE[@]}" exec -T postgres psql -U "$DB_USER" -d "$1" -At -c "$2"; }

COUNTS_SQL="select table_name || '|' || (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text
from information_schema.tables where table_schema = 'public' and table_type = 'BASE TABLE' order by table_name"

# 1. The file must be the one that was backed up.
if [[ -f "$DUMP.sha256" ]]; then
  (cd "$(dirname "$DUMP")" && shasum -a 256 -c "$(basename "$DUMP").sha256") || { echo "checksum mismatch" >&2; exit 1; }
else
  echo "warning: $DUMP.sha256 not found, skipping checksum" >&2
fi

# 2. Fresh target database.
psql_q postgres "drop database if exists \"$TARGET\" with (force)" >/dev/null
psql_q postgres "create database \"$TARGET\"" >/dev/null

# 3. Load. Any error stops the restore.
"${COMPOSE[@]}" exec -T postgres pg_restore -U "$DB_USER" -d "$TARGET" --no-owner --exit-on-error <"$DUMP"

# 4. Integrity check: Alembic revision and row counts must equal the recorded ones.
if [[ ! -f "$BASE.counts" ]]; then
  echo "restored into $TARGET. $BASE.counts not found, so counts were NOT compared." >&2
  exit 0
fi
NOW="$(
  echo "alembic_revision|$(psql_q "$TARGET" 'select version_num from alembic_version')"
  psql_q "$TARGET" "$COUNTS_SQL"
)"
if diff "$BASE.counts" <(printf '%s\n' "$NOW"); then
  echo "restore ok: $TARGET matches the backup (Alembic revision and row counts)"
else
  echo "restore FAILED the integrity check: differences above (< backup, > restored)" >&2
  exit 1
fi
