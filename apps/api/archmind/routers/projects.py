import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from archmind import idempotency
from archmind.db import get_db
from archmind.design.brief import DesignBrief
from archmind.design.checks import CheckItem, run_checks
from archmind.design.drawings import ScheduleRow, plan_svg, schedule
from archmind.design.estimate import Estimate, RateTable, estimate
from archmind.design.ifc import build
from archmind.design.layout import LayoutOption, generate
from archmind.design.quantities import Quantities, compute
from archmind.design.rules import list_packs, load_pack
from archmind.design.setbacks import NO_FIGURES, explain_no_layout, fill_setbacks, pack_setbacks
from archmind.design.summary import PackStatus, Tone, check_summary, pack_status
from archmind.design.units import Unit
from archmind.design.walls import Opening, Wall, openings, walls
from archmind.events import record
from archmind.exports.audit import project_of, record_download
from archmind.models import Brief, DesignOption, Project
from archmind.rates import find_table, option_rates, project_rates
from archmind.security import Principal, audit, current

router = APIRouter(prefix="/api/v1", tags=["projects"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=300)
    rule_pack: str = Field(default="generic-metric-v0", max_length=100)

    @field_validator("rule_pack")
    @classmethod
    def _known_pack(cls, v: str) -> str:
        return load_pack(v).id


class RulePackOut(BaseModel):
    id: str
    jurisdiction: str
    status_note: str


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    location: str
    rule_pack: str
    rule_note: str
    rule_pack_status: PackStatus  # provisional until an architect has verified the pack
    rate_table: str
    created_at: str


class OptionSummary(BaseModel):
    id: uuid.UUID
    label: str
    score: float
    failed_checks: int
    unknown_checks: int
    rule_pack_status: PackStatus
    summary_tone: Tone  # verified only for a verified pack: clients must not pick their own style
    summary_text: str
    built_up_m2: float
    estimate_total: float
    currency: str


class BriefOut(BaseModel):
    id: uuid.UUID
    created_at: str
    data: dict[str, Any]
    options: list[OptionSummary]


class OptionDetail(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    label: str
    layout: LayoutOption
    walls: list[Wall]  # the same ones the plan and the IFC model use
    openings: list[Opening]
    rule_note: str  # what the rule pack does not cover
    rule_pack_status: PackStatus
    summary_tone: Tone
    summary_text: str
    checks: list[CheckItem]
    quantities: Quantities
    estimate: Estimate
    schedule: list[ScheduleRow]


def _project(db: Session, p: Principal, project_id: uuid.UUID) -> Project:
    pr = db.get(Project, project_id)
    if pr is None or pr.org_id != p.org_id:  # same 404 for missing and other tenants: no existence leak
        raise HTTPException(404, "project not found")
    return pr


def _option(
    db: Session, p: Principal, option_id: uuid.UUID
) -> tuple[DesignOption, LayoutOption, DesignBrief]:
    o = db.get(DesignOption, option_id)
    if o is None or o.org_id != p.org_id:
        raise HTTPException(404, "option not found")
    b = db.get(Brief, o.brief_id)
    assert b is not None
    return o, LayoutOption.model_validate(o.layout), DesignBrief.model_validate(b.data)


def _summary(o: DesignOption, layout: LayoutOption, brief: DesignBrief, rates: RateTable) -> OptionSummary:
    checks = run_checks(layout, brief, load_pack(brief.rule_pack))
    q = compute(layout)
    est = estimate(q, rates)
    fails, unknowns = sum(c.result == "fail" for c in checks), sum(c.result == "unknown" for c in checks)
    s = check_summary(load_pack(brief.rule_pack), fails, unknowns)
    return OptionSummary(
        id=o.id,
        label=o.label,
        score=o.score,
        failed_checks=fails,
        unknown_checks=unknowns,
        rule_pack_status=s.pack_status,
        summary_tone=s.tone,
        summary_text=s.text,
        built_up_m2=q.get("built_up_area").qty,
        estimate_total=est.total,
        currency=est.currency,
    )


def _out(pr: Project) -> ProjectOut:
    return ProjectOut(
        id=pr.id,
        name=pr.name,
        location=pr.location,
        rule_pack=pr.rule_pack,
        rule_note=load_pack(pr.rule_pack).status_note,
        rule_pack_status=pack_status(load_pack(pr.rule_pack)),
        rate_table=pr.rate_table,
        created_at=pr.created_at.isoformat(),
    )


@router.get("/rule-packs", response_model=list[RulePackOut])
def rule_packs(p: Principal = Depends(current)) -> list[RulePackOut]:
    return [RulePackOut.model_validate(x.model_dump()) for x in list_packs()]


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(p: Principal = Depends(current), db: Session = Depends(get_db)) -> list[ProjectOut]:
    rows = db.scalars(select(Project).where(Project.org_id == p.org_id).order_by(Project.created_at.desc()))
    return [_out(r) for r in rows]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    body: ProjectIn,
    response: Response,
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None),
) -> ProjectOut:
    p.require("create_project")
    idem = idempotency.begin(db, p.org_id, idempotency_key, "POST /projects", body.model_dump())
    if idem and idem.first_response:
        response.headers["Idempotent-Replayed"] = "true"
        return ProjectOut.model_validate(idem.first_response)
    pr = Project(
        org_id=p.org_id,
        name=body.name,
        location=body.location,
        rule_pack=body.rule_pack,
        created_by=p.user.id,
    )
    db.add(pr)
    db.flush()
    audit(db, "project.create", p.org_id, p.user.id, str(pr.id))
    out = _out(pr)
    if idem:
        idem.save(db, out.model_dump(mode="json"), pr.id)
    db.commit()
    return out


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> ProjectOut:
    return _out(_project(db, p, project_id))


