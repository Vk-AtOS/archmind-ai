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
make up             # builds and starts postgres, api, web
make smoke          # checks the API liveness URL and that the web page reaches the API
```

Web: http://localhost:3000. API liveness: http://localhost:8000/api/v1/health (the process answers). API readiness: http://localhost:8000/api/v1/ready (runs a database query; HTTP 503 if it fails). The Compose health check for the api uses `/ready`.

Create the first organisation and admin. The password is prompted and needs at least 12 characters:

```sh
make admin ORG="My Org" EMAIL=owner@example.com NAME="Owner"
```

The e-mail must use a real domain. Login rejects reserved domains such as `.local` (see Common failures). That gives an empty database plus one admin. For sample data use the demo organisation (next section). Cost rates in the code are sample placeholders, not real prices.

## Configuration

Compose reads an optional root `.env` for the api container. To use one, copy `.env.example` to `.env` (git-ignored) and edit it. Without a `.env` the defaults in `apps/api/archmind/config.py` apply. When you run the API on the host (see below), it reads `.env` from `apps/api`, its working directory. The full list of settings, and what they do, is in [operations.md](operations.md#configuration). Two matter for developers:

- `ARCHMIND_ENV` stays `dev` locally. Any other value makes the session cookie Secure, and then `ARCHMIND_PUBLIC_URL` must start with `https://` or the API refuses to start.
- `ARCHMIND_LOG_LEVEL` (default `INFO`) sets how much the API logs. Logs are JSON, one object per line.

## Demo organisation

`make demo-seed` creates the sample organisation "ArchMind Demo (sample data)" with one user per role (admin, project_manager, reviewer, contributor, viewer; e-mails such as `demo-admin@example.com`, listed in `apps/api/archmind/demo.py`) and three sample projects. Set `ARCHMIND_DEMO_PASSWORD` (at least 12 characters) to choose the password; otherwise one is generated per user and printed once. Rerunning it changes nothing if the organisation exists. `make demo-reset` restores that organisation to the seeded state, and refuses any organisation the seed did not create. Both run inside the api container (`make up` first). All data in it is sample data.

## Make targets

| Target | What it does |
|---|---|
| `make setup` | `uv sync` in `apps/api`, `npm ci` in `apps/web` |
| `make up` | `docker compose -f infra/docker-compose.yml up -d --build --wait` |
| `make down` | stop the stack (volumes stay) |
| `make logs` | follow logs of all services |
| `make lint` | ruff check, ruff format check, mypy; then eslint and `tsc --noEmit` |
| `make test` | API tests with pytest |
| `make smoke` | curl the API liveness URL (`/api/v1/health`) and the web page (needs `make up`) |
| `make admin ORG= EMAIL= NAME=` | create an organisation and its first admin inside the api container |
| `make demo-seed` / `make demo-reset` | create / restore the sample demo organisation inside the api container (see Demo organisation) |
| `make sbom` / `make audit` / `make licences` | SBOMs, vulnerability scan, licence check. See [supply-chain.md](supply-chain.md) |
| `make supply-chain-test` | unit tests of the licence checker |
| `make e2e` | `scripts/e2e.sh`: creates a throwaway admin, installs Chromium, runs Playwright (needs `make up`) |

There is no `make build` or `make reset`. To build the web app alone: `cd apps/web && npm run build`.

## Tests

API tests need a real Postgres. Start only Postgres, then run the suite:

```sh
docker compose -f infra/docker-compose.yml up -d --wait postgres
make test
```

The tests connect to `localhost:55432` (the compose port) and drop and recreate a separate database `archmind_test` once per run, building it from the Alembic migrations. Your dev database is not touched. Override the address with `ARCHMIND_TEST_DATABASE_URL`.

Run one file or test: `cd apps/api && uv run pytest -q tests/test_rates.py -k name`.

The web app has no unit tests. Its browser tests are in `apps/web/e2e` and run through `make e2e`.

CI (`.github/workflows/ci.yml`) has six jobs. `api`: ruff, mypy, a migration upgrade, downgrade, upgrade cycle, pytest. `web`: lint, typecheck, build. `e2e` (after `api` and `web`): the stack, `make smoke` and Playwright. `supply-chain`: lockfile check, SBOM, vulnerability scan, licence check. `images`: builds both images, writes image SBOMs, scans them. `secrets`: secret scan.

## Working on the API without Docker for the app

Keep Postgres in Docker and run the API on your host:

```sh
docker compose -f infra/docker-compose.yml up -d --wait postgres
cd apps/api
uv run alembic upgrade head
uv run uvicorn archmind.main:app --reload
```

The defaults in `apps/api/archmind/config.py` point at `localhost:55432`. For web development, run `cd apps/web && npm run dev`. The web app proxies `/api/*` to `API_URL` (default `http://localhost:8000`).

When running on the host, `ARCHMIND_ENV` defaults to `dev`, so the session cookie is not marked Secure. With any other value the cookie is Secure and `ARCHMIND_PUBLIC_URL` must be an `https://` address, or the API refuses to start with an error that says so.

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

- **`make up` fails with a "not healthy" or timeout error, but the stack comes up later.** A slow first build or a slow API start makes `up --wait` give up. Do not trust the exit code alone. Check `curl -i localhost:8000/api/v1/ready` returns HTTP 200 (a 503 means the database is not reachable), then check the running image has your code: rebuild with `docker compose -f infra/docker-compose.yml build api` and `up -d`, or compare behaviour with what you changed. A stale image is the usual reason a fix "does not work".
- **Login says "wrong email or password" for an admin that was created.** Login validates the e-mail with the same rule as `create-admin`, and rejects reserved domains such as `.local`. `create-admin` also refuses them now. Use a real domain, for example `owner@example.com`.
- **429 "too many failed attempts".** Five failures from one network for one account, or 20 from all networks, lock that account for 15 minutes. Wait, or clear the `login_attempts` table in a dev database.
- **Tests fail to connect to Postgres.** Postgres is not running. Start it as shown under Tests. Port 55432 on the host is used on purpose so it does not clash with a local Postgres on 5432.
- **`make smoke` fails on the web check.** It looks for the text `API ok` on the home page. The web container must be up and must have been built with the right `API_URL` (build argument, read at build time).
- **Web cannot reach the API after changing `API_URL`.** It is baked into the build (`apps/web/next.config.ts`). Rebuild the web image.
- **`make admin` says the user exists.** E-mails are unique. Pick another or add the user as an admin through `POST /api/v1/users`.
- **Two Alembic heads.** See Add a migration.
- **Playwright cannot download Chromium.** `make e2e` runs `npx playwright install chromium`; it needs network access.

## Not in this repo (do not look for it)

No Celery worker, no job table, no Redis, no MinIO or other object store. Compose runs postgres, api and web only. The Redis and S3 settings were removed from `config.py`. `ARCHMIND_LLM_PROVIDER` is still defined but reserved: no code reads it, and no model is called.
