"""Setbacks a brief gets when the user leaves them empty (ARCH-196), and what to say when no layout fits.

The rule pack's setback rules are minimums the checks compare against. The brief's own setbacks are what
the generator builds inside. They used to be two unrelated sets of numbers: the form's fixed defaults
(3 / 1.5 / 1 / 1 m) left a 30x40 ft plot with a 7 x 7.7 m footprint, too small for the rooms, although the
pack asks for only 0.9 / 0.7 / 0.7 m there. The defaults now come from the pack, for the entered plot."""

import math
from typing import Any

from archmind.design.brief import DesignBrief, Setbacks
from archmind.design.rules import RulePack, load_pack

SIDES = ("front", "rear", "left", "right")
NO_FIGURES = "this rule pack has no setback figures for a plot this size; enter all four setbacks"


def _up(v: float) -> float:
    """Round up to 1 mm, so a share of the plot depth (0.12 x 12.192 m) never lands just under the minimum."""
    return math.ceil(v * 1000 - 1e-9) / 1000


def pack_setbacks(pack: RulePack, width: float, depth: float) -> Setbacks | None:
    """The smallest setbacks the pack allows for this plot, or None if it has no setback rule for the size.
    Small plots need a gap on one side only (that side is the left one); larger plots need both."""
    p = pack.for_plot(width, depth)
    front, rear = p.get("setback.front.min"), p.get("setback.rear.min")
    one, both = p.get("setback.side.one.min"), p.get("setback.side.min")
    if front is None or rear is None or (one is None and both is None):
        return None
    left, right = (one.value, 0.0) if one else (both.value, both.value)  # type: ignore[union-attr]
    return Setbacks(front=_up(front.value), rear=_up(rear.value), left=_up(left), right=_up(right))


def fill_setbacks(body: dict[str, Any], pack_id: str) -> tuple[dict[str, Any], str | None]:
    """The brief with every missing or null setback taken from the pack for its plot.
    Returns (brief, problem): a problem is a message for the user, set when the pack has no figure here."""
    given = body.get("setbacks")
    given = given if isinstance(given, dict) else {}
    missing = [s for s in SIDES if given.get(s) is None]
    w, d = body.get("plot_width_m"), body.get("plot_depth_m")
    plot_ok = all(isinstance(v, int | float) and not isinstance(v, bool) and v > 0 for v in (w, d))
    if not missing or not plot_ok:
        return body, None  # nothing to fill, or the plot itself is invalid and validation will say so
    mins = pack_setbacks(load_pack(pack_id), float(w or 0), float(d or 0))
    if mins is None:
        return body, NO_FIGURES
    filled = {s: given[s] if s not in missing else getattr(mins, s) for s in SIDES}
    return {**body, "setbacks": filled}, None


def explain_no_layout(brief: DesignBrief) -> str:
    """Why nothing fits, naming the input to change. Tries the pack's own setbacks to tell causes apart."""
    from archmind.design.layout import generate  # local import: layout imports the brief

    sb = brief.setbacks
    mins = pack_setbacks(load_pack(brief.rule_pack), brief.plot_width_m, brief.plot_depth_m)
    if mins and any(getattr(sb, s) > getattr(mins, s) + 1e-9 for s in SIDES):
        if generate(brief.model_copy(update={"setbacks": mins}), n=1):
            return (
                f"no layout fits inside your setbacks (front {sb.front:g}, rear {sb.rear:g}, "
                f"left {sb.left:g}, right {sb.right:g} m). The rule pack asks for only front {mins.front:g}, "
                f"rear {mins.rear:g}, left {mins.left:g}, right {mins.right:g} m on this plot: reduce the "
                "setbacks, or clear the setback fields to use those."
            )
    floors = "" if brief.floors == 2 else " Set floors to Ground + first."
    return (
        "no layout fits these rooms on this plot, even with the smallest setbacks the rule pack allows: "
        "reduce the number of bedrooms or bathrooms, untick the separate dining room, or enlarge the "
        f"plot.{floors}"
    )
