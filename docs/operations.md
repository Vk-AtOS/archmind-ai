# Operations

For the person who runs the stack. Developers: see [development.md](development.md). Backups: see [backup-restore.md](backup-restore.md).

What exists today: a local Docker Compose stack of four services. There is no hosted deployment, no worker, no object store, no metrics endpoint and no log shipping. Run it on a trusted machine or behind your own reverse proxy and TLS. This document was written from the code and compose file; it was not checked on a live deployment.

## Services

| Service | Image or build | Port | Notes |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | 127.0.0.1:55432 to 5432 | All data. Volume `pgdata`. |
| `redis` | `redis:7-alpine` | none on the host | Runs, but no code uses it yet. |
| `api` | `apps/api/Dockerfile` | 8000 | FastAPI under uvicorn. Applies Alembic migrations, then serves. |
| `web` | `apps/web/Dockerfile` | 3000 | Next.js. Proxies `/api/*` to the api. |

The database password in compose (`archmind`) is a development default. Change it before exposing anything beyond one machine, and do not publish port 55432 beyond loopback.

## Configuration

The api reads environment variables with the prefix `ARCHMIND_` (and a `.env` file in its working directory). Source: `apps/api/archmind/config.py`. In compose the api gets its variables from `.env.example` plus the two overrides in `infra/docker-compose.yml`. A root `.env` file does not reach the compose api: to change a value, edit the `environment:` block in the compose file.

| Variable | Default | Effect |
|---|---|---|
| `ARCHMIND_ENV` | `dev` | Shown by the health endpoint. Any value other than `dev` makes the session cookie `Secure`, so the browser only returns it over HTTPS. Use `dev` only for local HTTP. |
| `ARCHMIND_DATABASE_URL` | `postgresql+psycopg://archmind:archmind@localhost:55432/archmind` | Database connection. Compose overrides the host to `postgres:5432`. Also used by Alembic. |
| `ARCHMIND_REDIS_URL` | `redis://localhost:6379/0` | Defined, not used by any code. |
| `ARCHMIND_S3_ENDPOINT`, `ARCHMIND_S3_BUCKET` | `http://localhost:9000`, `archmind` | Defined, not used. No object store exists. |
| `ARCHMIND_LLM_PROVIDER` | `mock` | Defined, not read by any code. No model is called. |
| `ARCHMIND_TEST_DATABASE_URL` | local compose Postgres, database `archmind_test` | Tests only. |
| `ARCHMIND_ADMIN_PASSWORD` | unset | Read by `create-admin` instead of prompting. Do not leave it in shell history or files. |

Web: `API_URL` (default `http://localhost:8000`, compose sets `http://api:8000`) is a build argument. Next.js reads it at build time, so changing it needs a rebuild of the web image.

Secrets: there are no API keys in this stack. Never put real credentials in `.env.example`; the repo is public.

## Start and stop

```sh
make up      # build, start, wait for health checks
make down    # stop and remove containers; the database volume stays
```

`make up` uses `up --wait`. With a slow first build or a slow API start it can report failure although the stack comes up. Do not rely on the exit code alone: check `curl -i localhost:8000/api/v1/health` returns HTTP 200, and check that the running image has your new code (rebuild with `docker compose -f infra/docker-compose.yml build api`, then `up -d`).

To restart one service: `docker compose -f infra/docker-compose.yml restart api`.

To delete all data as well: `docker compose -f infra/docker-compose.yml down -v`. This cannot be undone.

## Health checks

- API: `GET /api/v1/health` returns `{"status":"ok","version":...,"env":...}` with HTTP 200. It checks that the process answers. It does NOT check the database, so a 200 does not prove Postgres is reachable.
- Database: `docker compose -f infra/docker-compose.yml exec postgres pg_isready -U archmind`.
- Web: `curl -fsS localhost:3000` returns the home page. The page text `API ok` shows the web server reached the API.
- All of the above: `make smoke`.
- Compose health checks: postgres, redis and api each have one; `docker compose -f infra/docker-compose.yml ps` shows the state.

There is no readiness endpoint that checks the database. If the database is down, API calls that need it return HTTP 500.

## Logs

```sh
make logs                                              # all services, follow
docker compose -f infra/docker-compose.yml logs --tail 200 api
```

The api writes uvicorn's default access and error logs to stdout. There is no structured logging and no request or correlation ID today. Passwords are not logged by the login route. The security log lives in the database: admins can read the audit log with `GET /api/v1/audit` (last 200 events of the admin's organisation: logins, user creation, rate table changes; no prices or passwords). Failed logins are stored with no organisation, so this endpoint does not show them; read the `audit_events` table.

## Create an admin

```sh
make admin ORG="My Org" EMAIL=owner@example.com NAME="Owner"
```

It runs `python -m archmind.cli create-admin` in the api container and prompts for a password of at least 12 characters (or reads `ARCHMIND_ADMIN_PASSWORD`). It creates the organisation, the user and an `admin` membership, and writes an audit event. It fails if the e-mail already exists. The e-mail must be an address the login form accepts: reserved domains such as `.local` are rejected, both here and at login, so use a real domain.

Further users: an admin calls `POST /api/v1/users` with e-mail, name, role and a temporary password of at least 12 characters. Roles: `admin`, `project_manager`, `reviewer`, `contributor`, `viewer`.

Locked out? Five failed logins for one account from one network, or twenty from all networks, lock the account for 15 minutes. It clears by itself.

## Upgrade

1. Take a backup: `scripts/backup.sh /path/to/private/backups`.
2. Get the new code: `git pull`.
3. Rebuild and start: `make up`.
4. The api container runs `alembic upgrade head` before it serves, so migrations apply on start. Watch `docker compose -f infra/docker-compose.yml logs api` for migration errors; if one fails the api does not start.
5. Check `curl -i localhost:8000/api/v1/health` returns 200 and `make smoke` passes. Do not trust the `make up` exit code on its own (see Start and stop).
6. Confirm the new code is running: the image must have been rebuilt. `docker compose -f infra/docker-compose.yml images api` shows its creation time. The `version` in the health response comes from `apps/api/archmind/__init__.py` and may not change between releases.

Rollback: restore the backup from step 1 with the old code (see [backup-restore.md](backup-restore.md)). Migrations have downgrade steps and CI tests them, but a data-changing downgrade can lose data, so a backup is the safe path.

## Common failures

| Symptom | Likely cause and fix |
|---|---|
| `make up` fails but containers are running | Slow API start. Check the health URL for HTTP 200. |
| Fix not visible after `make up` | Old image. Rebuild the service, then recreate it. |
| Login fails for a valid admin | E-mail on a `.local` or other reserved domain. Create the admin with a real domain. |
| Login succeeds, then every call says "not signed in" | `ARCHMIND_ENV` is not `dev` and you are on plain HTTP: the Secure cookie is not sent back. Use HTTPS. |
| HTTP 429 on login | Lockout, 15 minutes. |
| API 500 errors on every data call | Postgres is down or the URL is wrong. `pg_isready`, then `docker compose ... logs api`. |
| Web shows an API error after moving the API | `API_URL` is fixed at build time. Rebuild web. |
| API container restarts in a loop | Migration failed or database unreachable. Read `logs api`. |

## Known limits

No worker, queue, object store, metrics, tracing, alerting, TLS termination, automatic backups, high availability or hosted deployment exist in this repository. Rules and sample prices in the application are provisional and are not engineering advice.
