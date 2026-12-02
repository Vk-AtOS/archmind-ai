"""Project exports (ARCH-88), their audit (ARCH-90), archive and deletion (ARCH-94)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from archmind.db import get_db
from archmind.exports.archive import build_archive
from archmind.exports.audit import HASH, project_of, record_download
from archmind.exports.project_json import render_export
from archmind.retention import delete_project
from archmind.routers.projects import _option, _project
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["exports"])


@router.get("/projects/{project_id}/export.json")
def export_json(
    project_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> Response:
    pr = _project(db, p, project_id)
    body = render_export(db, pr)
    record_download(db, p, "project.export_json", pr.id, pr.id, "json", data=body)
    db.commit()
    headers = {"Content-Disposition": f'attachment; filename="archmind-project-{pr.id}.json"'}
    return Response(body, media_type="application/json", headers=headers)


@router.get("/projects/{project_id}/archive.zip")
def download_archive(
    project_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> Response:
    pr = _project(db, p, project_id)  # other organisations get 404 before any role check
    p.require("manage_users")
    body = build_archive(db, pr)
    record_download(db, p, "project.export_archive", pr.id, pr.id, "zip", data=body)
    db.commit()
    headers = {"Content-Disposition": f'attachment; filename="archmind-project-{pr.id}.zip"'}
    return Response(body, media_type="application/zip", headers=headers)


class DeleteProject(BaseModel):
    confirm: str  # must equal the project's name


@router.delete("/projects/{project_id}", status_code=204)
def delete_project_data(
    project_id: uuid.UUID,
    body: DeleteProject,
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> None:
    pr = _project(db, p, project_id)
    p.require("manage_users")
    if body.confirm != pr.name:
        raise HTTPException(422, "confirmation does not match the project name")
    delete_project(db, pr, p.user.id)
    db.commit()


class ClientExport(BaseModel):
    format: Literal["csv", "report"]
    # The browser builds these files, so it reports the SHA-256 of what it produced.
    sha256: str = Field(pattern=HASH.pattern)


@router.post("/options/{option_id}/exports", status_code=204)
def record_client_export(
    option_id: uuid.UUID, body: ClientExport, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> None:
    o, _, _ = _option(db, p, option_id)
    record_download(
        db, p, f"option.export_{body.format}", project_of(db, o), o.id, body.format, digest=body.sha256
    )
    db.commit()
