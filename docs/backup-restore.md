# Backup and restore

## What is backed up

All ArchMind data is in one PostgreSQL database (`archmind` in the compose service `postgres`, volume `pgdata`). This includes users, password hashes, sessions, projects, briefs, design options, rate tables, ratings, actual costs, interiors, pilot feedback (`pilot_feedback`), usage events (`usage_events`), stored Idempotency-Key responses (`idempotency_keys`) and the audit log.

New tables are covered without changing the scripts. `backup.sh` dumps the whole database with `pg_dump`, so every table in it is in the dump. It records the row count of every base table in the `public` schema, found by querying `information_schema` at run time, and `restore.sh` compares those counts after the restore. The three tables above appear in the `.counts` file like any other (check: `grep -E '^(pilot_feedback|usage_events|idempotency_keys)\|' archmind-*.counts`). Nothing is listed by name in the scripts.

There are no stored files. The code has no upload or object-store path (`archmind.retention.stored_files` returns an empty list), and the compose stack has no MinIO. The S3 settings were removed. If file storage is added later, this runbook and the scripts must be extended.

There is no Redis in the compose stack, so there is nothing to back up for it.

Not backed up: the code, the images, and `.env` files (they hold settings such as `ARCHMIND_METRICS_TOKEN`). Keep those in git and in your own secret store.

## Scripts

| Script | What it does |
|---|---|
| `scripts/backup.sh [OUTPUT_DIR]` | runs `pg_dump` (custom format) inside the postgres container; writes `archmind-<UTC time>.dump`, `.dump.sha256` and `.counts` (Alembic revision and row count per table). Default folder is `./backups`, which is git-ignored. |
| `scripts/restore.sh BACKUP.dump [TARGET_DB]` | checks the checksum, creates a fresh database, runs `pg_restore`, then compares the Alembic revision and row counts with the `.counts` file. Exit code 0 means they match. Default target is the scratch database `archmind_restore`. |

Both need Docker running and the stack's postgres container up (`make up`, or `docker compose -f infra/docker-compose.yml up -d --wait postgres`). The tools run inside the container, so the Postgres version always matches (16). Override the user or database with `ARCHMIND_PG_USER` and `ARCHMIND_PG_DB` if you changed them.

The backup holds e-mail addresses, password hashes, customer project data, free-text pilot feedback comments and the stored first responses of idempotent requests (which can contain project names and brief details). Treat the files as secrets: the script creates them readable by the owner only. Copy them off the machine, encrypted.

## Take a backup

```sh
scripts/backup.sh /path/to/private/backups
```

Check the last lines say `backup written` and a table count. The dump is a consistent snapshot, so the stack can keep running.

To run it daily with cron (adjust the path; the user needs Docker access):

```
15 2 * * * cd /path/to/archmind-ai && scripts/backup.sh /path/to/private/backups >>/path/to/private/backup.log 2>&1
```

Nothing schedules backups for you. Pruning old files is also manual.

## Prove a backup works (safe, any time)

This restores into a scratch database and leaves the live one alone:

```sh
scripts/restore.sh /path/to/private/backups/archmind-20260101T021500Z.dump
```

Expected last line: `restore ok: archmind_restore matches the backup (Alembic revision and row counts)`. A checksum error, a `pg_restore` error or a count difference stops it with a non-zero exit code. Drop the scratch database afterwards:

```sh
docker compose -f infra/docker-compose.yml exec -T postgres psql -U archmind -d postgres -c 'drop database archmind_restore'
```

Do this check after every change to the backup process, and at least monthly.

## Restore into production (replace the live database)

This destroys the current data in the database. Be sure first, and keep the failed database's last backup if one exists.

1. Pick the backup file. Check its `.sha256` and `.counts` files are next to it.
2. Stop the application, so nothing writes during the restore:
   `docker compose -f infra/docker-compose.yml stop web api`
3. Make sure postgres is up:
   `docker compose -f infra/docker-compose.yml up -d --wait postgres`
   If the data volume was lost, this gives an empty server, which is fine: the script creates the database.
4. Restore, confirming the replace:
   `ARCHMIND_RESTORE_CONFIRM=replace scripts/restore.sh /path/to/backup.dump archmind`
   It must end with `restore ok: archmind matches the backup`.
5. Start the application:
   `docker compose -f infra/docker-compose.yml up -d --wait`
   The api applies any newer Alembic migrations on start, so restoring an older backup into newer code is safe. Restoring a backup from a newer schema into older code is not: run the code version that matches.
6. Check: `curl -i localhost:8000/api/v1/ready` returns 200. This runs a database query, so it shows the restored database is in use. `make smoke` checks the liveness URL (`/api/v1/health`, no database query) and the web page. A slow start can make `up --wait` report failure while the stack is fine, so check the URL yourself.
7. Log in as an admin and open a project you know. Sessions in the backup are restored, so users may stay logged in; sessions expire after 12 hours.

## Integrity checks

Done by `restore.sh` automatically: SHA-256 of the file, `pg_restore` without errors, same Alembic revision, same row count for every table in `public`. Row counts do not prove every value is right. A restored backup also brings back data deleted since it was taken, including projects removed on request or by the retention command (see [data-export.md](data-export.md)); delete them again after a restore if that matters. For extra assurance, after a restore run `make test` against a Postgres, or compare a few known records by eye.

## Recovery assumptions

- RPO (data you can lose): everything written since the last good backup. With one daily backup that is up to 24 hours. This is an assumption, not a measured or promised figure, because nothing schedules backups.
- RTO (time to recover): not measured. The steps are one restore command plus a stack start; on a small database expect minutes. Measure it on your own data and write the number here.
- No point-in-time recovery: WAL archiving is not set up.
- No replica or automatic failover.

## Verification status (read this)

- `bash -n` passes on both scripts. `shellcheck` was not available, so it was not run.
- The restore was NOT exercised against the Docker stack: Docker was not started for this change. CI does not run the scripts either.
- The scripts were exercised against a throwaway local PostgreSQL server using a stand-in `docker` command that ran the same `psql`, `pg_dump` and `pg_restore` calls against it. The schema was three hand-made tables, not the real Alembic schema. Checked: backup, restore into scratch, restore over a database named `archmind`, a refusal to replace the live name without confirmation, a failure on a tampered row count, and a failure on a corrupted dump. That shows the script logic. It does not prove the real schema or the compose container.
- Before relying on this, run "Prove a backup works" once on a real stack and record the date and result in the Jira ticket.
