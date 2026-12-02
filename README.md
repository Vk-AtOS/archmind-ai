# ArchMind AI
Turns a plot and a list of rooms into first-draft house layouts, with basic rule checks and an indicative partial estimate. Concept only, not for construction: rules are provisional and sample prices are placeholders. Source is visible; all rights reserved (see LICENSE).

Specs and decisions: Confluence space ARCHMIND (start with "Strategy v2: Analyze, Suggest, Build (ADOPTED)" and "Execution Roadmap (v0)"). Work: Jira project ARCH, `labels = v0`.

## Layout
- `apps/api` FastAPI (Python 3.12, uv)
- `apps/web` Next.js (Node 20)
- `infra/docker-compose.yml` local stack: postgres, api, web
- `docs/adr` decision records (canonical copy in Confluence)

## Configuration
Copy `.env.example` to `.env` (git-ignored). Docker Compose and the API read `.env`; `.env.example` is only the template, and with no `.env` the dev defaults apply.
- `ARCHMIND_ENV`: anything other than `dev` marks the session cookie Secure, which browsers only keep over HTTPS. In that case `ARCHMIND_PUBLIC_URL` must be an `https://` address or the API refuses to start (otherwise login would silently do nothing).
- `ARCHMIND_LLM_PROVIDER`: reserved, nothing reads it yet (ADR-006). Redis and S3 settings were removed until code needs them.

## Commands
| Command | What it does |
|---|---|
| `make setup` | install API and web dependencies |
| `make up` / `make down` | start / stop the local stack (Docker Desktop must be running) |
| `make smoke` | check API health and that the web page reaches the API |
| `make lint` | ruff, mypy, eslint, tsc |
| `make sbom` / `make audit` / `make licences` | CycloneDX SBOMs, vulnerability scan, licence allow-list check (see `docs/supply-chain.md`) |
| `make test` | API tests (needs `make up` for Postgres) |
| `make admin ORG=... EMAIL=... NAME=...` | create the first organisation and admin (prompts for the password) |
| `make demo-seed` | create the sample demo organisation (5 roles, 3 sample projects); passwords from `ARCHMIND_DEMO_PASSWORD` or generated and printed once. Safe to rerun |
| `make demo-reset` | restore only that organisation to the seeded state; refuses any organisation the seed did not create |

Web: http://localhost:3000 · API liveness: http://localhost:8000/api/v1/health (process is up) · readiness: http://localhost:8000/api/v1/ready (runs a database query, 503 if it fails; Compose uses this one)

## Docs
- [Developer setup](docs/development.md) · [Operations](docs/operations.md) · [Backup and restore](docs/backup-restore.md) · [Decision records](docs/adr/README.md)
