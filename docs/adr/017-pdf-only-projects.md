# ADR 017: PDF-only projects

Mirrored from Confluence "Autonomy Decision Log (ADR Defaults)". Confluence is canonical.

- Status: Accepted
- Owner: project owner

## Context

A project may have a PDF and no IFC model. Rebuilding 3D from a PDF is out of scope for the MVP.

## Decision

A PDF-only project gets 2D viewing, extracted data, review and reports. The 3D viewer and prompt edits are disabled with a clear message that an IFC model is required.

## Alternatives considered

- Reconstruct 3D from the PDF: rejected, out of MVP scope.
- Silent fallback to an empty 3D view: rejected, it would mislead.

## Consequences

- Good: no false promise.
- Bad: PDF-only users see less.
- State today: PDF input is not built in this repo.

## Reopen if

PDF to 3D reconstruction enters scope.
