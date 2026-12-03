"""apply(): save an edit as a revision, and read revision chains (ARCH-200). Uses the database."""

import uuid
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from archmind.briefs import NoLayout, create_brief_revision
from archmind.design.brief import DesignBrief
from archmind.design.edits.brief_edit import changed_brief
from archmind.design.edits.engine import EditPreview, preview
from archmind.design.edits.ops import ChangeBrief, EditOp, EditRefused, MoveWall, ResizeRoom
from archmind.design.layout import LayoutOption
from archmind.design.rules import load_pack
from archmind.events import record
from archmind.models import Brief, DesignOption, Project
from archmind.rates import option_rates
from archmind.security import Principal, audit


class AppliedOption(BaseModel):
    id: uuid.UUID
    label: str
    parent_option_id: uuid.UUID | None


class ApplyResult(BaseModel):
    kind: Literal["revision", "regeneration"]
    options: list[AppliedOption]  # one revision, or the options generated for the new brief
    brief_id: uuid.UUID  # the brief the new options belong to (the old one for a revision)
    preview: EditPreview | None = None  # revision only; a regeneration's options are read from their routes


def _chain(db: Session, o: DesignOption) -> list[DesignOption]:
    """Root first, ending with `o`."""
    out = [o]
    seen = {o.id}
    while out[0].parent_option_id is not None:
        parent = db.get(DesignOption, out[0].parent_option_id)
        if parent is None or parent.id in seen:  # cannot happen with the FK; never loop on bad data
            break
        seen.add(parent.id)
        out.insert(0, parent)
    return out


class Revisions(BaseModel):
    option: "RevisionOut"
    chain: list["RevisionOut"]  # root first, ending with this option
    children: list["RevisionOut"]


class RevisionOut(BaseModel):
    id: uuid.UUID
    label: str
    revision: int  # 1 for a generated option, 2 for its first edit, and so on
    root_label: str
    parent_option_id: uuid.UUID | None
    edit: dict[str, object] | None
    created_by: uuid.UUID | None
    created_at: str


def _out(o: DesignOption, revision: int, root: str) -> RevisionOut:
    return RevisionOut(
        id=o.id,
        label=o.label,
        revision=revision,
        root_label=root,
        parent_option_id=o.parent_option_id,
        edit=o.edit,
        created_by=o.created_by,
        created_at=o.created_at.isoformat(),
    )


def revisions(db: Session, o: DesignOption) -> Revisions:
    chain = _chain(db, o)
    root = chain[0].label
    outs = [_out(x, i + 1, root) for i, x in enumerate(chain)]
    kids = db.scalars(
        select(DesignOption)
        .where(DesignOption.parent_option_id == o.id, DesignOption.org_id == o.org_id)
        .order_by(DesignOption.created_at, DesignOption.id)
    )
    return Revisions(option=outs[-1], chain=outs, children=[_out(k, len(chain) + 1, root) for k in kids])


def apply(db: Session, p: Principal, option: DesignOption, op: EditOp) -> ApplyResult:
    """Save an edit. A move or resize adds one DesignOption whose parent is `option`; `option` and its
    saved interior are not touched. change_brief adds a new Brief and new options through the same code
    as POST /projects/{id}/briefs. Raises EditRefused. Audits and records usage; the caller commits.
    The caller must already have checked that `p` may see `option` and may create briefs."""
    brief_row = db.get(Brief, option.brief_id)
    assert brief_row is not None
    pr = db.get(Project, brief_row.project_id)
    assert pr is not None
    brief = DesignBrief.model_validate(brief_row.data)
    if isinstance(op, ChangeBrief):
        new_brief = changed_brief(brief, op)
        try:
            b, rows = create_brief_revision(db, p, pr, new_brief)
        except NoLayout as e:
            raise EditRefused(
                "no_layout", "No layout fits that brief; enlarge the plot or reduce the rooms."
            ) from e
        for o, _ in rows:  # the edit that made them, for the record; there is no parent layout
            o.edit = op.model_dump(mode="json")
            o.created_by = p.user.id
        audit(db, "option.edit", p.org_id, p.user.id, str(option.id), op=op.op, brief=str(b.id))
        return ApplyResult(
            kind="regeneration",
            options=[AppliedOption(id=o.id, label=o.label, parent_option_id=None) for o, _ in rows],
            brief_id=b.id,
        )
    assert isinstance(op, MoveWall | ResizeRoom)
    pack = load_pack(brief.rule_pack)
    layout = LayoutOption.model_validate(option.layout)
    pv = preview(layout, brief, pack, op, option_rates(db, option))
    assert pv.layout is not None
    chain = _chain(db, option)
    label = f"{chain[0].label} r{len(chain) + 1}"
    new = pv.layout.model_copy(update={"id": label})
    row = DesignOption(
        org_id=option.org_id,
        brief_id=option.brief_id,
        label=label,
        layout=new.model_dump(mode="json"),
        score=new.score.total if new.score else 0.0,
        generator_version=new.generator_version,
        parent_option_id=option.id,
        edit=op.model_dump(mode="json"),
        created_by=p.user.id,
    )
    db.add(row)
    db.flush()
    audit(db, "option.edit", p.org_id, p.user.id, str(row.id), op=op.op, parent=str(option.id))
    record(db, p, "option_edited", pr.id)
    pv = pv.model_copy(update={"layout": new})
    return ApplyResult(
        kind="revision",
        options=[AppliedOption(id=row.id, label=label, parent_option_id=option.id)],
        brief_id=option.brief_id,
        preview=pv,
    )
