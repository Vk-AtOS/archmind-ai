"""The built-in assistant (ARCH-201): what it understands, what it asks, and what it never says."""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archmind.assistant.providers.base import Turn
from archmind.assistant.providers.mock import FALLBACK, MockProvider
from archmind.assistant.tools import ToolContext
from archmind.db import session_factory
from archmind.knowledge.ingest import ingest, load_cards
from tests.assistant_helpers import REPO, context, project, rid
from tests.test_api import org_admin

M = MockProvider()


@pytest.fixture()
def ctx(client: TestClient) -> Iterator[ToolContext]:
    a, _ = org_admin(client)
    _, oids = project(a)
    with context(oids[0]) as c:
        yield c


def move(c: ToolContext, room: str, side: str, mm: float) -> dict[str, object]:
    return {"op": "move_wall", "room_id": rid(c, room), "floor": None, "side": side, "distance_mm": mm}


def op_of(c: ToolContext, text: str, history: list[Turn] | None = None) -> dict[str, object] | None:
    r = M.reply(c, text, history or [])
    return r.proposal.op.model_dump(mode="json") if r.proposal and r.proposal.op else None


MOVES = [
    ("extend the right wall of the living room by 1 mm", ("Living", "right", 1)),
    ("Extend the Right Wall of the LIVING ROOM by 1 MM", ("Living", "right", 1)),
    ("extend the right wall of the living room by 1mm", ("Living", "right", 1)),
    ("extend the right wall of the living room by 1 millimetre", ("Living", "right", 1)),
    ("extend the right wall of the living room by 1 cm", ("Living", "right", 10)),
    ("extend the right wall of the living room by 0.5 m", ("Living", "right", 500)),
    ("extend the right wall of the living room by 2 feet", ("Living", "right", 609.6)),
    ("extend the right wall of the living room by 3 inches", ("Living", "right", 76.2)),
    ("extend the right wall of the living room by 5 ft 3 in", ("Living", "right", 1600.2)),
    ("extend the right wall of the living room by 2 in", ("Living", "right", 50.8)),
    ("move the left wall of the kitchen out by 5 cm", ("Kitchen", "left", 50)),
    ("move the left wall of the kitchen outwards 5 cm", ("Kitchen", "left", 50)),
    ("move the left wall of the kitchen in by 5 cm", ("Kitchen", "left", -50)),
    ("push the rear wall of bedroom 1 in by 2 in", ("Bedroom 1", "rear", -50.8)),
    ("push the back wall of the dining room out by 1 ft", ("Dining", "rear", 304.8)),
    ("shrink the front wall of the living room by 10 cm", ("Living", "front", -100)),
    ("pull in the left wall of the kitchen by 3 cm", ("Kitchen", "left", -30)),
    ("move the right wall of master by 0.5 m outwards", ("Bedroom 1", "right", 500)),
    ("push the wall on the left of the kitchen out by 2 cm", ("Kitchen", "left", 20)),
    ("shift the right wall of bedroom 2 out by 7 mm", ("Bedroom 2", "right", 7)),
    ("extend the right wall of the first bedroom by 4 mm", ("Bedroom 1", "right", 4)),
    (
        "what does extending the right wall of the living room by 1 mm do to the temperature",
        ("Living", "right", 1),
    ),
]


@pytest.mark.parametrize(("text", "want"), MOVES)
def test_move_phrasings(ctx: ToolContext, text: str, want: tuple[str, str, float]) -> None:
    got = op_of(ctx, text)
    assert got == move(ctx, want[0], want[1], want[2]), text


RESIZES = [
    ("make the kitchen 30 cm wider", "Kitchen", "width", 300),
    ("make the living room 2 cm deeper", "Living", "depth", 20),
    ("make the living room 50 mm longer", "Living", "depth", 50),
    ("make the kitchen 1 ft shorter", "Kitchen", "depth", -304.8),
    ("make bedroom 2 10 cm narrower", "Bedroom 2", "width", -100),
    ("make the dining room 1 inch wider", "Dining", "width", 25.4),
]


@pytest.mark.parametrize(("text", "room", "dim", "delta"), RESIZES)
def test_resize_relative(ctx: ToolContext, text: str, room: str, dim: str, delta: float) -> None:
    got = op_of(ctx, text)
    f, r = next((f, r) for f, r in ctx.rooms() if r.name == room)
    c = f.clear(r.rect)
    now = (c.w if dim == "width" else c.d) * 1000
    assert (
        got is not None and got["op"] == "resize_room" and got["room_id"] == r.id and got["dimension"] == dim
    )
    assert got["size_mm"] == pytest.approx(now + delta, abs=0.06), text


def test_resize_absolute(ctx: ToolContext) -> None:
    got = op_of(ctx, "make the living room 4 m wide")
    assert (
        got is not None
        and got["op"] == "resize_room"
        and got["size_mm"] == 4000
        and got["dimension"] == "width"
    )


