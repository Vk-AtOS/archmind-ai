# Architecture decision records

An ADR records one decision: what we chose, what else we looked at, and what follows from it.

The first 18 decisions (ADR-001 to ADR-018) live in Confluence, page "Autonomy Decision Log (ADR Defaults)" in space ARCHMIND. New ADRs are written here as `NNN-short-title.md`, copied from [`TEMPLATE.md`](TEMPLATE.md), and added to the table below. Take the next free number after the highest one in either place.

## How to add one

1. Copy `TEMPLATE.md` to `NNN-short-title.md`.
2. Fill every section. Keep it short. Name at least one alternative you rejected.
3. Add a row to the index.
4. Open a pull request. Status stays `Proposed` until the owner accepts it.
5. Never edit an accepted ADR to change its meaning. Write a new one and mark the old one `Superseded by ADR-NNN`.

## Index

Status is the status in Confluence. "In this repo" says whether the code matches the decision today.

| ADR | Title | Status | In this repo |
|---|---|---|---|
| 001 | Demo adaptation operation | Accepted (Confluence) | Not built. No IFC adaptation code exists. |
| 002 | Authentication | Accepted (Confluence) | Built: argon2, server-side sessions, lockout, 5 roles. CSRF is handled by SameSite=Lax plus JSON-only routes, not a CSRF token. |
| 003 | Workflow engine boundary | Accepted (Confluence) | Not built. There is no job table and no Celery worker. |
| 004 / 004a | 3D viewer | Accepted (Confluence) | Built as 004a: Three.js, display only. |
| 005 | UI and wireframes | Accepted (Confluence) | Light theme only. |
| 006 | LLM provider | Accepted (Confluence), mirrored: [006](006-llm-provider.md) | Only a reserved setting exists (`ARCHMIND_LLM_PROVIDER`, default `mock`); nothing reads it. No model is called. |
| 007 | Hosting | Accepted (Confluence) | Compose has web, api and postgres only. No redis, no worker, no MinIO. There is no hosted deployment. `make demo-seed` and `make demo-reset` create and restore a sample organisation. |
| 008 to 014 | Numbers, hardware, licences, toolchain, visibility, fixtures, detail library | Accepted (Confluence) | See the Confluence page. ADR-012 says the repo is private; it is public now. |
| 015 | Revit connector | Accepted (Confluence), mirrored: [015](015-revit-connector-gated.md) | Not built. |
| 016 to 018 | Detail representation, PDF-only projects, PDF extraction scope | Accepted (Confluence) | Not built. ADR-017 mirrored: [017](017-pdf-only-projects.md). |
| 019 | First customer workflow (ARCH-13): [019](019-first-customer-workflow.md) | Accepted | Built: plot and brief in; layout options, rule checks and an indicative estimate out. |
| 020 | First asset archetype (ARCH-16): [020](020-first-asset-archetype.md) | Accepted; Bengaluru is a provisional default | Built: small independent house, ground or ground plus one, 1 to 3 bedrooms. |
| 021 | First input format (ARCH-17): [021](021-first-input-format.md) | Accepted | Built: typed brief from a form; ArchMind generates its own IFC. Imports are not built. |

## Topics with no ADR yet

These were asked for in ARCH-25 and have no written decision in Confluence or here. They need the owner to decide, so no text is invented for them:

- Why a modular monolith (one FastAPI app, one database) and not services. The code is a single app today.
- Which authority's rules are the source for compliance checks. Rules in the code are provisional until an architect checks them.
- Where deterministic code ends and a language model may suggest. ADR-006 covers the provider only.
- Demo boundaries: what is fixture-backed or sample data. Sample rates in the code are placeholders.

Related: [limitations](../limitations.md), [release checklist](../release-checklist.md).
