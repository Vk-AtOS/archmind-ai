# ADR 015: Revit connector is gated

Mirrored from Confluence "Autonomy Decision Log (ADR Defaults)". Confluence is canonical.

- Status: Accepted
- Owner: project owner

## Context

A Revit add-in needs Revit and its licence to run end to end. Neither is available in CI or on the dev machines.

## Decision

Build the add-in only as far as it can be checked without Revit: protocol contract, data types, JSON schema, message validation, a mock host and tests. Mark it Gated. All end-to-end demos use the IFC connector.

## Alternatives considered

- Skip Revit entirely: rejected, the contract still needs to be fixed early.
- Claim Revit support from the mock: rejected, it would mislead.

## Consequences

- Good: no blocked work.
- Bad: live Revit behaviour stays unverified.
- State today: nothing for Revit exists in this repo.

## Reopen if

A Revit licence and a pilot customer are available.
