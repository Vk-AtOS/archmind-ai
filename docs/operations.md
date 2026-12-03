# Operations

For the person who runs the stack. Developers: see [development.md](development.md). Backups: see [backup-restore.md](backup-restore.md).

What exists today: a local Docker Compose stack of three services. There is no hosted deployment, no worker, no object store and no log shipping. There is a token-protected metrics endpoint (see Metrics). Run it on a trusted machine or behind your own reverse proxy and TLS. This document was written from the code and compose file; it was not checked on a live deployment.

## Services

| Service | Image or build | Port | Notes |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | 127.0.0.1:55432 to 5432 | All data. Volume `pgdata`. |
| `api` | `apps/api/Dockerfile` | 8000 | FastAPI under uvicorn. Applies Alembic migrations, then serves. |
| `web` | `apps/web/Dockerfile` | 3000 | Next.js. Proxies `/api/*` to the api. |

The database password in compose (`archmind`) is a development default. Change it before exposing anything beyond one machine, and do not publish port 55432 beyond loopback.

## Configuration

The api reads environment variables with the prefix `ARCHMIND_` (and a `.env` file in its working directory). Source: `apps/api/archmind/config.py`. Compose passes the optional root `.env` to the api container (`env_file` in `infra/docker-compose.yml`, `required: false`) and then sets `ARCHMIND_DATABASE_URL` itself, so that one value in `.env` is overridden. `.env.example` is only a template: copy it to `.env` (git-ignored) to use it. With no `.env`, the defaults below apply. The web container reads no `ARCHMIND_` settings. After editing `.env`, recreate the api: `docker compose -f infra/docker-compose.yml up -d api`.

The settings are validated at start. If the values are wrong the API exits with an error message; read it with `docker compose -f infra/docker-compose.yml logs api`.

| Variable | Default | Effect |
|---|---|---|
| `ARCHMIND_ENV` | `dev` | Shown by the health endpoint. Any value other than `dev` makes the session cookie `Secure`, so the browser only returns it over HTTPS. Use `dev` only for local HTTP. |
| `ARCHMIND_PUBLIC_URL` | `http://localhost:3000` | Where users reach the app. Outside `dev` it must start with `https://`, or the API refuses to start (otherwise the browser would drop the cookie and login would silently do nothing). |
| `ARCHMIND_LOG_LEVEL` | `INFO` | Log level of the API (Python level names, case-insensitive). |
| `ARCHMIND_METRICS_TOKEN` | empty | `/metrics` answers 404 until a token is set, then needs `Authorization: Bearer <token>`. |
| `ARCHMIND_RETENTION_DAYS` | `0` | Days after a project's last activity before the retention command lists it. `0` keeps everything. See Data lifecycle. |
| `ARCHMIND_DATABASE_URL` | `postgresql+psycopg://archmind:archmind@localhost:55432/archmind` | Database connection. Compose overrides the host to `postgres:5432`. Also used by Alembic. |
| `ARCHMIND_LLM_PROVIDER` | `mock` | The chat assistant's provider (docs/assistant.md): `mock` is the built-in assistant, no model and no network; `anthropic` calls Claude. Any other value makes the assistant answer 503 (it never falls back to `mock` silently). |
| `ARCHMIND_LLM_MODEL` | `claude-fable-5-2` | Model id used when the provider is `anthropic`. |
| `ARCHMIND_LLM_TIMEOUT_S` | `60` | Seconds to wait for one Claude call. |
| `ARCHMIND_LLM_MAX_TOKENS` | `2000` | `max_tokens` of each Claude call (256 to 16000). |
| `ARCHMIND_ASSISTANT_MESSAGES_PER_MINUTE` | `20` | Chat messages one user may send per minute; more get HTTP 429. |
| `ANTHROPIC_API_KEY` | unset | Not an `ARCHMIND_` setting: the Claude provider reads it from the API's environment at each call. With `ARCHMIND_LLM_PROVIDER=anthropic` and no key, the assistant answers 503 with a message naming the variable. It is never stored, logged or returned. Compose passes the root `.env` to the api container, so the key can be set there on a server (git-ignored file). |
| `ARCHMIND_TEST_DATABASE_URL` | local compose Postgres, database `archmind_test` | Tests only. |
| `ARCHMIND_ADMIN_PASSWORD` | unset | Read by `create-admin` instead of prompting. Do not leave it in shell history or files. |
| `ARCHMIND_DEMO_PASSWORD` | unset | Read by `demo-seed` and `demo-reset` (at least 12 characters). If unset, a password is generated per demo user and printed once. Not a setting of the running API. |

Web: `API_URL` (default `http://localhost:8000`, compose sets `http://api:8000`) is a build argument. Next.js reads it at build time, so changing it needs a rebuild of the web image.

Secrets: there are no API keys in this stack. Never put real credentials in `.env.example`; the repo is public. The metrics token and any demo or admin password belong in your own secret store, not in git.

## Start and stop

```sh
make up      # build, start, wait for health checks
make down    # stop and remove containers; the database volume stays
```

