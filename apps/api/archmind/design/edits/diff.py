"""What differs between two layouts of one project: rooms, rule checks, quantities, estimate (ARCH-200).

Wording of the check headline comes from summary.py, so a diff never says a design passes or is allowed.
Quantities are the engine's own (rounded to 0.001 as quantities.py rounds them); estimate amounts to 0.01.
"""

from collections import Counter

from pydantic import BaseModel

from archmind.design.brief import DesignBrief
from archmind.design.checks import CheckItem, Result, run_checks
from archmind.design.estimate import Estimate, RateTable, estimate
from archmind.design.geometry import GRID_DP, Rect
from archmind.design.layout import Floor, LayoutOption
from archmind.design.quantities import Quantities, compute
from archmind.design.rules import RulePack
from archmind.design.summary import CheckSummary, check_summary


class RoomSize(BaseModel):
    width_m: float  # stored rectangle, wall centreline to wall centreline
    depth_m: float
    clear_width_m: float  # between wall faces, as the rule checks measure
    clear_depth_m: float
    clear_area_m2: float


class RoomChange(BaseModel):
    room_id: str
    name: str
    floor: int
    status: str  # changed | added | removed
    before: RoomSize | None
    after: RoomSize | None


class FootprintChange(BaseModel):
    floor: int
    before: Rect | None
    after: Rect | None


class CheckChange(BaseModel):
    rule_id: str
    subject: str
    before: Result | None  # None: the check did not exist
    after: Result | None
    measured_before: float | None = None
    measured_after: float | None = None
    limit: float | None = None
    unit: str = ""
    rule_status: str = ""


class ChecksDiff(BaseModel):
    newly_failing: list[CheckChange]
    newly_resolved: list[CheckChange]
    unchanged_count: int  # same result and same measured value
    other_changes: list[CheckChange]  # same-or-other result that is neither of the above, or a changed value
    fails_before: int
    fails_after: int
    summary_before: CheckSummary
    summary_after: CheckSummary


class QuantityChange(BaseModel):
    item_id: str
    description: str
    unit: str
    before: float
    after: float
    delta: float


class EstimateLineChange(BaseModel):
    item_id: str
    description: str
    unit: str
    rate: float
    qty_before: float
    qty_after: float
    amount_before: float
    amount_after: float
    amount_delta: float


class EstimateDiff(BaseModel):
    currency: str
    rate_table: str
    rate_label: str
    rate_status: str
    total_before: float
    total_after: float
    total_delta: float
    lines: list[EstimateLineChange]  # only lines whose quantity changed
    warnings: list[str]
    label: str


class OptionDiff(BaseModel):
    rooms: list[RoomChange]
    footprints: list[FootprintChange]
    checks: ChecksDiff
    quantities: list[QuantityChange]
    estimate: EstimateDiff


class Analysis(BaseModel):
    """Everything computed from one layout."""

    checks: list[CheckItem]
    quantities: Quantities
    estimate: Estimate
    summary: CheckSummary


def analyse(layout: LayoutOption, brief: DesignBrief, pack: RulePack, rates: RateTable) -> Analysis:
    checks = run_checks(layout, brief, pack)
    q = compute(layout)
    fails = sum(c.result == "fail" for c in checks)
    unknowns = sum(c.result == "unknown" for c in checks)
    return Analysis(
        checks=checks, quantities=q, estimate=estimate(q, rates), summary=check_summary(pack, fails, unknowns)
    )


def _size(floor: Floor, rect: Rect) -> RoomSize:
    c = floor.clear(rect)
    return RoomSize(
        width_m=round(rect.w, GRID_DP),
        depth_m=round(rect.d, GRID_DP),
        clear_width_m=round(c.w, GRID_DP),
        clear_depth_m=round(c.d, GRID_DP),
        clear_area_m2=round(c.area, GRID_DP),
    )


def _rooms(layout: LayoutOption) -> dict[str, tuple[str, int, RoomSize]]:
    return {r.id: (r.name, f.level, _size(f, r.rect)) for f in layout.floors for r in f.rooms}


def _room_changes(a: LayoutOption, b: LayoutOption) -> list[RoomChange]:
    ra, rb = _rooms(a), _rooms(b)
    out = []
    for rid in [*ra, *(k for k in rb if k not in ra)]:
        before, after = ra.get(rid), rb.get(rid)
        if before == after:
            continue
        name, level, _ = after or before  # type: ignore[misc]
        status = "added" if before is None else "removed" if after is None else "changed"
        out.append(
            RoomChange(
                room_id=rid,
                name=name,
                floor=level,
                status=status,
                before=before[2] if before else None,
                after=after[2] if after else None,
            )
        )
    return out