class DefaultSetbacks(BaseModel):
    front: float
    rear: float
    left: float
    right: float
    source: str  # the rule pack these come from


@router.get("/projects/{project_id}/default-setbacks", response_model=DefaultSetbacks)
def default_setbacks(
    project_id: uuid.UUID,
    plot_width_m: float = Query(gt=0, le=100),
    plot_depth_m: float = Query(gt=0, le=100),
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> DefaultSetbacks:
    """What the project's rule pack asks for on this plot: the form's starting values (ARCH-196)."""
    pr = _project(db, p, project_id)
    s = pack_setbacks(load_pack(pr.rule_pack), plot_width_m, plot_depth_m)
    if s is None:
        raise HTTPException(422, NO_FIGURES)
    return DefaultSetbacks(front=s.front, rear=s.rear, left=s.left, right=s.right, source=pr.rule_pack)


class RateChoice(BaseModel):
    rate_table: str = Field(min_length=1, max_length=100)


@router.put("/projects/{project_id}/rate-table", response_model=ProjectOut)
def set_rate_table(
    project_id: uuid.UUID,
    body: RateChoice,
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p.require("create_project")
    pr = _project(db, p, project_id)
    table = find_table(db, p.org_id, body.rate_table)
    if table is None:  # same answer for missing and other tenants: no existence leak
        raise HTTPException(422, "unknown rate table")
    audit(db, "project.rate_table", p.org_id, p.user.id, str(pr.id), old=pr.rate_table, new=table.id)
    pr.rate_table = table.id
    db.commit()
    return _out(pr)


@router.post("/projects/{project_id}/briefs", response_model=BriefOut, status_code=201)
def create_brief(
    project_id: uuid.UUID,
    body: dict[str, Any],
    response: Response,
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None),
) -> BriefOut:
    p.require("create_brief")
    pr = _project(db, p, project_id)
    idem = idempotency.begin(db, p.org_id, idempotency_key, f"POST /projects/{pr.id}/briefs", body)
    if idem and idem.first_response:
        response.headers["Idempotent-Replayed"] = "true"
        return BriefOut.model_validate(idem.first_response)
    body, problem = fill_setbacks(body, pr.rule_pack)  # empty setbacks come from the rule pack (ARCH-196)
    if problem:
        raise HTTPException(422, problem)
    try:
        brief = DesignBrief.model_validate({**body, "rule_pack": pr.rule_pack})
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False)) from e
    layouts = generate(brief, n=3)
    if not layouts:
        raise HTTPException(422, explain_no_layout(brief))
    b = Brief(org_id=p.org_id, project_id=pr.id, data=brief.model_dump(), created_by=p.user.id)
    db.add(b)
    db.flush()
    rows = []
    for lo in layouts:
        o = DesignOption(
            org_id=p.org_id,
            brief_id=b.id,
            label=lo.id,
            layout=lo.model_dump(mode="json"),
            score=lo.score.total if lo.score else 0.0,
            generator_version=lo.generator_version,
        )
        db.add(o)
        rows.append((o, lo))
    db.flush()
    audit(db, "brief.create", p.org_id, p.user.id, str(b.id), options=len(rows))
    record(db, p, "brief_created", pr.id)
    record(db, p, "options_generated", pr.id)
    rates = project_rates(db, pr)
    out = BriefOut(
        id=b.id,
        created_at=b.created_at.isoformat(),
        data=b.data,
        options=[_summary(o, lo, brief, rates) for o, lo in rows],
    )
    if idem:
        idem.save(db, out.model_dump(mode="json"), pr.id)
    db.commit()
    return out


