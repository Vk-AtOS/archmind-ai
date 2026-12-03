# Public release checklist and demo evidence

For any public demo, post or release of this repository. The repo is public, so assume everything in it is read by buyers and competitors. Limits are in [limitations.md](limitations.md).

## 1. Demo evidence (reproducible from the repo)

Each item can be run by anyone with a clean clone. Results must be re-run and recorded at release time. This file does not record results.

| What it shows | How to reproduce |
|---|---|
| Ten synthetic briefs each give at least three options with no failed rule | `cd apps/api && uv run pytest tests/test_design.py -q` (`test_every_brief_yields_three_valid_options`) |
| Common Bengaluru plots (about 30x40 and 40x60 ft) give options with no failed or unknown checks | `uv run pytest tests/test_bengaluru.py -q` |
| A missing rule shows unknown, never pass | `test_unknown_rule_is_unknown_not_pass` in `tests/test_design.py` |
| Generation gives the same result for the same seed | `test_generation_is_deterministic` |
| The IFC model reads back and matches the layout | `test_ifc_reads_back_matching_the_layout` in `tests/test_outputs.py` |
| Quantities match a hand calculation; the estimate is quantity times rate and is labelled sample | `test_quantities_match_hand_calculation`, `test_estimate_is_quantity_times_rate_and_labelled_sample` |
| Plan drawings label every room | `test_plan_svg_is_valid_and_labels_every_room` |
| One organisation cannot see another's projects | `test_other_tenant_cannot_see_projects_or_options` in `tests/test_api.py` |
| Brief to checked design, estimate and IFC in a real browser | `make up`, then `make e2e` (`apps/web/e2e/golden-path.spec.ts`) |
| Every pull request runs lint, types, migrations, API tests, web build, browser test, supply-chain checks, image scans and a secret scan | CI jobs `api`, `web`, `e2e`, `supply-chain`, `images`, `secrets` in `.github/workflows/ci.yml` |
| Whole local stack comes up and answers | `make up && make smoke` (liveness and the web page); `curl -i localhost:8000/api/v1/ready` also checks the database |
| The sample demo organisation has three options per sample and no failed check, and reset only touches that organisation | `uv run pytest tests/test_demo.py -q` |
| Project export, archive, deletion and retention behave as described in [data-export.md](data-export.md) | `uv run pytest tests/test_export.py tests/test_export_audit.py tests/test_project_data.py tests/test_project_pilot_data.py -q` |
| Retried writes with an `Idempotency-Key` do not duplicate | `uv run pytest tests/test_idempotency.py -q` |
| Logs carry request ids and hide secrets; `/metrics` is off without a token; readiness fails when the database does | `uv run pytest tests/test_observability.py tests/test_ops.py -q` |
| Pilot feedback and usage counts are admin-only and limited to the organisation | `uv run pytest tests/test_pilot.py -q` |
| Dependencies: SBOMs, known vulnerabilities, licences | `make sbom`, `make audit`, `make licences` (see [supply-chain.md](supply-chain.md)) |

Commands in full: `make setup`, `make lint`, `make test` (needs `make up` for Postgres), `make e2e`, `make sbom`, `make audit`, `make licences`.

Do not claim: time saved, accuracy of cost or quantities, layout quality, rule coverage, or any result for a real customer. None of these is measured in this repo.

## 2. Wording

- [ ] No page, README, post or slide calls a design compliant or approved. Check: `git grep -niE "compl(i)ant|appro(v)ed" -- . ':!docs/release-checklist.md' ':!docs/supply-chain.md' ':!docs/supply-chain/' ':!scripts/test_licence_check.py'` returns nothing. The excluded paths use "approved" only for licence names and licence decisions, not for designs.
- [ ] Every cost shown says indicative and not a quote, and says the rates are sample.
- [ ] Every rule result shown says the rules are provisional.
- [ ] Nothing says the system reads PDF, DWG or customer IFC. It does not (ADR-021).
- [ ] Bengaluru is described as a working default, not a confirmed market (ADR-020).
- [ ] No claim of structural safety, services design or construction readiness.
- [ ] Sample designs are labelled illustrative and made from synthetic briefs.
- [ ] Every number in the post or deck traces to a command in section 1 or a line in limitations.md.

## 3. Content that must not be public

- [ ] No cost rates beyond the sample placeholder files already in `apps/api/archmind/design/rates/`. No partner-supplied or real rates.
- [ ] No names of customers, partners, builders or architects, in code, docs, test data, screenshots or recordings.
- [ ] No private pilot material: drawings, feedback, ratings, pricing talks, meeting notes. This includes the CSV downloads from the `/pilot` page and any database backup.
- [ ] `fixtures/real/` is empty in git (it is in `.gitignore`). Check: `git ls-files fixtures`.
- [ ] No third-party drawings or text without a licence. Rule sources are cited by name only.
- [ ] No real email addresses, hostnames, tokens or passwords in docs, screenshots or recordings. Demo accounts use throwaway data (`make demo-seed` makes `example.com` users; its passwords are printed once, so keep them off screen).
- [ ] No `ARCHMIND_METRICS_TOKEN`, admin or demo password in a `.env` that is committed or shown.

## 4. Repository checks

- [ ] CI is green on the commit to be released (all six jobs: `api`, `web`, `e2e`, `supply-chain`, `images`, `secrets`). Check: `gh pr checks` or the Actions tab.
- [ ] The secret scan job passed. Also run it on full history before the first public announcement.
- [ ] `git log` and PR text contain no private names or links.
- [ ] README opening line still says: concept only, rules provisional, sample prices are placeholders.
- [ ] Licence line is what the owner intends. At present: source visible, all rights reserved (`LICENSE`).
- [ ] Dependency licence and vulnerability scan is run: `make licences` and `make audit` pass (they run in the `supply-chain` CI job). Licences that still need a human decision, and the NOTICE and release bundle that ARCH-120 left undone, are listed in [supply-chain.md](supply-chain.md). Resolve or state them before release.
- [ ] Release notes list what changed and link to limitations.md.

## 5. Recording a demo

- [ ] Use a fresh local stack and a throwaway organisation, or the demo organisation from `make demo-seed`. Do not show the admin password prompt or the passwords the seed prints.
- [ ] Use a synthetic brief. Show the "unknown" and "provisional" labels on screen; do not crop them out.
- [ ] Show the indicative estimate label and the sample-rate warning.
- [ ] Hide browser bookmarks, other tabs, host names and the terminal prompt path.
- [ ] Do not narrate time saved, savings, or approval by any authority.

## 6. Owner decisions that block a public claim

- A confirmed first market and local architect review of the rule pack (ARCH-140).
- Real rates for any cost claim beyond "sample" (ARCH-153).
- Independent layout ratings for any quality claim (ARCH-155).