@pytest.mark.parametrize(
    ("text", "field", "value"),
    [
        ("add a bedroom", "bedrooms", 4),
        ("Add another bedroom please", "bedrooms", 4),
        ("remove a bedroom", "bedrooms", 2),
        ("delete a bedroom", "bedrooms", 2),
        ("add 2 bedrooms", "bedrooms", 5),
        ("i want 4 bedrooms", "bedrooms", 4),
        ("make it 1 floor", "floors", 1),
        ("make it one floor", "floors", 1),
    ],
)
def test_brief_phrasings(ctx: ToolContext, text: str, field: str, value: int) -> None:
    got = op_of(ctx, text)
    assert got is not None and got["op"] == "change_brief" and got[field] == value, text


ASKS = [
    ("extend the right wall of the bedroom by 1 mm", "Which bedroom"),
    ("move the right wall of the living room by 1 mm", "out"),
    ("extend the right wall of the living room", "By how much"),
    ("extend the wall of the living room by 1 mm", "Which wall"),
    ("extend the right wall of the study by 1 mm", "Which room"),
    ("extend the right wall of bedroom 9 by 1 mm", "There is no bedroom 9"),
    ("make the living room wider", "By how much"),
    ("pull the right wall of the living room out by 1 mm", "out (room bigger) or in"),
    ("add 9 bedrooms", "1 to 6 bedrooms"),
    ("make it 5 floors", "1 or 2 floors"),
    ("extend the right wall of the kitchen and the living room by 1 mm", "more than one room"),
]


@pytest.mark.parametrize(("text", "words"), ASKS)
def test_unclear_requests_get_a_question_not_a_guess(ctx: ToolContext, text: str, words: str) -> None:
    r = M.reply(ctx, text, [])
    assert words in r.text and r.proposal is None, (text, r.text)


def test_other_phrasings_get_the_list(ctx: ToolContext) -> None:
    for t in ("tell me a joke", "paint the walls blue", ""):
        assert M.reply(ctx, t, []).text == FALLBACK
    h = M.reply(ctx, "help", [])
    assert "built-in assistant" in h.text and "push the right wall" in h.text and h.proposal is None


def test_that_means_the_last_proposal(ctx: ToolContext) -> None:
    first = M.reply(ctx, "extend the right wall of the living room by 1 mm", [])
    hist = [Turn("user", "x"), Turn("assistant", first.text, first.proposal)]
    r = M.reply(ctx, "what does that do to the temperature?", hist)
    assert r.proposal and r.proposal.op == first.proposal.op  # type: ignore[union-attr]
    assert r.text.index("temperature") < r.text.index("Nothing is saved")
    nothing = M.reply(ctx, "what does that do to the temperature?", [])
    assert nothing.proposal is None and "annual mean indoor temperature" in nothing.text


def test_what_changed_without_a_parent(ctx: ToolContext) -> None:
    assert "not edited" in M.reply(ctx, "what changed?", []).text


def test_replies_never_claim_a_rule_is_met(ctx: ToolContext) -> None:
    bad = re.compile(r"complian|approved|\ballowed\b|\blegal\b|\bpasses\b", re.I)
    for t, _ in MOVES[:6]:
        r = M.reply(ctx, t, [])
        assert not bad.search(r.text), r.text
    for t in ("make the kitchen 3 m wider", "add a bedroom", "make it 1 floor"):
        assert not bad.search(M.reply(ctx, t, []).text)


@pytest.fixture()
def library(client: TestClient) -> Iterator[None]:
    loaded = load_cards(REPO / "knowledge")
    assert not loaded.errors
    with session_factory()() as db:
        ingest(db, loaded.cards)
        db.commit()
    yield
    with session_factory()() as db:
        ingest(db, [])
        db.commit()


@pytest.mark.usefixtures("library")
@pytest.mark.parametrize(
    "q",
    ["what is the minimum bedroom size in Bengaluru", "what do the rules say about setbacks in Bengaluru"],
)
def test_knowledge_answers_carry_citations(ctx: ToolContext, q: str) -> None:
    r = M.reply(ctx, q, [])
    assert r.citations and r.proposal is None, r.text
    for c in r.citations:
        assert c.title and c.publisher and c.source_url.startswith("http") and c.licence and c.source_date
        assert c.marker == "Summary, not checked by a professional"
    assert "not checked by a professional" in r.text


@pytest.mark.usefixtures("library")
def test_knowledge_with_no_match_says_it_does_not_know(ctx: ToolContext) -> None:
    r = M.reply(ctx, "what is the minimum zxqvbn size", [])
    assert not r.citations and "I do not know" in r.text


def test_the_mock_needs_no_network(ctx: ToolContext, monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    def no(*a: object, **k: object) -> None:
        raise AssertionError("network used")

    monkeypatch.setattr(socket.socket, "connect", no)
    assert M.reply(ctx, "extend the right wall of the living room by 1 mm", []).proposal is not None
    assert Path(__file__).exists()


def test_the_whole_house_footprint(ctx: ToolContext) -> None:
    got = op_of(ctx, "extend the front wall of the house by 1 cm")
    assert got == {"op": "move_wall", "room_id": None, "floor": 0, "side": "front", "distance_mm": 10}
    up = op_of(ctx, "extend the rear wall of the house on the first floor by 1 cm")
    assert up is not None and up["floor"] == 1