`make up` uses `up --wait`. With a slow first build or a slow API start it can report failure although the stack comes up. Do not rely on the exit code alone: check `curl -i localhost:8000/api/v1/ready` returns HTTP 200, and check that the running image has your new code (rebuild with `docker compose -f infra/docker-compose.yml build api`, then `up -d`).

To restart one service: `docker compose -f infra/docker-compose.yml restart api`.

To delete all data as well: `docker compose -f infra/docker-compose.yml down -v`. This cannot be undone.

## Health checks

- Liveness: `GET /api/v1/health` returns `{"status":"ok","version":...,"env":...}` with HTTP 200. It only shows that the process answers. It does NOT touch the database, so a 200 does not prove Postgres is reachable. `make smoke` uses this one.
- Readiness: `GET /api/v1/ready` runs `SELECT 1` with a 2 second statement timeout and returns `{"status":"ready"}` with HTTP 200. If the query fails it returns HTTP 503 `database unavailable` and logs a warning. Use this one to decide whether the API can serve.
- Compose: the api health check calls `/api/v1/ready`, so a database failure marks the api container unhealthy in `docker compose -f infra/docker-compose.yml ps`. There is no restart policy, so Compose does not restart it. The web service waits for a healthy api. Postgres has its own `pg_isready` check.
- Database: `docker compose -f infra/docker-compose.yml exec postgres pg_isready -U archmind`.
- Web: `curl -fsS localhost:3000` returns the home page. The page text `API ok` shows the web server reached the API.
- Liveness and the web page together: `make smoke`.

## Logs

```sh
make logs                                              # all services, follow
docker compose -f infra/docker-compose.yml logs --tail 200 api
```

The api writes one JSON object per line to stdout. Fields: `ts` (UTC), `level`, `logger`, `msg`, `request_id`, and for a signed-in request `org_id` and `user_id`. Each finished request logs one `request` line with `method`, `route`, `status` and `duration_ms`. The route is the route template, not the URL, so ids and query strings are not logged. An unhandled error logs one `unhandled error` line with the stack trace.

Request ids: every response carries an `X-Request-ID` header. If the caller sends a valid `X-Request-ID` (1 to 64 letters, digits, `.`, `_` or `-`) it is reused, otherwise the API makes one. To follow one request, filter the log on its `request_id`.

What is kept out: request bodies, headers and cookies are never logged. E-mail addresses and values that follow words such as `password`, `token`, `secret`, `authorization` or `cookie` are replaced with `[email]` or `[redacted]`. This is a best-effort filter on the log text. Do not rely on it to make it safe to log secrets.

