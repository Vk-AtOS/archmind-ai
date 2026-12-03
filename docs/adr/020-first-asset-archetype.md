# ADR-020: First asset archetype is a small independent house

- Ticket: ARCH-16
- Status: accepted for the archetype; the market is provisional
- Decided: archetype 23 Nov 2026 (Strategy v2, v0 scope). Market default chosen 1 Dec 2026. Recorded: 2 Dec 2026.

## Context
ARCH-16 asked for one first residential asset type. Real sample drawings were not available, so the choice rests on what the generator can build and test with synthetic briefs.

## Decision
The first archetype is an independent house on a small single plot:
- ground floor, or ground plus one floor;
- 1 to 3 bedrooms;
- a regular rectangular plot (no corner, irregular or sloping plots).

Working default market: Bengaluru. This is provisional. It was chosen on 1 Dec 2026 so that one real rule pack exists. The first-market ticket (ARCH-140) is still open.

Plot sizes covered by named tests: about 30x40 ft and 40x60 ft. See ../limitations.md for what is and is not tested.

## Why
- One storey type, one wall system and one stair type keep the generator and the checks small enough to test.
- Small plots are the homes the big design tools do not reach (Strategy v2).
- Apartments are a different workflow. They stay in v2.

## Alternatives considered
- Apartment block or unit. Rejected for v0: more rules, shared walls and services.
- A generic metric rule pack with no city. Kept for tests, but it is not a real place.
- Houses with 4 or more bedrooms. Strategy v2 said 2 to 4 bedrooms; the tested range is 1 to 3, and this ADR follows the tested range.

## Consequences
- Room types are living, dining, kitchen, bedroom and bathroom. No study, pooja room, utility room, garage or car parking.
- Up to 2 floors. No basement, stilt or lift.
- The rule pack data is Bengaluru specific and provisional.

## What would reopen this
- The owner or a design partner confirms a different first market (ARCH-140).
- A local architect finds Bengaluru rule values wrong in a way that changes layouts.
- Real demand is for plots or house types outside this range (corner plots, 4 or more bedrooms, apartments).
