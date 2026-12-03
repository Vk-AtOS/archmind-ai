"""The assistant's tools (ARCH-201): plain functions that providers call, each returning typed results.

Every number a user is shown comes from here: rule results from the edit engine's checks diff (worded by
design/summary.py), temperatures from the thermal model, facts about codes from knowledge library hits.
Nothing in this module saves anything or calls a model. An edit the engine refuses is a result
(`EditProposal.refused`), not an exception."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from archmind.assistant.schemas import (
    Alternative,
    Assumption,
    CheckLine,
    ChecksOut,
    Citation,
    CostOut,
    DesignDescription,
    EditProposal,
    FailedCheck,
    KnowledgeAnswer,
    QuantityOut,
    RoomChangeOut,
    RoomInfo,
    TemperatureDifference,
    TemperatureExplanation,
    WhatChanged,
)
from archmind.design import thermal
from archmind.design.brief import DesignBrief
from archmind.design.checks import run_checks
from archmind.design.edits import (
    ChangeBrief,
    EditOp,
    EditRefused,
    MoveWall,
    OptionDiff,
    OptionState,
    ResizeRoom,
    compare,
    preview,
)
from archmind.design.edits.ops import Refusal
from archmind.design.estimate import RateTable
from archmind.design.layout import Floor, LayoutOption, Room
from archmind.design.rules import RulePack, load_pack
from archmind.design.summary import check_summary, pack_status
from archmind.knowledge import Hit, search
from archmind.models import DesignOption

SIDES = ("front", "rear", "left", "right")
_EPS = 1e-4  # 0.1 mm: how close a room edge must be to the footprint edge to be on the outside


@dataclass
class ToolContext:
    """The option the conversation is about, loaded and scoped by the caller (routers.projects._option)."""

    db: Session
    option: DesignOption
    layout: LayoutOption
    brief: DesignBrief
    rates: RateTable
    parent: DesignOption | None = None

    @property
    def pack(self) -> RulePack:
        return load_pack(self.brief.rule_pack)

    def rooms(self) -> list[tuple[Floor, Room]]:
        return [(f, r) for f in self.layout.floors for r in f.rooms]


# ---- display ------------------------------------------------------------------------------------------


def display_kelvin(d: float) -> str:
    """A signed temperature difference that never reads as zero unless it is exactly zero:
    kelvin from 0.01 K, then millikelvin, microkelvin, and scientific notation below a microkelvin."""
    if d == 0:
        return "0 K (the model sees no change)"
    sign, a = ("+" if d > 0 else "-"), abs(d)
    if a >= 0.01:
        return f"{sign}{a:.2f} K"
    for scale, unit in ((1e-3, "mK"), (1e-6, "µK")):
        if a >= scale:
            v = a / scale
            s = f"{v:.2g}"
            return f"{sign}{(f'{v:.0f}' if float(s) >= 1000 else s)} {unit}"
    return f"{sign}{a:.2e} K"


def mm_text(mm: float) -> str:
    return f"{mm:g} mm"


def _size_text(w: float, d: float, area: float) -> str:
    return f"{w:.3f} m x {d:.3f} m ({area:.2f} m2)"


# ---- describe -----------------------------------------------------------------------------------------


def external_sides(f: Floor, r: Room) -> list[str]:
    fp, rc = f.footprint, r.rect
    on = {
        "front": abs(rc.y - fp.y) < _EPS,
        "rear": abs(rc.y + rc.d - (fp.y + fp.d)) < _EPS,
        "left": abs(rc.x - fp.x) < _EPS,
        "right": abs(rc.x + rc.w - (fp.x + fp.w)) < _EPS,
    }
    return [s for s in SIDES if on[s]]


def describe_design(ctx: ToolContext) -> DesignDescription:
    rooms = []
    for f, r in ctx.rooms():
        c = f.clear(r.rect)
        rooms.append(
            RoomInfo(
                id=r.id,
                name=r.name,
                type=r.type,
                floor=f.level,
                width_m=r.rect.w,
                depth_m=r.rect.d,
                clear_width_m=round(c.w, 4),
                clear_depth_m=round(c.d, 4),
                clear_area_m2=round(c.w * c.d, 3),
                external_sides=external_sides(f, r),
            )
        )
    checks = run_checks(ctx.layout, ctx.brief, ctx.pack)
    fails = [c for c in checks if c.result == "fail"]
    unknowns = sum(c.result == "unknown" for c in checks)
    return DesignDescription(
        option_label=ctx.option.label,
        floors=len(ctx.layout.floors),
        bedrooms=sum(r.type == "bedroom" for _, r in ctx.rooms()),
        rooms=rooms,
        checks_summary=check_summary(ctx.pack, len(fails), unknowns).text,
        failed_checks=[
            FailedCheck(rule_id=c.rule_id, subject=c.subject, measured=c.measured, limit=c.limit, unit=c.unit)
            for c in fails
        ],
        unknown_checks=unknowns,
        rule_pack_status=pack_status(ctx.pack),
        revision_of=ctx.parent.label if ctx.parent else None,
    )


# ---- thermal ------------------------------------------------------------------------------------------


def _temperature(
    a: LayoutOption, b: LayoutOption, brief_a: DesignBrief, brief_b: DesignBrief
) -> TemperatureDifference:
    ra, rb = thermal.assess(a, brief_a), thermal.assess(b, brief_b)
    d = thermal.compare(ra, rb)
    mean = d.annual_indoor_mean_c
    return TemperatureDifference(
        annual_mean_k=mean,
        display=display_kelvin(mean),
        direction="warmer" if mean > 0 else "cooler" if mean < 0 else "no change",
        hottest_month_k=d.values.get("annual.indoor_max_c", 0.0),
        heat_loss_w_k=d.heat_loss_total_w_k,
        before_c=ra.annual.indoor_mean_c,
        after_c=rb.annual.indoor_mean_c,
        orientation_assumed=rb.orientation.assumed,
        orientation_note=rb.orientation.note,
        caveat=rb.label,
        unverified_figures=len(rb.unverified_figures),
    )


def explain_temperature(ctx: ToolContext) -> TemperatureExplanation:
    r = thermal.assess(ctx.layout, ctx.brief)
    return TemperatureExplanation(
        model_version=r.model_version,
        label=r.label,
        orientation_assumed=r.orientation.assumed,
        orientation_note=r.orientation.note,
        outdoor_mean_c=r.annual.outdoor_mean_c,
        indoor_mean_c=r.annual.indoor_mean_c,
        indoor_max_c=r.annual.indoor_max_c,
        indoor_min_c=r.annual.indoor_min_c,
        heat_loss_w_k={str(k): v for k, v in r.heat_loss_w_k.items()},
        heat_loss_total_w_k=r.heat_loss_total_w_k,
        simplifications=list(r.simplifications),
        assumptions=[
            Assumption(
                id=a.figure.id,
                name=a.figure.name,
                value=a.figure.value,
                unit=a.figure.unit,
                source_title=a.source.title,
                verified=a.figure.verified,
            )
            for a in r.assumptions
        ],
        unverified_figures=list(r.unverified_figures),
    )


# ---- diffs --------------------------------------------------------------------------------------------


def _rooms_out(diff: OptionDiff) -> list[RoomChangeOut]:
    def txt(s: object) -> str:
        return "" if s is None else _size_text(s.clear_width_m, s.clear_depth_m, s.clear_area_m2)  # type: ignore[attr-defined]

    return [
        RoomChangeOut(
            room_id=c.room_id,
            name=c.name,
            floor=c.floor,
            status=c.status,
            before=txt(c.before),
            after=txt(c.after),
        )
        for c in diff.rooms
    ]


def _checks_out(diff: OptionDiff) -> ChecksOut:
    def line(c: object) -> CheckLine:
        return CheckLine(
            rule_id=c.rule_id,  # type: ignore[attr-defined]
            subject=c.subject,  # type: ignore[attr-defined]
            measured_after=c.measured_after,  # type: ignore[attr-defined]
            limit=c.limit,  # type: ignore[attr-defined]
            unit=c.unit,  # type: ignore[attr-defined]
            provisional=c.rule_status != "verified",  # type: ignore[attr-defined]
        )

    k = diff.checks
    return ChecksOut(
        newly_failing=[line(c) for c in k.newly_failing],
        newly_resolved=[line(c) for c in k.newly_resolved],
        unchanged_count=k.unchanged_count,
        summary_before=k.summary_before.text,
        summary_after=k.summary_after.text,
    )


def _cost_out(diff: OptionDiff) -> CostOut:
    e = diff.estimate
    return CostOut(
        currency=e.currency,
        total_before=e.total_before,
        total_after=e.total_after,
        delta=e.total_delta,
        label=e.label,
    )


def _quantities_out(diff: OptionDiff) -> list[QuantityOut]:
    return [
        QuantityOut(description=q.description, unit=q.unit, before=q.before, after=q.after, delta=q.delta)
        for q in diff.quantities
        if q.delta != 0
    ][:12]


def describe_op(ctx: ToolContext, op: EditOp) -> str:
    """The edit in plain words."""
    names = {r.id: r.name for _, r in ctx.rooms()}
    if isinstance(op, MoveWall):
        away = "out by" if op.distance_mm > 0 else "in by"
        target = (
            f"the {op.side} wall of {names.get(op.room_id or '', op.room_id)}"
            if op.room_id
            else f"the {op.side} outer wall of floor {op.floor}"
        )
        return f"Move {target} {away} {mm_text(abs(op.distance_mm))}"
    if isinstance(op, ResizeRoom):
        return (
            f"Set the {op.dimension} of {names.get(op.room_id, op.room_id)} to {mm_text(op.size_mm)} "
            f"({'between wall faces' if op.measure == 'clear' else 'wall centreline to centreline'})"
        )
    parts = []
    if op.bedrooms is not None:
        parts.append(f"{op.bedrooms} bedroom{'s' if op.bedrooms != 1 else ''}")
    if op.floors is not None:
        parts.append(f"{op.floors} floor{'s' if op.floors != 1 else ''}")
    if op.dining is not None:
        parts.append("a dining room" if op.dining else "no dining room")
    return "Change the brief to " + (", ".join(parts) or "new values") + " and generate new options"


# ---- propose ------------------------------------------------------------------------------------------


def propose_edit(ctx: ToolContext, op: EditOp) -> EditProposal:
    """Preview an edit and say what it would change. Saves nothing. A refusal is returned, not raised."""
    summary = describe_op(ctx, op)
    try:
        pv = preview(ctx.layout, ctx.brief, ctx.pack, op, ctx.rates)
    except EditRefused as e:
        return EditProposal(ok=False, refused=Refusal(code=e.code, message=e.message), op=op, summary=summary)
    if pv.kind == "revision":
        assert pv.layout is not None and pv.diff is not None
        temp = _temperature(ctx.layout, pv.layout, ctx.brief, ctx.brief)
        notes = list(pv.notes)
        if temp.annual_mean_k == 0 and isinstance(op, MoveWall) and op.room_id:
            f, r = next((f, r) for f, r in ctx.rooms() if r.id == op.room_id)
            if op.side not in external_sides(f, r):
                notes.append(
                    f"The {op.side} wall of {r.name} is inside the house, not on its outer face, "
                    "and the thermal model sees no change from moving it."
                )
        return EditProposal(
            ok=True,
            op=op,
            kind="revision",
            summary=summary,
            notes=notes,
            rooms=_rooms_out(pv.diff),
            checks=_checks_out(pv.diff),
            cost=_cost_out(pv.diff),
            quantities=_quantities_out(pv.diff),
            temperature=temp,
        )
    assert pv.brief is not None
    alts = [
        Alternative(
            label=a.layout.id,
            rooms=sum(len(f.rooms) for f in a.layout.floors),
            floors=len(a.layout.floors),
            checks=_checks_out(a.diff),
            cost=_cost_out(a.diff),
            temperature=_temperature(ctx.layout, a.layout, ctx.brief, pv.brief),
        )
        for a in pv.alternatives
    ]
    first = pv.alternatives[0]
    return EditProposal(
        ok=True,
        op=op,
        kind="regeneration",
        summary=summary,
        notes=[f"{len(alts)} new options would be generated; the first is shown. Your current option stays."],
        rooms=_rooms_out(first.diff),
        checks=_checks_out(first.diff),
        cost=_cost_out(first.diff),
        quantities=_quantities_out(first.diff),
        temperature=alts[0].temperature,
        alternatives=alts,
    )


# ---- knowledge ----------------------------------------------------------------------------------------


def citation(h: Hit) -> Citation:
    return Citation(
        passage_id=h.passage_id,
        heading=h.heading,
        text=h.body[:900],
        source_id=h.source_id,
        title=h.title,
        publisher=h.publisher,
        source_url=h.source_url,
        source_date=h.source_date,
        licence=h.licence,
        jurisdiction=h.jurisdiction,
        kind=h.kind,
        status=h.status,
        source_opened=h.source_opened,
    )


def search_knowledge(
    ctx: ToolContext, query: str, jurisdiction: str | None = None, kind: str | None = None, limit: int = 3
) -> KnowledgeAnswer:
    hits = search(ctx.db, query, jurisdiction=jurisdiction or None, kind=kind or None, limit=limit)
    return KnowledgeAnswer(
        query=query,
        count=len(hits),
        citations=[citation(h) for h in hits],
        note="" if hits else "The knowledge library has nothing matching this question.",
    )


# ---- what changed -------------------------------------------------------------------------------------


def what_changed(ctx: ToolContext) -> WhatChanged:
    """This option against the one it was edited from."""
    if ctx.parent is None:
        return WhatChanged(has_parent=False)
    pl = LayoutOption.model_validate(ctx.parent.layout)
    diff = compare(
        OptionState(layout=pl, brief=ctx.brief),
        OptionState(layout=ctx.layout, brief=ctx.brief),
        ctx.pack,
        ctx.rates,
    )
    return WhatChanged(
        has_parent=True,
        parent_label=ctx.parent.label,
        rooms=_rooms_out(diff),
        checks=_checks_out(diff),
        cost=_cost_out(diff),
        temperature=_temperature(pl, ctx.layout, ctx.brief, ctx.brief),
    )


def edit_from_fields(**f: object) -> EditOp:
    """Build an EditOp from loose fields (the model's tool input); pydantic raises ValueError on a bad one."""
    from pydantic import TypeAdapter

    return TypeAdapter(EditOp).validate_python({k: v for k, v in f.items() if v is not None})


__all__ = ["ChangeBrief", "ToolContext"]
