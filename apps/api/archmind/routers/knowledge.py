"""Knowledge library API (ARCH-197). Any signed-in user may read it. Every item carries its source's
citation fields and status, so a passage cannot be shown without them."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.knowledge import search
from archmind.knowledge.models import KnowledgePassage, KnowledgeSource
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])
Kind = Literal["regulation", "standard", "guideline", "physics", "innovation"]
Jurisdiction = Annotated[
    str | None, Query(max_length=16, pattern=r"^[A-Za-z]{2}(-[A-Za-z0-9]{1,3})?$|^global$")
]


class SourceOut(BaseModel):
    id: str
    title: str
    jurisdiction: str
    kind: str
    publisher: str
    source_title: str
    source_url: str
    source_date: str
    retrieved: str
    licence: str
    status: str
    source_opened: bool
    topics: list[str]


class SourceItem(SourceOut):
    passage_count: int


class PassageOut(BaseModel):
    id: str
    heading: str
    body: str


class ResultOut(BaseModel):
    passage_id: str
    heading: str
    snippet: str
    body: str
    rank: float
    source: SourceOut


class SearchOut(BaseModel):
    query: str
    count: int
    results: list[ResultOut]


class SourceList(BaseModel):
    total: int
    by_jurisdiction: dict[str, int]
    by_kind: dict[str, int]
    items: list[SourceItem]


class SourceDetail(SourceOut):
    passages: list[PassageOut]


def _source(s: KnowledgeSource) -> SourceOut:
    return SourceOut(
        id=s.id,
        title=s.title,
        jurisdiction=s.jurisdiction,
        kind=s.kind,
        publisher=s.publisher,
        source_title=s.source_title,
        source_url=s.source_url,
        source_date=s.source_date,
        retrieved=s.retrieved.isoformat(),
        licence=s.licence,
        status=s.status,
        source_opened=s.source_opened,
        topics=[str(t) for t in s.topics],
    )


@router.get("/search", response_model=SearchOut)
def search_knowledge(
    q: Annotated[str, Query(min_length=1, max_length=1000)],
    jurisdiction: Jurisdiction = None,
    kind: Kind | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
    _: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> SearchOut:
    """Cited passages for a question. No match gives an empty list, never a guess."""
    hits = search(db, q, jurisdiction=jurisdiction, kind=kind, limit=limit)
    sources = {
        s.id: s
        for s in db.scalars(
            select(KnowledgeSource).where(KnowledgeSource.id.in_({h.source_id for h in hits}))
        )
    }
    return SearchOut(
        query=q,
        count=len(hits),
        results=[
            ResultOut(
                passage_id=h.passage_id,
                heading=h.heading,
                snippet=h.snippet,
                body=h.body,
                rank=h.rank,
                source=_source(sources[h.source_id]),
            )
            for h in hits
        ],
    )


@router.get("/sources", response_model=SourceList)
def list_sources(
    jurisdiction: Jurisdiction = None,
    kind: Kind | None = None,
    _: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> SourceList:
    """Cards, optionally filtered (exact jurisdiction). Counts are over all cards, for the filters."""
    counts = func.count(KnowledgePassage.id)
    stmt = (
        select(KnowledgeSource, counts)
        .join(KnowledgePassage, isouter=True)
        .group_by(KnowledgeSource.id)
        .order_by(KnowledgeSource.jurisdiction, KnowledgeSource.title)
    )
    if jurisdiction:
        stmt = stmt.where(
            KnowledgeSource.jurisdiction
            == (jurisdiction if jurisdiction == "global" else jurisdiction.upper())
        )
    if kind:
        stmt = stmt.where(KnowledgeSource.kind == kind)
    items = [SourceItem(**_source(s).model_dump(), passage_count=n) for s, n in db.execute(stmt).all()]

    def tally(col: object) -> dict[str, int]:
        return {k: n for k, n in db.execute(select(col, func.count()).group_by(col).order_by(col)).all()}  # type: ignore[call-overload]

    return SourceList(
        total=len(items),
        by_jurisdiction=tally(KnowledgeSource.jurisdiction),
        by_kind=tally(KnowledgeSource.kind),
        items=items,
    )


@router.get("/sources/{source_id}", response_model=SourceDetail)
def get_source(
    source_id: Annotated[str, Path(max_length=120, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")],
    _: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> SourceDetail:
    s = db.get(KnowledgeSource, source_id)
    if s is None:
        raise HTTPException(404, "no such source")
    passages = db.scalars(
        select(KnowledgePassage).where(KnowledgePassage.source_id == s.id).order_by(KnowledgePassage.ordinal)
    )
    return SourceDetail(
        **_source(s).model_dump(),
        passages=[PassageOut(id=p.id, heading=p.heading, body=p.body) for p in passages],
    )
