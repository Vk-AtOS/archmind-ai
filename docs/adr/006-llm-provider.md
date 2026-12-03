# ADR 006: LLM provider

Mirrored from Confluence "Autonomy Decision Log (ADR Defaults)". Confluence is canonical.

- Status: Accepted
- Owner: project owner

## Context

Model calls cost money, vary between runs, and customer documents must not leave the system by default.

## Decision

A `ModelProvider` interface with a deterministic mock provider that returns fixed typed proposals keyed by prompt hash. The mock is the default in dev, CI and demo. Real adapters are opt-in through `ARCHMIND_LLM_PROVIDER` and their own key variable. Results produced with the mock are labelled "harness verified, model results unverified".

## Alternatives considered

- Call a hosted model by default: rejected, because tests would not repeat and documents could leave the system.

## Consequences

- Good: tests and demos repeat exactly.
- Bad: model quality is not measured until a real adapter is configured.
- State today: the setting exists in `apps/api/archmind/config.py`. No code reads it yet, so no model is called.

## Reopen if

A customer needs a specific hosted model.
