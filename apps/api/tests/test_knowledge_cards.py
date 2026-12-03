"""Card parser and validator (ARCH-197): accepts the spec example, rejects each kind of bad card."""

from datetime import date
from pathlib import Path

import pytest

from archmind.knowledge.cards import CardError, card_errors, parse_card
from archmind.knowledge.ingest import load_cards
from tests.knowledge_fixtures import card_text


def parse(text: str, name: str = "in-ka-example-setbacks.md"):  # type: ignore[no-untyped-def]
    return parse_card(text, Path("knowledge/in") / name)


def test_spec_example_is_accepted() -> None:
    c = parse(card_text())
    assert (c.id, c.jurisdiction, c.kind, c.status) == (
        "in-ka-example-setbacks",
        "IN-KA",
        "regulation",
        "summary-unverified",
    )
    assert c.source_date == "2007-06-25" and c.retrieved == date(2026, 12, 3)
    assert c.source_opened is True and c.topics == ["setbacks", "plot-size"]
    assert c.licence == "Government publication; summarised, not copied"
    assert [s.heading for s in c.sections] == [
        "What it covers",
        "Key points",
        "Limits and cautions",
        "Sources",
    ]
    assert len(c.content_hash) == 64


def test_unknown_source_date_and_quoted_values() -> None:
    t = card_text().replace("2007-06-25                     # publication date", "unknown")
    assert parse(t).source_date == "unknown"
    t = card_text(title='"Plots: a ""quoted"" title"').replace('""', '\\"')
    assert parse(t).title == 'Plots: a "quoted" title'


def bad(text: str, message: str, name: str = "in-ka-example-setbacks.md", line: int | None = None) -> None:
    errs = card_errors(text, Path("knowledge/in") / name)
    assert errs, "expected a rejection"
    joined = "\n".join(str(e) for e in errs)
    assert message in joined, joined
    assert f"knowledge/in/{name}:" in joined  # file and line are always named
    if line is not None:
        assert any(e.line == line for e in errs), joined


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (card_text().replace("---\n", "", 1), "must start with a '---'"),
        (card_text().replace("\n---\n\n", "\n\n", 1), "not closed"),
        (card_text(drop=("licence",)), "licence: missing"),
        (card_text(kind="blog"), "'blog' is not one of"),
        (card_text(jurisdiction="india"), "jurisdiction"),
        (card_text(id="other-name"), "must equal the file name"),
        (card_text(id="Bad_Id"), "lower case letters"),
        (card_text().replace("summary-unverified", "verified"), "must be 'summary-unverified'"),
        (card_text().replace("source_opened: true", "source_opened: yes"), "ambiguous"),
        (
            card_text().replace("source_opened: true", "source_opened: maybe"),
            "source_opened: must be true or false",
        ),
        (card_text().replace("2026-12-03", "2026-13-45"), "not a real date"),
        (card_text().replace("2026-12-03", "yesterday"), "retrieved: must be an ISO date"),
        (card_text().replace("https://example.org/zoning", "ftp://x y"), "source_url"),
        (card_text(topics="[a, [b]]"), "nested"),
        (card_text(topics="[a, b"), "not closed"),
        (card_text(topics="[]"), "topics: must be"),
        (card_text(topics="[Setbacks]"), "topics: must be"),
        (card_text(extra_fm="mood: happy"), "unknown key 'mood'"),
        (card_text(extra_fm="kind: standard"), "duplicate key 'kind'"),
        (card_text(extra_fm="  nested: 1"), "indented lines"),
        (card_text(extra_fm="just some words"), "expected 'key: value'"),
        (card_text(title="Plots: a title"), "cannot contain ': '"),
        (card_text(title='"never closed'), "unterminated"),
        (card_text(title='"closed" extra'), "unexpected text after the value"),
        (card_text(title="{flow: map}"), "cannot start with"),
        (card_text().replace("## Sources", "## Refs"), "missing required section '## Sources'"),
        (
            card_text().replace("## Key points\n", "## Key points\n\n## Key points\n"),
            "appears more than once",
        ),
        (card_text(body="Text before any section.\n## What it covers\nx"), "before the first '##'"),
        (card_text(body="## What it covers\nToo short."), "words; the spec asks for 150 to 500"),
        (card_text(points="- word " * 600), "words; the spec asks for 150 to 500"),
    ],
)
def test_bad_cards_are_rejected_with_a_clear_message(text: str, message: str) -> None:
    bad(text, message)


def test_error_line_points_at_the_offending_line() -> None:
    t = card_text(kind="blog")
    line = next(i for i, ln in enumerate(t.split("\n"), 1) if ln.startswith("kind:"))
    bad(t, "kind", line=line)


def test_empty_section_is_rejected() -> None:
    t = card_text().replace("## Sources\n- Primary", "## Sources\n\n## Extra\n- Primary")
    bad(t, "section '## Sources' is empty")


def test_invalid_utf8_is_reported() -> None:
    errs = card_errors(b"---\n\xff\xfe\n---\n", Path("x.md"))
    assert errs and "UTF-8" in str(errs[0])


def test_parse_card_raises_first_error() -> None:
    with pytest.raises(CardError, match="kind"):
        parse(card_text(kind="blog"))


def test_load_cards_skips_readme_and_reports_duplicates_and_all_errors(tmp_path: Path) -> None:
    (tmp_path / "in").mkdir()
    (tmp_path / "intl").mkdir()
    (tmp_path / "README.md").write_text("not a card")
    (tmp_path / "in" / "in-ka-example-setbacks.md").write_text(card_text())
    (tmp_path / "intl" / "in-ka-example-setbacks.md").write_text(card_text())
    (tmp_path / "in" / "bad-one.md").write_text(card_text(id="bad-one", kind="blog"))
    (tmp_path / "in" / "bad-two.md").write_text(
        card_text(id="bad-two").replace("summary-unverified", "verified")
    )
    loaded = load_cards(tmp_path)
    assert len(loaded.cards) == 1
    msgs = "\n".join(str(e) for e in loaded.errors)
    assert "already used by" in msgs and "bad-one.md" in msgs and "bad-two.md" in msgs
    assert load_cards(tmp_path / "nope").errors[0].message == "not a directory"