@router.get("/projects/{project_id}/briefs", response_model=list[BriefOut])
def list_briefs(
    project_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> list[BriefOut]:
    pr = _project(db, p, project_id)
    out = []
    rates = project_rates(db, pr)
    for b in db.scalars(select(Brief).where(Brief.project_id == pr.id).order_by(Brief.created_at.desc())):
        brief = DesignBrief.model_validate(b.data)
        opts = db.scalars(
            select(DesignOption).where(DesignOption.brief_id == b.id).order_by(DesignOption.label)
        )
        summaries = [_summary(o, LayoutOption.model_validate(o.layout), brief, rates) for o in opts]
        out.append(BriefOut(id=b.id, created_at=b.created_at.isoformat(), data=b.data, options=summaries))
    return out


@router.get("/options/{option_id}", response_model=OptionDetail)
def get_option(
    option_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> OptionDetail:
    o, layout, brief = _option(db, p, option_id)
    b = db.get(Brief, o.brief_id)
    assert b is not None
    record(db, p, "option_opened", b.project_id)
    db.commit()
    q = compute(layout)
    pack = load_pack(brief.rule_pack)
    checks = run_checks(layout, brief, pack)
    s = check_summary(
        pack, sum(c.result == "fail" for c in checks), sum(c.result == "unknown" for c in checks)
    )
    return OptionDetail(
        id=o.id,
        project_id=b.project_id,
        label=o.label,
        layout=layout,
        walls=[w for f in layout.floors for w in walls(f)],
        openings=[x for f in layout.floors for x in openings(f)],
        rule_note=pack.status_note,
        rule_pack_status=s.pack_status,
        summary_tone=s.tone,
        summary_text=s.text,
        checks=checks,
        quantities=q,
        estimate=estimate(q, option_rates(db, o)),
        schedule=schedule(layout),
    )


@router.get("/options/{option_id}/plans/{level}.svg")
def option_plan(
    option_id: uuid.UUID,
    level: int,
    units: Unit = "m",
    download: bool = False,
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> Response:
    o, layout, _ = _option(db, p, option_id)
    if not 0 <= level < len(layout.floors):
        raise HTTPException(404, "no such floor")
    body = plan_svg(layout, level, unit=units).encode()
    if not download:  # shown on the page: not an export
        return Response(body, media_type="image/svg+xml")
    record_download(db, p, "option.export_plan_svg", project_of(db, o), o.id, "svg", data=body)
    db.commit()
    headers = {"Content-Disposition": f'attachment; filename="archmind-{layout.id}-floor{level}.svg"'}
    return Response(body, media_type="image/svg+xml", headers=headers)


@router.get("/options/{option_id}/model.ifc")
def option_ifc(
    option_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> Response:
    o, layout, _ = _option(db, p, option_id)
    body = build(layout).to_string().encode()
    record_download(db, p, "option.export_ifc", project_of(db, o), o.id, "ifc", data=body)
    db.commit()
    headers = {"Content-Disposition": f'attachment; filename="archmind-{layout.id}.ifc"'}
    return Response(body, media_type="application/x-step", headers=headers)
