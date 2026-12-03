import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.demo import is_demo_org, is_sample_project
from archmind.models import Project
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["demo"])


@router.get("/demo")
def demo_status(p: Principal = Depends(current), db: Session = Depends(get_db)) -> dict[str, bool]:
    """Whether the signed-in organisation is the seeded demo one; the web app shows its guide only then."""
    return {"demo": is_demo_org(db, p.org_id)}


@router.get("/projects/{project_id}/sample")
def project_is_sample(
    project_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> dict[str, bool]:
    """Whether this is a seeded sample; the guide shows only on those, not on projects people made."""
    pr = db.get(Project, project_id)
    if pr is None or pr.org_id != p.org_id:
        raise HTTPException(404, "project not found")
    return {"sample": is_sample_project(db, p.org_id, pr.id)}
