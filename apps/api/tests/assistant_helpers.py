"""Shared set-up for the assistant tests (ARCH-201)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from archmind.assistant.tools import ToolContext, external_sides
from archmind.db import session_factory
from archmind.design.brief import DesignBrief
from archmind.design.layout import LayoutOption
from archmind.models import Brief, DesignOption
from archmind.rates import option_rates
from tests.test_api import BRIEF
from tests.test_project_data import NAME

REPO = Path(__file__).resolve().parents[3]


def project(a: TestClient) -> tuple[str, list[str]]:
    pr = a.post("/api/v1/projects", json={"name": NAME, "location": "Somewhere"}).json()
    b = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()
    return pr["id"], [o["id"] for o in b["options"]]


@contextmanager
def context(option_id: str) -> Iterator[ToolContext]:
    with session_factory()() as db:
        o = db.get(DesignOption, uuid.UUID(option_id))
        assert o is not None
        b = db.get(Brief, o.brief_id)
        assert b is not None
        parent = db.get(DesignOption, o.parent_option_id) if o.parent_option_id else None
        yield ToolContext(
            db=db,
            option=o,
            layout=LayoutOption.model_validate(o.layout),
            brief=DesignBrief.model_validate(b.data),
            rates=option_rates(db, o),
            parent=parent,
        )


def rid(ctx: ToolContext, name: str) -> str:
    return next(r.id for _, r in ctx.rooms() if r.name == name)


def living_outside(ctx: ToolContext) -> str:
    """A side of the living room that is on the outside of the house."""
    f, r = next((f, r) for f, r in ctx.rooms() if r.name == "Living")
    return external_sides(f, r)[0]