There is no log shipping or retention. The web container and Postgres log in their own formats. The security log lives in the database: admins can read the audit log with `GET /api/v1/audit` (last 200 events of the admin's organisation: logins, user creation, rate table changes, exports and downloads, project deletions; no prices or passwords). Failed logins are stored with no organisation, so this endpoint does not show them; read the `audit_events` table.

## Metrics

`GET /metrics` returns counters in the Prometheus text format: `archmind_http_requests_total` (by method, route template and status), `archmind_http_request_seconds` (histogram) and `archmind_jobs_total`. It answers 404 while `ARCHMIND_METRICS_TOKEN` is empty, 401 for a missing or wrong token, and 200 for `Authorization: Bearer <token>`. The numbers are held in memory per API process and reset on restart. The API runs one uvicorn process in Compose. `archmind_jobs_total` has no samples today, because no code reports jobs. There is no alerting and no tracing. Calls to `/metrics` itself are not counted.

## Create an admin

```sh
make admin ORG="My Org" EMAIL=owner@example.com NAME="Owner"
```

It runs `python -m archmind.cli create-admin` in the api container and prompts for a password of at least 12 characters (or reads `ARCHMIND_ADMIN_PASSWORD`). It creates the organisation, the user and an `admin` membership, and writes an audit event. It fails if the e-mail already exists. The e-mail must be an address the login form accepts: reserved domains such as `.local` are rejected, both here and at login, so use a real domain.

Further users: an admin calls `POST /api/v1/users` with e-mail, name, role and a temporary password of at least 12 characters. Roles: `admin`, `project_manager`, `reviewer`, `contributor`, `viewer`.

## Demo organisation

`make demo-seed` creates the sample organisation "ArchMind Demo (sample data)": five users (one per role), three sample projects, all sample data. Set `ARCHMIND_DEMO_PASSWORD` or note the generated passwords, which are printed once and stored nowhere else. It is safe to rerun. `make demo-reset` restores only that organisation to the seeded state. It refuses any organisation the seed did not create, and removes the demo organisation's own pilot feedback, usage events and idempotency keys. Do not seed it on a deployment that real customers use.

Locked out? Five failed logins for one account from one network, or twenty from all networks, lock the account for 15 minutes. It clears by itself.

## Idempotent writes

`POST /api/v1/projects` and `POST /api/v1/projects/{id}/briefs` accept an `Idempotency-Key` header (1 to 200 printable ASCII characters, no spaces). Without it they behave as before. With it, a retry of the same request from the same organisation returns the first response with the header `Idempotent-Replayed: true` and creates nothing new. The same key with a different request returns 422. A request that fails validation does not use up its key. Keys are stored in the `idempotency_keys` table, each with the id of its project.

A key lives 24 hours from creation (`KEY_LIFETIME` in `archmind/idempotency.py`). After that it is treated as never used: the request runs again, stores a fresh row, and the old response is not replayed, even with a different request body. Expired rows are deleted when a request of the same organisation carries an `Idempotency-Key` (that organisation's expired rows only). Nothing runs on a schedule, so an organisation that stops sending keys keeps its last expired rows until an operator purges them: `docker compose -f infra/docker-compose.yml exec api uv run --no-dev python -m archmind.cli purge-idempotency` deletes every organisation's expired rows and prints the count. Deleting a project (API or retention command) deletes its stored responses at once, whatever their age.

## Data lifecycle

Project export, archive, deletion and the retention command are described in [data-export.md](data-export.md). In short, for the operator:

- `GET /api/v1/projects/{id}/export.json` (any member), `GET /api/v1/projects/{id}/archive.zip` and `DELETE /api/v1/projects/{id}` (admin only).
- Retention: set `ARCHMIND_RETENTION_DAYS` above 0, then run `docker compose -f infra/docker-compose.yml exec api uv run --no-dev python -m archmind.cli retention`. It only lists the projects due (ids and counts, no names). Adding `--delete` removes them. Nothing runs it on a schedule. There is no `make` target for it.
- Backups keep deleted data until they age out; see [backup-restore.md](backup-restore.md).

## Pilot feedback

Any signed-in user can send feedback from the app. Admins open `/pilot` in the web app (the "Pilot feedback" link in the page header, shown to admins only) to read the organisation's feedback and usage counts and download both as CSV (`GET /api/v1/pilot/feedback.csv`, `GET /api/v1/pilot/event-counts.csv`). Other roles get 403. Only the caller's own organisation is shown. Usage events hold ids and a fixed event name only. Feedback comments are free text from users; treat them as personal data when you store or share the CSV.

## Supply chain

`make sbom`, `make audit` and `make licences` write SBOMs and check dependencies for known vulnerabilities and licences. See [supply-chain.md](supply-chain.md).

## Upgrade

1. Take a backup: `scripts/backup.sh /path/to/private/backups`.
2. Get the new code: `git pull`.
3. Rebuild and start: `make up`.
4. The api container runs `alembic upgrade head` before it serves, so migrations apply on start. Watch `docker compose -f infra/docker-compose.yml logs api` for migration errors; if one fails the api does not start.
5. Check `curl -i localhost:8000/api/v1/ready` returns 200 and `make smoke` passes. Do not trust the `make up` exit code on its own (see Start and stop).
6. Confirm the new code is running: the image must have been rebuilt. `docker compose -f infra/docker-compose.yml images api` shows its creation time. The `version` in the health response comes from `apps/api/archmind/__init__.py` and may not change between releases.

Rollback: restore the backup from step 1 with the old code (see [backup-restore.md](backup-restore.md)). Migrations have downgrade steps and CI tests them, but a data-changing downgrade can lose data, so a backup is the safe path.

## Common failures

| Symptom | Likely cause and fix |
|---|---|
| `make up` fails but containers are running | Slow API start. Check the health URL for HTTP 200. |
| Fix not visible after `make up` | Old image. Rebuild the service, then recreate it. |
| Login fails for a valid admin | E-mail on a `.local` or other reserved domain. Create the admin with a real domain. |
| API exits at start with a message about `ARCHMIND_PUBLIC_URL` | `ARCHMIND_ENV` is not `dev` and `ARCHMIND_PUBLIC_URL` is not an `https://` address. Serve the app over HTTPS and set the URL, or use `dev` for local HTTP. |
| Login succeeds, then every call says "not signed in" | The browser reaches the app over plain HTTP although `ARCHMIND_ENV` is not `dev`, for example through a proxy that does not use HTTPS: the Secure cookie is not sent back. Use HTTPS. |
| `/metrics` returns 404 | `ARCHMIND_METRICS_TOKEN` is not set. 401 means a wrong or missing bearer token. |
| `/api/v1/ready` returns 503 | The database is unreachable or slow (over 2 seconds). Check Postgres. |
| HTTP 429 on login | Lockout, 15 minutes. |
| API 500 errors on every data call | Postgres is down or the URL is wrong. `/api/v1/ready` shows 503. `pg_isready`, then `docker compose ... logs api`. |
| Web shows an API error after moving the API | `API_URL` is fixed at build time. Rebuild web. |
| API container restarts in a loop | Migration failed or database unreachable. Read `logs api`. |

## Known limits

No worker, queue, object store, tracing, alerting, TLS termination, automatic backups, scheduled retention, log shipping, high availability or hosted deployment exist in this repository. Metrics are in-process counters only. Expired idempotency keys are removed only when their organisation next sends a key or when an operator runs `purge-idempotency`; nothing schedules either, and copies already in backups stay until the backups age out. Rules and sample prices in the application are provisional and are not engineering advice.
