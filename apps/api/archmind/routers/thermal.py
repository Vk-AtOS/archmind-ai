"""Indicative indoor temperature of an option (ARCH-199). Read-only, deterministic, no AI model."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.design.thermal import DEFAULT_FRONT_FACES, ThermalResult, assess
from archmind.design.thermal.data import ROOF_OPTIONS
from archmind.routers.projects import _option
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["thermal"])
RoofOption = Literal["roof_rcc_bare", "roof_rcc_insulated", "roof_rcc_cool"]
assert set(RoofOption.__args__) == set(ROOF_OPTIONS)  # type: ignore[attr-defined]


@router.get("/options/{option_id}/thermal", response_model=ThermalResult)
def get_thermal(
    option_id: uuid.UUID,
    front_faces: Literal["N", "E", "S", "W"] | None = None,
    roof: RoofOption = "roof_rcc_bare",
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> ThermalResult:
    """Same access rule as the option detail: the option must belong to the caller's organisation, any role.
    Without `front_faces` the model assumes the front faces south and says so in the result."""
    _, layout, brief = _option(db, p, option_id)
    return assess(
        layout,
        brief,
        front_faces or DEFAULT_FRONT_FACES,
        roof=roof,
        orientation_given=front_faces is not None,
    )
