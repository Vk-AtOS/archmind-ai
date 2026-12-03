"""Knowledge library against Postgres (ARCH-197): ingest, search, API."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from archmind.db import session_factory
from archmind.knowledge import search
from archmind.knowledge.ingest import ingest, load_cards
from archmind.knowledge.models import KnowledgePassage, KnowledgeSource
from tests.knowledge_fixtures import card_text
from tests.test_api import org_admin

SETBACKS = card_text()
DAYLIGHT = card_text(
    "in-daylight-openings",
    jurisdiction="IN",
    kind="standard",
    topics="[daylight, windows]",
    title="Window area for daylight",
    covers="Daylight comes from window area compared with floor area.",
    points=(
        "- A minimum window to floor ratio is given for habitable rooms (Clause 3, p. 2).\n"
        "- Setbacks matter little here."
    ),
)
THERMAL = card_text(
    "global-thermal-comfort",
    jurisdiction="global",
    kind="physics",
    topics="[thermal-comfort]",
    title="Thermal comfort basics",
    covers="Warmth of a room depends on air temperature and radiant heat.",
    points="- Heat moves by conduction, convection and radiation (section 2).",
)


def write(root: Path, **cards: str) -> None:
    root.mkdir(exist_ok=True)
    for name in list(root.glob("*.md")):
        name.unlink()
    for cid, text in cards.items():
        (root / f"{cid}.md").write_text(text)


def run(db: Session, root: Path):  # type: ignore[no-untyped-def]
    loaded = load_cards(root)
    assert not loaded.errors, loaded.errors
    r = ingest(db, loaded.cards)
    db.commit()
    return r


@pytest.fixture()
def db(database: None) -> Iterator[Session]:
    with session_factory()() as s:
        ingest(s, [])
        s.commit()
        yield s
        s.rollback()
        ingest(s, [])
        s.commit()


@pytest.fixture()
def library(db: Session, tmp_path: Path) -> Session:
    write(
        tmp_path,
        **{
            "in-ka-example-setbacks": SETBACKS,
            "in-daylight-openings": DAYLIGHT,
            "global-thermal-comfort": THERMAL,
        },
    )
    run(db, tmp_path)
    return db


def test_ingest_is_idempotent_and_removes_deleted_cards(db: Session, tmp_path: Path) -> None:
    write(tmp_path, **{"in-ka-example-setbacks": SETBACKS, "in-daylight-openings": DAYLIGHT})
    r = run(db, tmp_path)
    assert (r.added, r.updated, r.unchanged, r.removed) == (2, 0, 0, 0)
    assert db.scalar(select(func.count()).select_from(KnowledgePassage)) == 8
    stamp = db.scalar(
        select(KnowledgeSource.ingested_at).where(KnowledgeSource.id == "in-ka-example-setbacks")
    )
    r = run(db, tmp_path)
    assert (r.added, r.updated, r.unchanged, r.removed) == (0, 0, 2, 0)
    db.expire_all()
    assert stamp == db.scalar(
        select(KnowledgeSource.ingested_at).where(KnowledgeSource.id == "in-ka-example-setbacks")
    )
    # An edited card is updated in place, with new passages.
    write(
        tmp_path,
        **{
            "in-ka-example-setbacks": SETBACKS.replace("Table 2, p. 5", "Table 9, p. 7"),
            "in-daylight-openings": DAYLIGHT,
        },
    )
    assert run(db, tmp_path).updated == 1
    body = db.scalar(select(KnowledgePassage.body).where(KnowledgePassage.id == "in-ka-example-setbacks:2"))
    assert body is not None and "Table 9" in body
    # A removed card goes, and its passages with it.
    write(tmp_path, **{"in-daylight-openings": DAYLIGHT})
    assert run(db, tmp_path).removed == 1
    db.expire_all()
    assert db.get(KnowledgeSource, "in-ka-example-setbacks") is None
    assert db.scalar(select(func.count()).select_from(KnowledgePassage)) == 4


def test_exact_topic_passage_ranks_first_and_hit_carries_citation(library: Session) -> None:
    hits = search(library, "setbacks")
    assert hits and hits[0].source_id == "in-ka-example-setbacks"
    assert {h.source_id for h in hits} == {"in-ka-example-setbacks", "in-daylight-openings"}
    h = hits[0]
    assert (h.publisher, h.source_url, h.licence, h.status, h.source_opened, h.source_date) == (
        "Example Authority",
        "https://example.org/zoning",
        "Government publication; summarised, not copied",
        "summary-unverified",
        True,
        "2007-06-25",
    )
    assert h.passage_id.startswith("in-ka-example-setbacks:") and h.body and h.snippet and h.rank > 0
    assert search(library, "setback")[0].source_id == "in-ka-example-setbacks"  # stemming: plural/singular


def test_filters_and_jurisdiction_fallback(library: Session) -> None:
    assert {h.source_id for h in search(library, "setbacks", kind="standard")} == {"in-daylight-openings"}
    assert search(library, "setbacks", kind="physics") == []
    # IN-KA also returns IN and global cards, most specific first.
    got = [h.jurisdiction for h in search(library, "statement", jurisdiction="IN-KA", limit=20)]
    assert got == sorted(got, key=["IN-KA", "IN", "global"].index) and set(got) == {"IN-KA", "IN", "global"}
    assert {h.jurisdiction for h in search(library, "statement", jurisdiction="IN", limit=20)} == {
        "IN",
        "global",
    }
    assert {h.jurisdiction for h in search(library, "statement", jurisdiction="global", limit=20)} == {
        "global"
    }
    assert {h.jurisdiction for h in search(library, "statement", jurisdiction="in-ka", limit=20)} == {
        "IN-KA",
        "IN",
        "global",
    }
    assert search(library, "statement", jurisdiction="US", limit=20)[0].jurisdiction == "global"
    assert len(search(library, "statement", limit=2)) == 2


@pytest.mark.parametrize(
    "q",
    [
        '"',
        "'",
        "setbacks &",
        "| ! ( )",
        "setbacks:*",
        "'; DROP TABLE knowledge_sources; --",
        "-setbacks",
        "a" * 100_000,
        "\x00setbacks",
        "\\",
        "<->",
        "word " * 5000,
    ],
)
def test_hostile_query_text_never_breaks_search(library: Session, q: str) -> None:
    assert isinstance(search(library, q), list)
    assert library.scalar(select(func.count()).select_from(KnowledgeSource)) == 3


def test_operators_are_text_not_syntax(library: Session) -> None:
    assert [h.source_id for h in search(library, "setbacks -daylight", kind="standard")] == []
    assert search(library, '"open space" or thermal')  # websearch syntax is allowed and safe


@pytest.mark.parametrize(
    "q", ["", "   ", "the of and", "xyzzyplugh", "quantum chromodynamics", "setbacks xyzzyplugh"]
)
def test_nothing_found_returns_empty_list(library: Session, q: str) -> None:
    assert search(library, q) == []


def test_zero_or_negative_limit_returns_nothing(library: Session) -> None:
    assert search(library, "setbacks", limit=0) == []


def test_api_requires_sign_in(client: TestClient) -> None:
    for path in ("/search?q=x", "/sources", "/sources/in-ka-example-setbacks"):
        assert client.get("/api/v1/knowledge" + path).status_code == 401


def test_api_search_sources_and_card(library: Session, client: TestClient) -> None:
    admin, _ = org_admin(client)
    viewer_resp = admin.get("/api/v1/knowledge/search", params={"q": "setbacks", "jurisdiction": "IN-KA"})
    assert viewer_resp.status_code == 200, viewer_resp.text
    body = viewer_resp.json()
    assert body["count"] == len(body["results"]) >= 1
    first = body["results"][0]
    assert first["source"]["status"] == "summary-unverified"
    for k in (
        "id",
        "title",
        "publisher",
        "source_url",
        "source_date",
        "licence",
        "source_opened",
        "jurisdiction",
        "kind",
    ):
        assert k in first["source"]
    assert first["body"] and first["heading"] and first["snippet"]
    empty = admin.get("/api/v1/knowledge/search", params={"q": "xyzzyplugh"}).json()
    assert empty == {"query": "xyzzyplugh", "count": 0, "results": []}
    assert admin.get("/api/v1/knowledge/search", params={"q": "x", "kind": "blog"}).status_code == 422
    assert admin.get("/api/v1/knowledge/search", params={"q": "x", "jurisdiction": "a b"}).status_code == 422
    assert admin.get("/api/v1/knowledge/search").status_code == 422
    assert admin.get("/api/v1/knowledge/search", params={"q": "'\"&|"}).status_code == 200

    lst = admin.get("/api/v1/knowledge/sources").json()
    assert lst["total"] == 3 and lst["by_kind"] == {"physics": 1, "regulation": 1, "standard": 1}
    assert lst["by_jurisdiction"] == {"IN": 1, "IN-KA": 1, "global": 1}
    assert all(i["passage_count"] == 4 and i["status"] == "summary-unverified" for i in lst["items"])
    assert admin.get("/api/v1/knowledge/sources", params={"kind": "standard"}).json()["total"] == 1
    assert admin.get("/api/v1/knowledge/sources", params={"jurisdiction": "in"}).json()["total"] == 1

    card = admin.get("/api/v1/knowledge/sources/in-ka-example-setbacks").json()
    assert [p["heading"] for p in card["passages"]] == [
        "What it covers",
        "Key points",
        "Limits and cautions",
        "Sources",
    ]
    assert card["source_url"] and card["licence"]
    assert admin.get("/api/v1/knowledge/sources/nope").status_code == 404
    assert admin.get("/api/v1/knowledge/sources/Bad_Id").status_code == 422
