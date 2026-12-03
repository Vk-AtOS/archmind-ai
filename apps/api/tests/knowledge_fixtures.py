"""Synthetic knowledge cards for tests (no real source text)."""

FILLER = " ".join(["Each statement is short and stands alone for the reader."] * 8)


def card_text(
    id: str = "in-ka-example-setbacks",
    *,
    jurisdiction: str = "IN-KA",
    kind: str = "regulation",
    topics: str = "[setbacks, plot-size]",
    title: str = "Example setbacks for small plots",
    covers: str = "The card summarises the open space a small residential plot keeps around a house.",
    points: str = "- Front open space is given per plot size band (Table 1, p. 4).",
    extra_fm: str = "",
    drop: tuple[str, ...] = (),
    body: str | None = None,
) -> str:
    fm = {
        "id": id,
        "title": title,
        "jurisdiction": jurisdiction,
        "kind": kind,
        "publisher": "Example Authority",
        "source_title": "Example Zoning Regulations",
        "source_url": "https://example.org/zoning",
        "source_date": "2007-06-25                     # publication date",
        "retrieved": "2026-12-03",
        "licence": '"Government publication; summarised, not copied"   # source licence',
        "status": "summary-unverified",
        "source_opened": "true",
        "topics": topics,
    }
    lines = [f"{k}: {v}" for k, v in fm.items() if k not in drop]
    text = "---\n" + "\n".join(lines) + ("\n" + extra_fm if extra_fm else "") + "\n---\n\n"
    if body is not None:
        return text + body
    return (
        text
        + f"## What it covers\n{covers} {FILLER}\n\n"
        + f"## Key points\n{points}\n- Side open space depends on the plot width (Table 2, p. 5).\n"
        + f"{FILLER}\n\n"
        + "## Limits and cautions\n- Amendments after 2007 are not covered.\n"
        + "- The sheet does not say a design passes.\n\n"
        + "## Sources\n- Primary: Example Zoning Regulations, Example Authority, 2007, https://example.org/zoning\n"
    )
