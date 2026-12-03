"""The geometric invariants an edit may not break (ARCH-200). Rule checks are not here: an edit that makes
a rule fail is still applied, and the failing check is reported (checks.py, summary.py)."""

from archmind.design.edits.ops import EditRefused, Refusal
from archmind.design.edits.shift import (
    CORRIDOR,
    MIN_PASSAGE_CLEAR,
    MIN_ROOM_CLEAR,
    STAIR,
    Report,
    label,
    parts,
)
from archmind.design.geometry import EPS
from archmind.design.layout import Floor, LayoutOption


def _area_gap(floor: Floor) -> float:
    return floor.footprint.area - sum(r.area for r in parts(floor).values())


def _plot_overshoot(opt: LayoutOption, floor: Floor) -> tuple[str, float] | None:
    o, p = floor.outer, opt.plot
    over = {
        "left": p.x - o.x,
        "right": o.x + o.w - p.x - p.w,
        "front": p.y - o.y,
        "rear": o.y + o.d - p.y - p.d,
    }
    side, amount = max(over.items(), key=lambda kv: kv[1])
    return (side, amount) if amount > EPS else None


def invariant_violations(opt: LayoutOption) -> list[Refusal]:
    """Everything that is wrong with the geometry of a layout; empty for a sound one. No sizes here:
    minimum sizes depend on what an edit changed (see validate_edit)."""
    out: list[Refusal] = []
    for f in opt.floors:
        over = _plot_overshoot(opt, f)
        if over:
            side, amount = over
            out.append(
                Refusal(
                    code="outside_plot",
                    message=f"The outer face of the {side} wall on floor {f.level} would be "
                    f"{amount * 1000:.1f} mm beyond the plot boundary.",
                )
            )
    for below, above in zip(opt.floors, opt.floors[1:], strict=False):
        if not below.footprint.contains(above.footprint):
            out.append(
                Refusal(
                    code="upper_overhangs",
                    message=f"Floor {above.level} would stick out past floor {below.level}; "
                    "an upper floor may not be wider than the one below.",
                )
            )
    for f in opt.floors:
        ps = parts(f)
        for name, r in ps.items():
            if not f.footprint.contains(r):
                out.append(
                    Refusal(
                        code="overlap", message=f"{label(f, name)} would lie outside the floor's footprint."
                    )
                )
        names = list(ps)
        for i, a in enumerate(names):
            for b in names[i + 1 :]:
                if ps[a].overlaps(ps[b]):
                    out.append(
                        Refusal(
                            code="overlap",
                            message=f"{label(f, a)} and {label(f, b)} would overlap.",
                        )
                    )
        if abs(_area_gap(f)) > 1e-6:
            out.append(
                Refusal(
                    code="gap",
                    message=f"Floor {f.level} would have {abs(_area_gap(f)):.4f} m2 "
                    f"{'uncovered' if _area_gap(f) > 0 else 'covered twice'}.",
                )
            )
    return out


def validate_edit(new: LayoutOption, report: Report) -> None:
    """Raise EditRefused for the first broken invariant. Minimum sizes apply to the parts the edit
    changed only, so an old narrow room does not block an unrelated edit."""
    for s in report.shifts:
        floor = new.floors[s.level]
        ps = parts(floor)
        for name in s.moved:
            clear = floor.clear(ps[name])
            minimum = MIN_PASSAGE_CLEAR if name in (CORRIDOR, STAIR) else MIN_ROOM_CLEAR
            if clear.min_side < minimum - 1e-9:
                dim, size = ("width", clear.w) if clear.w <= clear.d else ("depth", clear.d)
                shown = f"{size * 1000:.1f} mm" if size > 0 else "no room left"
                raise EditRefused(
                    "room_too_small",
                    f"{label(floor, name)} would be {shown} {dim} between wall faces; "
                    f"nothing is drawn narrower than {minimum * 1000:.0f} mm.",
                )
    bad = invariant_violations(new)
    if bad:
        raise EditRefused(bad[0].code, bad[0].message)
