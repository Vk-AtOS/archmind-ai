from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.demo import is_demo_org
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["demo"])


@router.get("/demo")
def demo_status(p: Principal = Depends(current), db: Session = Depends(get_db)) -> dict[str, bool]:
    """Whether the signed-in organisation is the seeded demo one; the web app shows its guide only then."""
    return {"demo": is_demo_org(db, p.org_id)}
