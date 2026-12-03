# Supply chain: SBOM, vulnerabilities, licences

Tickets: ARCH-97, ARCH-120. Everything here runs in CI (job `supply-chain` and job `images`) and locally with `make`.

## Commands

| Command | What it does | Fails when |
|---|---|---|
| `make sbom` | Writes `sbom/api.cdx.json` and `sbom/web.cdx.json` (CycloneDX 1.6, runtime dependencies only, byte-identical on re-run). Run `make setup` first. | a tool fails |
| `make audit` | `pip-audit` on the exported API lock (with hashes), `audit-ci` on the web lock | any API advisory, or a high/critical web advisory not allow-listed |
| `make licences` | Builds the SBOMs, then checks every component's licence against `docs/supply-chain/licence-policy.json` | a licence is not allowed, is unknown, or its exception has expired |
| `make supply-chain-test` | Unit tests of the licence checker | a test fails |

CI also builds the API and web images, writes a CycloneDX SBOM for each with Trivy and fails on fixable HIGH/CRITICAL image vulnerabilities. CI uploads all SBOMs as build artifacts (`sbom`, `image-sbom-api`, `image-sbom-web`).

Tool versions are pinned in the `Makefile` and `ci.yml`. SBOM scope is production dependencies; dev tools (ruff, pytest, eslint, Playwright) are not shipped. The web SBOM lists optional platform packages for the machine that built it, so the CI (Linux) file is the reference.

## Refreshing pinned base images

Digests do not move on their own. To refresh: look up the current digest of the tag (for example `docker buildx imagetools inspect python:3.12-slim`), replace the `@sha256:` value everywhere that image appears (Dockerfiles, `infra/docker-compose.yml`, `ci.yml`), and let CI scan it. Dependabot proposes the same change weekly. A pinned digest can lag OS security fixes between refreshes, so the API Dockerfile runs `apt-get upgrade` and the web runtime stage runs `apk upgrade` at build time and removes npm and corepack (not needed to run `node server.js`, and their bundled packages are a recurring source of advisories). The postcss that Next bundles is overridden to a patched version in `apps/web/package.json` (`overrides`); remove the override when Next itself ships a patched postcss. Fixes still land only after the image scan passes; a fix that is neither in the base nor in the package repository is a finding to record, not to ignore.

## Reading the results

- Severity and disposition of a finding: `pip-audit` and `audit-ci` print the advisory id, package and severity. A finding is either fixed (bump the dependency) or given a disposition in `apps/web/audit-ci.jsonc`: `notes` (why it is acceptable) and `expiry`. When the expiry passes, the build fails again and someone must re-decide. There is no allow-list for the API: fix it or add an explicit mechanism in a reviewed change.
- Licence lines: `FAIL` blocks the build. `WARN ... awaits a human decision` means an exception is recorded but nobody has approved it yet. `NOTE unused exception` means the exception can be deleted.

## Updating

- Dependencies are exact in `apps/api/pyproject.toml` and `apps/web/package.json` (`.npmrc` has `save-exact`); lockfiles pin transitive ones with hashes/integrity. Change a version, then `uv lock` (API) or `npm install --package-lock-only` (web) and commit both files. CI runs `uv lock --check` and `npm ci`, so a manifest and lock that disagree fail.
- Base images are pinned by digest in the Dockerfiles, `infra/docker-compose.yml` and the CI Postgres service. GitHub Actions are pinned by commit SHA. Dependabot (`.github/dependabot.yml`) opens one weekly PR per ecosystem; that is the update cadence.
- Only SPDX ids (`license.id`) and SPDX expressions are evaluated as SPDX; a malformed expression, or an unlisted `WITH` exception (`allowed_exceptions`), is rejected. Free-text licence names are rejected unless listed in `allowed_names`.
- To allow a new licence, add its SPDX id to `allowed` in `docs/supply-chain/licence-policy.json` in a reviewed PR. For a one-off, add an entry to `exceptions` (component glob, exact licence string, `reason`, `expires`). Do not set `status` to anything but `needs-human-decision` unless a person has recorded the decision here.

## Licences that need a human decision

These pass today only through a time-limited exception (expires 2027-03-31) and warn on every run.

| Component | Licence | Why it needs a decision |
|---|---|---|
| ifcopenshell (API) | LGPL-3.0-or-later | Weak copyleft; confirm obligations for a hosted service and any shipped binary |
| psycopg, psycopg-binary (API) | LGPL-3.0-only | Same; the binary wheel bundles compiled libraries |
| isodate (API) | classifier "BSD License" only | No SPDX id; text reads as BSD-3-Clause, confirm |
| sharp-libvips-*, sharp-wasm32 (web, optional) | LGPL-3.0-or-later | libvips in the Next.js image optimiser; confirm for the web image |
| caniuse-lite (web) | CC-BY-4.0 | Data set needing attribution in a release NOTICE |

## Open vulnerability dispositions (web)

| Advisory | Where | Disposition |
|---|---|---|
| GHSA-7mvr-c777-76hp | playwright (test tool) | Not shipped. Upgrade is blocked by the Chromium pin in `ci.yml`. Allow-listed to 2027-03-31. |

## Not covered yet (ARCH-120 scope not delivered)

- Component register with repository, commit SHA, obligations, modifications and NOTICE text, and the release bundle (SBOM + notices + licence report + exception register). The SBOMs and policy file are its inputs; assembling the bundle needs the legal decisions above.
- Separate tracking of model weights, datasets, fonts, icons, sample drawings and generated fixtures. No such assets are scanned; the SBOMs list packages only.
- Workers and connectors: none exist in the repo yet, so there is nothing to scan.
- Reviewing mixed-licence subdirectories inside dependencies, and pinning any GitHub-reference dependencies (there are none today).
- Linking SBOMs to immutable accepted model revisions (ARCH-97 dependency note): no model-revision concept exists in the build pipeline yet.
- Image scans cover only fixable HIGH/CRITICAL findings and have no exception file; add a `.trivyignore.yaml` with expiry if one is needed.
