# ADR-021: First input is a typed brief from a form

- Ticket: ARCH-17
- Status: accepted
- Decided: 23 Nov 2026 (Strategy v2, v0 scope). Recorded: 2 Dec 2026.
- Replaces: the ARCH-17 ticket text, which named PDF as the mandatory drawing input and IFC as the structured path. Strategy v2 moved both to later phases.

## Context
The ticket asked which drawing format to read first. With Build as the v0 workflow (ADR-019), the system does not need to read drawings to give its first result.

## Decision
- Input: a typed design brief entered in a web form (plot size, setbacks, floors, room list, optional room sizes, rule pack). It is checked against a typed schema.
- Output: the system generates its own IFC4 model from a chosen layout.
- Not supported in v0: importing PDF, DXF, DWG, or a customer's IFC.
- Planned: PDF and customer IFC in v1; DWG and DXF in v2 (Strategy v2).

## Why
- A typed brief can be checked. Bad input gets a clear field error.
- No parser, OCR or customer file rights are needed.
- Generated IFC can be read back in tests and compared with the layout.

## Alternatives considered
- PDF first. Rejected for v0: it needs real drawings and measuring, which is still research (ARCH-144).
- Customer IFC first. Rejected for v0: it needs customer models.
- A natural-language prompt that fills the brief. Not in v0; the form is the only intake.

## Consequences
- Users with an existing drawing must type the plot and rooms by hand.
- No claim can be made about reading drawings or models.

## What would reopen this
- A partner will only try the product if it reads their existing PDF or IFC.
- ARCH-144 shows that reliable reading is now practical.
- Form entry turns out to be the main reason pilots do not finish a project.
