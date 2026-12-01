"""An organisation's own rate tables (ARCH-153): private, append-only, uploaded by an admin."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.design.estimate import (
    BUILT_IN_TABLES,
    COLUMNS,
    SAMPLE_TABLE,
    RateTable,
    load_rates,
    parse_rates,
    safe_text,
)
from archmind.models import OrgRateTable
from archmind.rates import to_table
from archmind.security import Principal, audit, current

router = APIRouter(prefix="/api/v1", tags=["rates"])


class RateTableIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    city: str = Field(min_length=1, max_length=100)
    currency: str = Field(
        default="INR", pattern="^INR$"
    )  # ponytail: add others with the first market outside India
    source: str = Field(min_length=3, max_length=300)
    effective_from: date
    csv: str = Field(min_length=1, max_length=20_000)

    @field_validator("name", "city", "source")
    @classmethod
    def _safe(cls, v: str) -> str:
        v = safe_text(v)
        if not v:
            raise ValueError("must not be blank")
        return v


class RateTableOut(BaseModel):
    id: str
    label: str
    status: str
    source: str
    currency: str


def _out(t: RateTable) -> RateTableOut:
    return RateTableOut(id=t.id, label=t.label or t.id, status=t.status, source=t.source, currency=t.currency)


@router.get("/rate-tables", response_model=list[RateTableOut])
def list_tables(p: Principal = Depends(current), db: Session = Depends(get_db)) -> list[RateTableOut]:
    rows = db.scalars(
        select(OrgRateTable).where(OrgRateTable.org_id == p.org_id).order_by(OrgRateTable.created_at.desc())
    )
    return [*(_out(load_rates(t)) for t in BUILT_IN_TABLES), *(_out(to_table(t)) for t in rows)]


@router.get("/rate-tables/template.csv")
def template(p: Principal = Depends(current)) -> Response:
    """Every item to price, with the rate left blank so sample prices cannot be uploaded by mistake."""
    rows = [f"{r.item_id},{r.description},{r.unit}," for r in load_rates(SAMPLE_TABLE).rates]
    return Response(
        "\n".join([",".join(COLUMNS), *rows]) + "\n",
        media_type="text/csv",
        headers={"content-disposition": 'attachment; filename="archmind-rates-template.csv"'},
    )


@router.post("/rate-tables", response_model=RateTableOut, status_code=201)
def upload_table(
    body: RateTableIn, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> RateTableOut:
    p.require("manage_rates")
    try:
        rates = parse_rates(body.csv, body.currency)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    t = OrgRateTable(
        org_id=p.org_id,
        name=body.name,
        city=body.city,
        currency=body.currency,
        source=body.source,
        effective_from=body.effective_from,
        rates=[r.model_dump() for r in rates],
        created_by=p.user.id,
    )
    db.add(t)
    db.flush()
    audit(db, "rate_table.create", p.org_id, p.user.id, str(t.id))  # no prices in the audit log
    db.commit()
    return _out(to_table(t))
