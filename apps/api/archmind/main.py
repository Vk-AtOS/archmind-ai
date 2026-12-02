from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse

from archmind import __version__
from archmind.config import settings
from archmind.obs import RequestContextMiddleware, configure_logging, metrics, metrics_authorised
from archmind.routers import auth, costs, demo, exports, interiors, pilot, projects, rates, ratings

configure_logging(settings.log_level)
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


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__, "env": settings.env}


@app.get("/metrics", include_in_schema=False)
def metrics_endpoint(authorization: str | None = Header(default=None)) -> PlainTextResponse:
    # 404 when no token is configured, so the endpoint does not advertise itself; 401 on a wrong token.
    if not settings.metrics_token:
        raise HTTPException(404)
    if not metrics_authorised(authorization, settings.metrics_token):
        raise HTTPException(401, "metrics token required")
    return PlainTextResponse(metrics.render())
