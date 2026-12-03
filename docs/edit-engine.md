# Edit engine (ARCH-200)

An edit changes a building through typed operations. Something else (a form today, a chat later) only
proposes an operation. The code in `apps/api/archmind/design/edits/` checks it, applies it to a copy of the
layout, re-runs the rule checks, quantities and estimate, and saves the result as a new revision.
Nothing in it calls an AI.

## Revisions

An edit never changes an option. It adds a `design_options` row with `parent_option_id` (the option it was
made from), `edit` (the operation, as JSON) and `created_by`. All three are null on a generated option.
The revision shares the parent's brief, is named `<root label> r<n>` (for example `option-2 r3`), and is an
ordinary option: plan, 3D, checks, estimate, report, IFC and exports work on it. A saved interior is not
copied (the room sizes changed); the interior studio starts from auto-furnish. Deleting a project, the
retention job and demo reset delete a whole chain in one statement. An edit counts as project activity for
retention. A `change_brief` makes a new brief and three new options with no parent (their `edit` records the
operation).

## Units and precision

Operations take millimetres, as integers or decimals, to 0.1 mm. A finer value is refused (`bad_distance`).
Inside, everything is metres. Coordinates are stored to 0.1 mm (4 decimal places) and the JSON column keeps
them exactly. Before ARCH-200 the derived walls and terraces were rounded to 1 cm, which hid small edits;
they now round to 0.1 mm. Quantities are rounded to 0.001 as before, so a 1 mm change can disappear from a
volume (a 1 mm move of a 115 mm partition is 0.0003 m3) while it shows in lengths and areas. Quantity and
estimate differences are computed from the rounded figures a user sees.

## Operations

`move_wall` moves one side of a room (`room_id`, `side`), or an external side of a floor (`floor`, `side`,
no room), by `distance_mm`. Positive is away from the room (the room grows), negative towards it.

What moves:
- A wall moves as a whole straight run: every edge on the same line that joins the one you named end to end.
  Rooms on both sides change by the same distance, so rooms keep tiling the footprint.
- A run on the footprint edge moves the footprint, the rooms along it and the corridor.
- The run must have exactly the same extent on both sides. If a room on one side ends part-way along
  the neighbour's wall, moving it would leave a step, so it is refused (`wall_not_straight`).
- The stair is one rectangle repeated on every floor. A run that includes it also moves on every other floor,
  through the stair's edge, so the stair stays equal on all floors.
- An external wall flush with a wall on another floor moves with it only where it must: a lower wall moving
  in drags the upper wall in; an upper wall moving out drags the lower wall out. A lower wall moving out, or
  an upper wall moving in, leaves the other floor alone, so a terrace appears or changes.
  A strip narrower than a door (0.9 m) is a ledge: it is drawn, but no door opens onto it (ARCH-203).
- Windows, doors and closed sides are worked out again from the new rectangles, as on every load.

`resize_room` sets a room's `width` (x) or `depth` (y) to `size_mm`, measured `clear` (between wall faces,
as the rule checks measure; the default) or `centreline`. It is one `move_wall`: of `move_side` if given,
otherwise the right (width) or rear (depth) wall, then the opposite one if that is refused.

`change_brief` changes `bedrooms`, `dining`, `floors`, `setbacks_mm`, `plot_width_mm`, `plot_depth_mm` or
`room_areas`, and regenerates through the same code as `POST /projects/{id}/briefs` (`archmind/briefs.py`).
Only the fields given change. A brief that is not valid, or no layout, is refused.

## Refusals

A refusal has a `code` and a plain `message` that names the limit. Geometry only: a rule check failing is
never a reason (the edit is applied and the failing check is in the diff).

| code | when |
|---|---|
| `unknown_room`, `unknown_floor` | the id or level is not in this option |
| `no_change` | zero distance, a size already met, or a brief with those values |
| `bad_distance` | not finite, over 50 m, or finer than 0.1 mm |
| `wall_not_straight` | the wall has different rooms at its two ends (a step) |
| `room_too_small` | a changed room under 900 mm clear in either direction, or a corridor or stair under 600 mm |
| `outside_plot` | the outer face of a wall would pass the plot boundary |
| `upper_overhangs` | an upper floor would be wider than the floor below |
| `stair_mismatch` | the stair is not the same on every floor, so it cannot move |
| `overlap`, `gap` | safety net: the rooms would overlap or no longer cover the footprint |
| `invalid_brief`, `no_layout` | `change_brief`: the brief is invalid, or nothing could be generated |

Setbacks are a rule, not geometry: a building pushed into a setback is applied and
`footprint.inside_setbacks` and the setback checks report it.

## The contract (Python)

```python
from archmind.design.edits import (
    MoveWall, ResizeRoom, ChangeBrief, EditOp, EditRefused,
    EditPreview, OptionDiff, OptionState, ApplyResult, preview, apply, compare, revisions,
)
preview(layout, brief, pack, op, rates) -> EditPreview      # pure; nothing saved
apply(db, principal, option_row, op) -> ApplyResult         # saves; caller commits
compare(a: OptionState, b: OptionState, pack, rates) -> OptionDiff
```

`preview` takes the project's rate table as a fifth argument. `OptionDiff` holds changed rooms (before and
after: centreline and clear size, clear area), changed footprints, the checks (`newly_failing`,
`newly_resolved`, `unchanged_count`, `other_changes`, and the headline text before and after from
`summary.py`), changed quantities and the estimate (totals and the lines whose quantity changed).
Nothing there says a design passes or is allowed.

## API

All under `/api/v1`. Another organisation's option is a 404. Roles that may create briefs may preview and
apply; every role may read.

- `POST /options/{id}/edits/preview` body: an operation. Returns `EditPreview`. Saves nothing.
- `POST /options/{id}/edits` body: an operation. Returns `ApplyResult` (201). Honours `Idempotency-Key`
  as brief creation does; a refused edit does not use the key up. Audit event `option.edit`, usage event
  `option_edited` (or the brief events for `change_brief`).
- `GET /options/{id}/revisions` the chain from the root to this option, and its children.
- `GET /options/{id}/compare/{other_id}` the difference from the first option to the second, for two options of one project.

A refusal is HTTP 422 with `{"detail": {"code": ..., "message": ...}}`.
