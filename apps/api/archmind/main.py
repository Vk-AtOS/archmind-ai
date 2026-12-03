import logging

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from archmind import __version__
from archmind.config import settings
from archmind.db import get_db
from archmind.obs import RequestContextMiddleware, configure_logging, metrics, metrics_authorised
from archmind.routers import (
    assistant,
    auth,
    costs,
    demo,
    edits,
    exports,
    interiors,
    knowledge,
    pilot,
    projects,
    rates,
    ratings,
    thermal,
)

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title="ArchMind API", version=__version__)
app.add_middleware(RequestContextMiddleware)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(costs.router)
app.include_router(demo.router)
app.include_router(ratings.router)
app.include_router(rates.router)
app.include_router(interiors.router)
app.include_router(pilot.router)
app.include_router(exports.router)
app.include_router(edits.router)
app.include_router(knowledge.router)
app.include_router(thermal.router)
app.include_router(assistant.router)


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


@app.get("/metrics", include_in_schema=False)
def metrics_endpoint(authorization: str | None = Header(default=None)) -> PlainTextResponse:
    # 404 when no token is configured, so the endpoint does not advertise itself; 401 on a wrong token.
    if not settings.metrics_token:
        raise HTTPException(404)
    if not metrics_authorised(authorization, settings.metrics_token):
        raise HTTPException(401, "metrics token required")
    return PlainTextResponse(metrics.render())
