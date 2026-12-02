# Developer setup

This guide takes you from a clean clone to a running stack and passing checks. Every command was read from the repo (`Makefile`, `infra/docker-compose.yml`, CI). It was not run end to end on a clean machine for this document. Anything marked "not verified" below was only checked by reading code.

## Prerequisites

- Git
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 from `apps/api/.python-version`)
- Node 20 and npm
- Docker Desktop, running (for Postgres, and for `make up`)
- `curl`, `openssl` (used by `make smoke` and `make e2e`)

## First run

```sh
git clone https://github.com/Vk-AtOS/archmind-ai.git
cd archmind-ai
make setup          # uv sync in apps/api, npm ci in apps/web
make up             # builds and starts postgres, redis, api, web
make smoke          # checks the API health URL and that the web page reaches the API
```

Web: http://localhost:3000. API health: http://localhost:8000/api/v1/health.

Create the first organisation and admin. The password is prompted and needs at least 12 characters:

```sh
make admin ORG="My Org" EMAIL=owner@example.com NAME="Owner"
```

The e-mail must use a real domain. Login rejects reserved domains such as `.local` (see Common failures). There is no demo data loader and no seed script: you get an empty database plus one admin. A sample rate table is added by a migration (`b1d7a4c09e35`); sample prices are placeholders.

## Make targets

| Target | What it does |
|---|---|
| `make setup` | `uv sync` in `apps/api`, `npm ci` in `apps/web` |
| `make up` | `docker compose -f infra/docker-compose.yml up -d --build --wait` |
| `make down` | stop the stack (volumes stay) |
| `make logs` | follow logs of all services |
| `make lint` | ruff check, ruff format check, mypy; then eslint and `tsc --noEmit` |
| `make test` | API tests with pytest |
| `make smoke` | curl the API health URL and the web page (needs `make up`) |
| `make admin ORG= EMAIL= NAME=` | create an organisation and its first admin inside the api container |
| `make e2e` | `scripts/e2e.sh`: creates a throwaway admin, installs Chromium, runs Playwright (needs `make up`) |

There is no `make build`, `make demo` or `make reset`. To build the web app alone: `cd apps/web && npm run build`.

## Tests

API tests need a real Postgres. Start only Postgres, then run the suite:

```sh
docker compose -f infra/docker-compose.yml up -d --wait postgres
make test
```

The tests connect to `localhost:55432` (the compose port) and drop and recreate a separate database `archmind_test` once per run, building it from the Alembic migrations. Your dev database is not touched. Override the address with `ARCHMIND_TEST_DATABASE_URL`.

Run one file or test: `cd apps/api && uv run pytest -q tests/test_rates.py -k name`.

The web app has no unit tests. Its browser tests are in `apps/web/e2e` and run through `make e2e`.

CI (`.github/workflows/ci.yml`) runs: ruff, mypy, a migration upgrade, downgrade, upgrade cycle, pytest; web lint, typecheck and build; then the stack and Playwright; plus a secret scan.

## Working on the API without Docker for the app

Keep Postgres in Docker and run the API on your host:

```sh
docker compose -f infra/docker-compose.yml up -d --wait postgres
cd apps/api
uv run alembic upgrade head
uv run uvicorn archmind.main:app --reload
```

The defaults in `apps/api/archmind/config.py` point at `localhost:55432`. For web development, run `cd apps/web && npm run dev`. The web app proxies `/api/*` to `API_URL` (default `http://localhost:8000`).

When running on the host, `ARCHMIND_ENV` defaults to `dev`, so the session cookie is not marked Secure. With any other value the cookie is Secure, and login over plain HTTP will appear to work but the browser will not send the cookie back.

## Add a migration

1. Change the SQLAlchemy models in `apps/api/archmind/models.py`.
2. Make sure Postgres is up and at the current head: `cd apps/api && uv run alembic upgrade head`.
3. Generate: `uv run alembic revision --autogenerate -m "short reason"`.
4. Open the new file in `apps/api/migrations/versions/` and read it. Autogenerate misses some changes (renames look like drop plus add; data changes are never generated). Fix the file by hand.
5. Check the full cycle, which is what CI does: `uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head`.
6. Run `make test`.

Migrations are excluded from ruff. The API container applies `alembic upgrade head` on every start (see `apps/api/Dockerfile`), so a merged migration runs on the next deploy. Keep one head: if `uv run alembic heads` lists two, rebase your migration onto the other.

## Reset

Stop the stack and delete the database volume. This destroys all local data:

```sh
docker compose -f infra/docker-compose.yml down -v
```

## Common failures

- **`make up` fails with a "not healthy" or timeout error, but the stack comes up later.** A slow first build or a slow API start makes `up --wait` give up. Do not trust the exit code alone. Check `curl -i localhost:8000/api/v1/health` returns HTTP 200, then check the running image has your code: rebuild with `docker compose -f infra/docker-compose.yml build api` and `up -d`, or compare behaviour with what you changed. A stale image is the usual reason a fix "does not work".
- **Login says "wrong email or password" for an admin that was created.** Login validates the e-mail with the same rule as `create-admin`, and rejects reserved domains such as `.local`. `create-admin` also refuses them now. Use a real domain, for example `owner@example.com`.
- **429 "too many failed attempts".** Five failures from one network for one account, or 20 from all networks, lock that account for 15 minutes. Wait, or clear the `login_attempts` table in a dev database.
- **Tests fail to connect to Postgres.** Postgres is not running. Start it as shown under Tests. Port 55432 on the host is used on purpose so it does not clash with a local Postgres on 5432.
- **`make smoke` fails on the web check.** It looks for the text `API ok` on the home page. The web container must be up and must have been built with the right `API_URL` (build argument, read at build time).
- **Web cannot reach the API after changing `API_URL`.** It is baked into the build (`apps/web/next.config.ts`). Rebuild the web image.
- **`make admin` says the user exists.** E-mails are unique. Pick another or use the app's user management (admin role).
- **Two Alembic heads.** See Add a migration.
- **Playwright cannot download Chromium.** `make e2e` runs `npx playwright install chromium`; it needs network access.

## Not in this repo (do not look for it)

No Celery worker, no job table, no MinIO or other object store, no fixture loader, no `make demo`. `ARCHMIND_REDIS_URL`, `ARCHMIND_S3_ENDPOINT`, `ARCHMIND_S3_BUCKET` and `ARCHMIND_LLM_PROVIDER` are defined in `config.py`, but no code reads them yet. Redis runs in compose but nothing connects to it.
