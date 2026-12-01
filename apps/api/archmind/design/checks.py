"""Check engine (ARCH-151): rule pack + layout -> pass / fail / unknown per rule. Unknown is never pass."""

from typing import Literal

from pydantic import BaseModel

from archmind.design.brief import DesignBrief
from archmind.design.geometry import SLAB_DEPTH, Rect
from archmind.design.layout import Floor, LayoutOption, Room
from archmind.design.rules import RulePack
from archmind.design.stairs import stair_size
from archmind.design.walls import STOREY_HEIGHT, openings, stair_is_open, window_area

Result = Literal["pass", "fail", "unknown"]


class CheckItem(BaseModel):
    rule_id: str
    subject: str
    result: Result
    measured: float | None = None
    limit: float | None = None
    unit: str = ""
    rule_status: str = ""  # provisional | verified | internal


def _cmp(
    pack: RulePack, rule_id: str, subject: str, measured: float, kind: Literal["min", "max"], unit: str
) -> CheckItem:
    rule = pack.get(rule_id)
    if rule is None:
        return CheckItem(
            rule_id=rule_id, subject=subject, result="unknown", measured=round(measured, 3), unit=unit
        )
    ok = measured >= rule.value - 1e-6 if kind == "min" else measured <= rule.value + 1e-6
    return CheckItem(
        rule_id=rule_id,
        subject=subject,
        result="pass" if ok else "fail",
        measured=round(measured, 3),
        limit=rule.value,
        unit=unit,
        rule_status=rule.status,
    )


def _stair_checks(pack: RulePack, label: str, clear: Rect) -> list[CheckItem]:
    """Two flights side by side: each flight's width, the length they need, and risers per flight."""
    need = stair_size(pack)
    items = [_cmp(pack, "stair.width.min", f"{label} stair flight", clear.w / 2, "min", "m")]
    rules = [pack.get(i) for i in ("stair.width.min", "stair.riser.max", "stair.tread.min")]
    length = CheckItem(
        rule_id="stair.length",
        subject=f"{label} stair",
        result="unknown",
        measured=round(clear.d, 3),
        unit="m",
    )
    if all(rules):
        length.result = "pass" if clear.d >= need.length - 1e-6 else "fail"
        length.limit = need.length
        length.rule_status = "verified" if all(r and r.status == "verified" for r in rules) else "provisional"
    risers = _cmp(
        pack, "stair.flight.risers.max", f"{label} stair flight", need.risers_per_flight, "max", "count"
    )
    if pack.get("stair.riser.max") is None:
        risers = CheckItem(rule_id=risers.rule_id, subject=risers.subject, result="unknown", unit=risers.unit)
    return [*items, length, risers]


def _window_check(pack: RulePack, floor: Floor, room: Room) -> CheckItem:
    total, largest = window_area(floor, room.id)
    if room.type == "bathroom":  # the rule is for a single window or ventilator
        return _cmp(pack, "window.bathroom.area.min", room.id, largest, "min", "m2")
    rule = "window.kitchen.area.ratio.min" if room.type == "kitchen" else "window.area.ratio.min"
    area = floor.clear(room.rect).area
    return _cmp(pack, rule, room.id, total / area if area > 0 else 0.0, "min", "ratio")


def _internal(rule_id: str, subject: str, ok: bool) -> CheckItem:
    return CheckItem(
        rule_id=rule_id, subject=subject, result="pass" if ok else "fail", rule_status="internal"
    )


def run_checks(opt: LayoutOption, brief: DesignBrief, pack: RulePack) -> list[CheckItem]:
    pack = pack.for_plot(brief.plot_width_m, brief.plot_depth_m)
    plot_area = opt.plot.area
    sb = brief.setbacks
    if pack.get("setback.side.one.min"):  # small plots: a gap is needed on any one side only
        sides = [_cmp(pack, "setback.side.one.min", "plot (wider side)", max(sb.left, sb.right), "min", "m")]
    else:
        sides = [
            _cmp(pack, "setback.side.min", "plot (left)", sb.left, "min", "m"),
            _cmp(pack, "setback.side.min", "plot (right)", sb.right, "min", "m"),
        ]
    if pack.get("height.max"):
        # ponytail: nominal storeys only; add plinth, parapet and stilt once layouts model them.
        height = _cmp(pack, "height.max", "building", len(opt.floors) * STOREY_HEIGHT, "max", "m")
    else:
        height = _cmp(pack, "floors.max", "building", len(opt.floors), "max", "count")
    items = [
        _cmp(pack, "setback.front.min", "plot", brief.setbacks.front, "min", "m"),
        _cmp(pack, "setback.rear.min", "plot", brief.setbacks.rear, "min", "m"),
        *sides,
        height,
        _cmp(pack, "room.height.min", "every room", STOREY_HEIGHT - SLAB_DEPTH, "min", "m"),
        _cmp(pack, "coverage.max", "building", opt.floors[0].outer.area / plot_area, "max", "ratio"),
        _cmp(pack, "far.max", "building", sum(f.outer.area for f in opt.floors) / plot_area, "max", "ratio"),
    ]
    has_dining = any(r.type == "dining" for f in opt.floors for r in f.rooms)
    for f in opt.floors:
        label = f"floor {f.level}"
        items.append(_internal("footprint.inside_setbacks", label, _buildable(brief).contains(f.outer)))
        if f.corridor is not None:
            items.append(
                _cmp(
                    pack, "corridor.width.min", f"{label} corridor", f.clear(f.corridor).min_side, "min", "m"
                )
            )
        if f.stair is not None:
            items.append(_internal("stair.reachable", label, stair_is_open(f)))
            items += _stair_checks(pack, label, f.clear(f.stair))
        parts = [r.rect for r in f.rooms] + [x for x in (f.corridor, f.stair) if x is not None]
        overlap = any(a.overlaps(b) for i, a in enumerate(parts) for b in parts[i + 1 :])
        items.append(_internal("rooms.no_overlap", label, not overlap))
        windowed = {o.room_id for o in openings(f) if o.kind == "window"}
        for r in f.rooms:
            items.append(_internal("room.has_window", r.id, r.id in windowed))
            items.append(_window_check(pack, f, r))
            # Without a dining room, people eat in the kitchen, so it has to be bigger.
            kind = "kitchen_dining" if r.type == "kitchen" and not has_dining else r.type
            items.append(_internal("room.inside_footprint", r.id, f.footprint.contains(r.rect)))
            items.append(_cmp(pack, f"room.{kind}.area.min", r.id, f.clear(r.rect).area, "min", "m2"))
            items.append(_cmp(pack, f"room.{kind}.width.min", r.id, f.clear(r.rect).min_side, "min", "m"))
    return items


def _buildable(brief: DesignBrief) -> Rect:
    return Rect(
        x=brief.setbacks.left,
        y=brief.setbacks.front,
        w=brief.buildable_width,
        d=brief.buildable_depth,
    )


def hard_failures(opt: LayoutOption, brief: DesignBrief, pack: RulePack) -> list[CheckItem]:
    """Failures of rules the generator itself controls. Brief-level failures (setbacks) are reported,
    not used to discard options, because no layout can fix them."""
    brief_level = {
        "setback.front.min",
        "setback.rear.min",
        "setback.side.min",
        "setback.side.one.min",
    }
    return [c for c in run_checks(opt, brief, pack) if c.result == "fail" and c.rule_id not in brief_level]