def _footprints(a: LayoutOption, b: LayoutOption) -> list[FootprintChange]:
    fa = {f.level: f.footprint for f in a.floors}
    fb = {f.level: f.footprint for f in b.floors}
    return [
        FootprintChange(floor=lv, before=fa.get(lv), after=fb.get(lv))
        for lv in sorted(fa.keys() | fb.keys())
        if fa.get(lv) != fb.get(lv)
    ]


def _keyed(checks: list[CheckItem]) -> dict[tuple[str, str, int], CheckItem]:
    seen: Counter[tuple[str, str]] = Counter()
    out = {}
    for c in checks:
        k = (c.rule_id, c.subject)
        out[(*k, seen[k])] = c
        seen[k] += 1
    return out


def _change(key: tuple[str, str, int], a: CheckItem | None, b: CheckItem | None) -> CheckChange:
    ref = b or a
    assert ref is not None
    return CheckChange(
        rule_id=key[0],
        subject=key[1],
        before=a.result if a else None,
        after=b.result if b else None,
        measured_before=a.measured if a else None,
        measured_after=b.measured if b else None,
        limit=ref.limit,
        unit=ref.unit,
        rule_status=ref.rule_status,
    )


def _checks_diff(a: Analysis, b: Analysis) -> ChecksDiff:
    ka, kb = _keyed(a.checks), _keyed(b.checks)
    failing: list[CheckChange] = []
    resolved: list[CheckChange] = []
    other: list[CheckChange] = []
    same = 0
    for key in [*ka, *(k for k in kb if k not in ka)]:
        ca, cb = ka.get(key), kb.get(key)
        ra, rb = ca.result if ca else None, cb.result if cb else None
        if rb == "fail" and ra != "fail":
            failing.append(_change(key, ca, cb))
        elif ra == "fail" and rb != "fail":
            resolved.append(_change(key, ca, cb))
        elif ca is not None and cb is not None and ra == rb and ca.measured == cb.measured:
            same += 1
        else:
            other.append(_change(key, ca, cb))
    return ChecksDiff(
        newly_failing=failing,
        newly_resolved=resolved,
        unchanged_count=same,
        other_changes=other,
        fails_before=sum(c.result == "fail" for c in a.checks),
        fails_after=sum(c.result == "fail" for c in b.checks),
        summary_before=a.summary,
        summary_after=b.summary,
    )


def _quantity_changes(a: Quantities, b: Quantities) -> list[QuantityChange]:
    out = []
    for lb in b.lines:
        la = next((x for x in a.lines if x.item_id == lb.item_id), None)
        before = la.qty if la else 0.0
        if before != lb.qty:
            out.append(
                QuantityChange(
                    item_id=lb.item_id,
                    description=lb.description,
                    unit=lb.unit,
                    before=before,
                    after=lb.qty,
                    delta=round(lb.qty - before, 3),
                )
            )
    return out


def _estimate_diff(a: Estimate, b: Estimate) -> EstimateDiff:
    lines = []
    for lb in b.lines:
        la = next((x for x in a.lines if x.item_id == lb.item_id), None)
        if la is None or la.qty != lb.qty:
            before_amt = la.amount if la else 0.0
            lines.append(
                EstimateLineChange(
                    item_id=lb.item_id,
                    description=lb.description,
                    unit=lb.unit,
                    rate=lb.rate,
                    qty_before=la.qty if la else 0.0,
                    qty_after=lb.qty,
                    amount_before=before_amt,
                    amount_after=lb.amount,
                    amount_delta=round(lb.amount - before_amt, 2),
                )
            )
    return EstimateDiff(
        currency=b.currency,
        rate_table=b.rate_table,
        rate_label=b.rate_label,
        rate_status=b.rate_status,
        total_before=a.total,
        total_after=b.total,
        total_delta=round(b.total - a.total, 2),
        lines=lines,
        warnings=b.warnings,
        label=b.label,
    )


def diff_analyses(a_layout: LayoutOption, a: Analysis, b_layout: LayoutOption, b: Analysis) -> OptionDiff:
    return OptionDiff(
        rooms=_room_changes(a_layout, b_layout),
        footprints=_footprints(a_layout, b_layout),
        checks=_checks_diff(a, b),
        quantities=_quantity_changes(a.quantities, b.quantities),
        estimate=_estimate_diff(a.estimate, b.estimate),
    )
