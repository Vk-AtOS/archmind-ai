"""Search the knowledge library (ARCH-197). Returns cited passages; never a guess.

User text goes through websearch_to_tsquery, which accepts any string (quotes, operators, stray
punctuation) without a syntax error. All words must match (AND); a question that matches nothing
returns an empty list rather than the nearest passage."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from archmind.knowledge.ingest import CONFIG

MAX_QUERY_CHARS = 300
MAX_LIMIT = 50


@dataclass(frozen=True)
class Hit:
    passage_id: str
    heading: str
    snippet: str
    body: str
    rank: float
    source_id: str
    title: str
    jurisdiction: str
    kind: str
    publisher: str
    source_url: str
    source_date: str
    licence: str
    status: str
    source_opened: bool


def jurisdiction_chain(jurisdiction: str) -> list[str]:
    """Most specific first: IN-KA -> [IN-KA, IN, global]. `global` -> [global]."""
    j = jurisdiction.strip()
    j = j if j.lower() == "global" else j.upper()
    if j.lower() == "global":
        return ["global"]
    chain = [j]
    if "-" in j:
        chain.append(j.split("-", 1)[0])
    return [*chain, "global"]


def clean_query(query: str) -> str:
    # NUL cannot be sent to Postgres; very long input is cut, not rejected.
    return " ".join(query.replace("\x00", " ").split())[:MAX_QUERY_CHARS]


_SQL_TEXT = text(
    f"""
WITH q AS (SELECT websearch_to_tsquery('{CONFIG}', :q) AS tsq),
hits AS (
  SELECT p.id, p.heading, p.body, p.source_id,
         ts_rank_cd(p.tsv, q.tsq)::float8 AS rank,
         COALESCE(array_position(CAST(:chain AS text[]), s.jurisdiction), 0) AS spec
  FROM knowledge_passages p
  JOIN knowledge_sources s ON s.id = p.source_id, q
  WHERE p.tsv @@ q.tsq
    AND (CAST(:chain AS text[]) IS NULL OR s.jurisdiction = ANY(CAST(:chain AS text[])))
    AND (CAST(:kind AS text) IS NULL OR s.kind = :kind)
  ORDER BY spec, rank DESC, p.id
  LIMIT :limit
)
SELECT h.id, h.heading,
       ts_headline('{CONFIG}', h.body, q.tsq,
                   'MaxWords=40, MinWords=15, ShortWord=2, StartSel="", StopSel=""') AS snippet,
       h.body, h.rank, s.id, s.title, s.jurisdiction, s.kind, s.publisher, s.source_url, s.source_date,
       s.licence, s.status, s.source_opened
FROM hits h JOIN knowledge_sources s ON s.id = h.source_id, q
ORDER BY h.spec, h.rank DESC, h.id
"""
)


def search(
    db: Session,
    query: str,
    *,
    jurisdiction: str | None = None,
    kind: str | None = None,
    limit: int = 5,
) -> list[Hit]:
    """Cited passages matching query, best first. A jurisdiction filter of IN-KA also returns IN and
    global cards, the more specific first (then by rank). Empty list when nothing matches."""
    q = clean_query(query)
    if not q or limit < 1:
        return []
    chain = jurisdiction_chain(jurisdiction) if jurisdiction else None
    rows = db.execute(
        _SQL_TEXT,
        {"q": q, "chain": chain, "kind": kind or None, "limit": min(limit, MAX_LIMIT)},
    ).all()
    return [
        Hit(
            passage_id=r[0],
            heading=r[1],
            snippet=r[2],
            body=r[3],
            rank=float(r[4]),
            source_id=r[5],
            title=r[6],
            jurisdiction=r[7],
            kind=r[8],
            publisher=r[9],
            source_url=r[10],
            source_date=r[11],
            licence=r[12],
            status=r[13],
            source_opened=r[14],
        )
        for r in rows
    ]
