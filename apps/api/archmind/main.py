import logging

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from archmind import __version__
from archmind.config import settings
from archmind.db import get_db
from archmind.routers import auth, costs, interiors, projects, rates, ratings

logger = logging.getLogger(__name__)

app = FastAPI(title="ArchMind API", version=__version__)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(costs.router)
app.include_router(ratings.router)
app.include_router(rates.router)
app.include_router(interiors.router)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__, "env": settings.env}


@app.get("/api/v1/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    """Readiness: a trivial query with a short timeout. Liveness (/health) never touches the database."""
    try:
        db.execute(text("SET LOCAL statement_timeout = 2000"))
        db.execute(text("SELECT 1"))
    except Exception as e:
        logger.warning("readiness check failed: %s", e)
        raise HTTPException(503, "database unavailable") from e
    return {"status": "ready"}
