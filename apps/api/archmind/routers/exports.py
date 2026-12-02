"""Project exports (ARCH-88)."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.exports.project_json import render_export
from archmind.routers.projects import _project
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["exports"])


@router.get("/projects/{project_id}/export.json")
def export_json(
    project_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> Response:
    pr = _project(db, p, project_id)
    body = render_export(db, pr)
    headers = {"Content-Disposition": f'attachment; filename="archmind-project-{pr.id}.json"'}
    return Response(body, media_type="application/json", headers=headers)
