"""Load knowledge cards from a directory into the database (ARCH-197).

Full-text configuration: `english`. The corpus is English prose, so stemming lets "setback" find
"setbacks" and stop words ("the", "of") do not count as matches. The cost is that a stemmed word can
match a near neighbour ("plot" / "plotting"); passages are shown whole with their source, so a reader
can see why one matched. `simple` would give exact-word matching only and miss plurals."""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import ColumnElement, delete, func, literal_column, select, text
from sqlalchemy.orm import Session

from archmind.knowledge.cards import Card, CardError, card_errors, parse_card
from archmind.knowledge.models import KnowledgePassage, KnowledgeSource

logger = logging.getLogger(__name__)
CONFIG = "english"


@dataclass(frozen=True)
class Loaded:
    cards: list[Card]
    errors: list[CardError]


@dataclass(frozen=True)
class Report:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0

    def __str__(self) -> str:
        return (
            f"knowledge: {self.added} added, {self.updated} updated, "
            f"{self.unchanged} unchanged, {self.removed} removed"
        )


def card_files(root: Path) -> list[Path]:
    """Every card under root. README.md files describe the format and are not cards."""
    return sorted(p for p in root.rglob("*.md") if p.is_file() and p.name.lower() != "readme.md")


def load_cards(root: Path) -> Loaded:
    """Parse and validate every card; collects all problems instead of stopping at the first."""
    if not root.is_dir():
        return Loaded([], [CardError(root, 0, "not a directory")])
    cards: list[Card] = []
    errors: list[CardError] = []
    seen: dict[str, Path] = {}
    for path in card_files(root):
        raw = path.read_bytes()
        found = card_errors(raw, path)
        if found:
            errors.extend(found)
            continue
        card = parse_card(raw, path)
        if card.id in seen:
            errors.append(CardError(path, 1, f"id {card.id!r} is already used by {seen[card.id]}"))
            continue
        seen[card.id] = path
        cards.append(card)
    return Loaded(cards, errors)


def _search_text(card: Card) -> str:
    return " ".join([card.title, " ".join(t.replace("-", " ") for t in card.topics)])


def _write(db: Session, card: Card, existing: KnowledgeSource | None) -> None:
    fields = {
        k: getattr(card, k)
        for k in (
            "title",
            "jurisdiction",
            "kind",
            "publisher",
            "source_title",
            "source_url",
            "source_date",
            "retrieved",
            "licence",
            "status",
            "source_opened",
            "topics",
            "content_hash",
        )
    }
    if existing is None:
        db.add(KnowledgeSource(id=card.id, **fields))
    else:
        for k, v in fields.items():
            setattr(existing, k, v)
        existing.ingested_at = func.now()
        db.execute(delete(KnowledgePassage).where(KnowledgePassage.source_id == card.id))
    db.flush()
    meta = _search_text(card)
    for i, sec in enumerate(card.sections, start=1):
        # Weights: title and topics A, heading B, body C, so an exact-topic passage ranks first.
        def part(value: str, weight: str) -> ColumnElement[Any]:
            # An untyped 'A' literal lets Postgres pick setweight(tsvector, "char").
            return func.setweight(func.to_tsvector(CONFIG, value), literal_column(f"'{weight}'"))

        tsv = part(meta, "A").op("||")(part(sec.heading, "B")).op("||")(part(sec.body, "C"))
        db.add(
            KnowledgePassage(
                id=f"{card.id}:{i}", source_id=card.id, ordinal=i, heading=sec.heading, body=sec.body, tsv=tsv
            )
        )


def ingest(db: Session, cards: list[Card]) -> Report:
    """Make the database equal to cards. A card whose hash is unchanged is not touched, a card that is
    gone is removed (its passages go with it). Does not commit."""
    have = {s.id: s for s in db.scalars(select(KnowledgeSource))}
    added = updated = unchanged = 0
    for card in cards:
        row = have.get(card.id)
        if row is not None and row.content_hash == card.content_hash:
            unchanged += 1
            continue
        _write(db, card, row)
        if row is None:
            added += 1
        else:
            updated += 1
    keep = {c.id for c in cards}
    gone = [i for i in have if i not in keep]
    if gone:
        db.execute(delete(KnowledgeSource).where(KnowledgeSource.id.in_(gone)))
    db.flush()
    return Report(added, updated, unchanged, len(gone))


def validate_dir(root: Path) -> int:
    """CLI: print every problem; return the exit code (0 when all cards are valid)."""
    loaded = load_cards(root)
    for e in loaded.errors:
        print(e)
    print(f"{len(loaded.cards)} valid card(s), {len(loaded.errors)} problem(s)")
    return 1 if loaded.errors else 0


def ingest_dir(root: Path, *, allow_empty: bool = False) -> int:
    """CLI: validate everything first, then ingest in one transaction. Returns the exit code."""
    from archmind.db import session_factory

    loaded = load_cards(root)
    if loaded.errors:
        for e in loaded.errors:
            print(e)
        print(f"nothing ingested: {len(loaded.errors)} problem(s)")
        return 1
    if not loaded.cards and not allow_empty:
        print(
            f"nothing ingested: no cards under {root} "
            "(a wrong path would delete the library; use --allow-empty)"
        )
        return 1
    with session_factory()() as db:
        db.execute(text("SELECT 1"))
        report = ingest(db, loaded.cards)
        db.commit()
    print(report)
    return 0
