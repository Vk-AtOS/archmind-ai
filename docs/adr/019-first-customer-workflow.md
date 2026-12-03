# ADR-019: First residential customer workflow is Build + Check + Estimate

- Ticket: ARCH-13
- Status: accepted
- Decided: 23 Nov 2026 (Strategy v2, adopted that day). Recorded: 2 Dec 2026.
- Source: Confluence "Strategy v2: Analyze, Suggest, Build (ADOPTED)" and "Execution Roadmap (v0)".

## Context
ARCH-13 asked for a first customer workflow. The older plan started from the customer's own drawings and models. That needs real customer data and a BIM source, and neither was available. Strategy v2 changed the order: build first, from a brief.

## Decision
The v0 workflow is:
1. The user gives a plot and a brief (rooms, floors, setbacks).
2. The system returns several layout options.
3. Each option gets rule checks (pass, fail or unknown) and an indicative cost estimate.

Outputs per option: plan drawings, room schedule, quantities, an IFC model, a 3D view, a check report and a printable report.

Out of scope for v0: reading uploaded drawings or models, edits by prompt, Revit, a detail library, apartments.

## Why
- It needs no customer data to build and test. Synthetic briefs are enough.
- ArchMind makes its own IFC model, so a firm that works only in 2D is still served.
- Every output goes through one check layer, so the same checks can later run on uploaded designs.

## Alternatives considered
- Start with analysis of uploaded PDF and IFC (the earlier Master Blueprint order). Rejected for v0: it depends on customer data we do not have.
- Start with Revit write-back. Rejected: it needs a Windows machine, a licence and a customer model.

## Consequences
- Designs are concept level. Structural, plumbing, electrical and local rule sign-off need qualified people (see ../limitations.md).
- The actor-by-actor workflow map in the ARCH-13 ticket text (architect, BIM coordinator, reviewer, project manager, quantity surveyor) is not built. v0 has one flow: brief to options.
- Cost is indicative, never a quote.

## What would reopen this
- A customer or partner cannot use the output without first importing their own drawings.
- An independent architect rates the layout options poorly, so Build is not the right first step.
- The owner reorders the phases in Strategy v2.
