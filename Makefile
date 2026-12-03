COMPOSE = docker compose -f infra/docker-compose.yml

.PHONY: setup up down logs test lint smoke admin demo-seed demo-reset e2e sbom audit licences supply-chain-test knowledge-ingest knowledge-validate

setup:
	cd apps/api && uv sync
	cd apps/web && npm ci --no-audit --no-fund

up:
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

lint:
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy
	cd apps/web && npm run lint && npm run typecheck

test:
	cd apps/api && uv run pytest -q

smoke:
	curl -fsS --retry 5 --retry-all-errors --retry-delay 1 localhost:8000/api/v1/health
	curl -fsS --retry 5 --retry-all-errors --retry-delay 1 localhost:3000 | grep -q 'API ok'

admin:
	$(COMPOSE) exec api uv run --no-dev python -m archmind.cli create-admin "$(ORG)" "$(EMAIL)" "$(NAME)"

# Pilot demo organisation (sample data). Set ARCHMIND_DEMO_PASSWORD (12+ chars) or let it generate and print passwords once.
demo-seed:
	$(COMPOSE) exec -e ARCHMIND_DEMO_PASSWORD api uv run --no-dev python -m archmind.cli demo-seed

demo-reset:
	$(COMPOSE) exec -e ARCHMIND_DEMO_PASSWORD api uv run --no-dev python -m archmind.cli demo-reset

# Knowledge library (ARCH-197). Compose mounts ./knowledge read-only at /knowledge in the api container.
# After pulling this change run `make up` once so the container is recreated with the mount.
knowledge-ingest:
	$(COMPOSE) exec api uv run --no-dev python -m archmind.cli knowledge-ingest /knowledge

knowledge-validate:
	cd apps/api && uv run python -m archmind.cli knowledge-validate ../../knowledge

e2e:
	./scripts/e2e.sh

# Supply chain (ARCH-97, ARCH-120). Tool versions are pinned here; see docs/supply-chain.md.
CYCLONEDX_PY = uvx --from cyclonedx-bom==7.2.1 cyclonedx-py
CYCLONEDX_NPM = npx --yes @cyclonedx/cyclonedx-npm@4.2.1
PIP_AUDIT = uvx pip-audit@2.9.0
AUDIT_CI = npx --yes audit-ci@7.1.0

# CycloneDX 1.6 JSON for runtime dependencies only, written to sbom/ (git-ignored). Needs `make setup` first.
sbom:
	mkdir -p sbom
	cd apps/api && UV_PROJECT_ENVIRONMENT=.venv-sbom uv sync --frozen --no-dev --no-install-project
	cd apps/api && $(CYCLONEDX_PY) environment .venv-sbom/bin/python --pyproject pyproject.toml \
		--sv 1.6 --of JSON --output-reproducible -o ../../sbom/api.cdx.json
	cd apps/web && $(CYCLONEDX_NPM) --omit dev --ignore-npm-errors --spec-version 1.6 --output-format JSON \
		--output-reproducible --output-file ../../sbom/web.cdx.json

# Known vulnerabilities. Fails on any API advisory and on high/critical web advisories not in
# apps/web/audit-ci.jsonc (each entry there carries a note and an expiry).
audit:
	cd apps/api && uv export --frozen --no-dev --no-emit-project --format requirements.txt -o ../../sbom/api-requirements.txt
	$(PIP_AUDIT) -r sbom/api-requirements.txt --no-deps --disable-pip --strict
	cd apps/web && $(AUDIT_CI) --config audit-ci.jsonc

# Licence allow-list over both SBOMs; fails on a disallowed or unknown licence or an expired exception.
licences: sbom
	python3 scripts/licence_check.py --policy docs/supply-chain/licence-policy.json sbom/api.cdx.json sbom/web.cdx.json

supply-chain-test:
	cd scripts && python3 -m unittest discover -s . -p 'test_*.py'
