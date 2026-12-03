"""Knowledge card parsing and validation (ARCH-197). The format is fixed in knowledge/README.md.

PyYAML is only a transitive dependency here (via uvicorn[standard]), so the front matter is read by
a small strict parser for exactly the subset the spec uses: plain scalars, quoted strings, booleans,
ISO dates and inline [a, b] lists. Anything else is rejected with the file and line."""

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

KINDS = ("regulation", "standard", "guideline", "physics", "innovation")
STATUS = "summary-unverified"
REQUIRED_SECTIONS = ("What it covers", "Key points", "Limits and cautions", "Sources")
MIN_WORDS, MAX_WORDS = 150, 500
FIELDS = (
    "id",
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
)

_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_JURISDICTION = re.compile(r"global|[A-Z]{2}(-[A-Z0-9]{1,3})?")
_URL = re.compile(r"https?://[^\s<>\"']+")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_PARTIAL_DATE = re.compile(r"\d{4}(-\d{2})?")
_KEY = re.compile(r"[a-z_]+")
_PLAIN_BAD_START = set("[]{}&*!|>%@`#,'\"")

Value = str | bool | date | list[str]


class CardError(ValueError):
    """A problem in one card file. Printed as `path:line: message`."""

    def __init__(self, path: Path | str, line: int, message: str) -> None:
        super().__init__(f"{path}:{line}: {message}")
        self.path, self.line, self.message = str(path), line, message


@dataclass(frozen=True)
class Section:
    heading: str
    body: str


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    jurisdiction: str
    kind: str
    publisher: str
    source_title: str
    source_url: str
    source_date: str
    retrieved: date
    licence: str
    status: str
    source_opened: bool
    topics: list[str]
    sections: list[Section]
    content_hash: str
    path: str


# ---- front matter ---------------------------------------------------------------------------------


def _quoted(text: str, quote: str) -> tuple[str, str] | None:
    """Read a quoted string at the start of text; return (value, rest after the closing quote)."""
    out: list[str] = []
    i = 1
    while i < len(text):
        c = text[i]
        if c == "\\" and quote == '"':
            if i + 1 >= len(text) or text[i + 1] not in '\\"':
                return None
            out.append(text[i + 1])
            i += 2
        elif c == quote:
            if quote == "'" and text[i + 1 : i + 2] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), text[i + 1 :]
        else:
            out.append(c)
            i += 1
    return None


def _strip_comment(rest: str) -> str | None:
    """After a value: only blanks or a `# comment` may follow. None means trailing junk."""
    rest = rest.strip()
    return "" if not rest or rest.startswith("#") else None


def _scalar(text: str) -> tuple[Value, str] | str:
    """Parse one scalar at the start of text. Returns (value, rest) or an error message."""
    text = text.lstrip()
    if not text:
        return "empty value"
    if text[0] in "\"'":
        got = _quoted(text, text[0])
        if got is None:
            return "unterminated or badly escaped quoted string"
        return got[0], got[1]
    if text[0] in _PLAIN_BAD_START:
        return f"a plain value cannot start with {text[0]!r}; put it in quotes"
    m = re.match(r"(.*?)(?:\s+#.*)?$", text)
    plain = (m.group(1) if m else text).strip()
    if ": " in plain or plain.endswith(":"):
        return "a plain value cannot contain ': '; put it in quotes"
    if plain in ("true", "false"):
        return plain == "true", ""
    if plain in ("yes", "no", "on", "off", "null", "~", "True", "False"):
        return f"{plain!r} is ambiguous; use true or false (or quote it if it is text)"
    if _DATE.fullmatch(plain):
        try:
            return date.fromisoformat(plain), ""
        except ValueError:
            return f"{plain!r} is not a real date"
    return plain, ""


def _inline_list(text: str) -> list[str] | str:
    """Parse `[a, b, "c d"]` (the whole text, comment allowed after the closing bracket)."""
    i, items = 1, []
    while True:
        while i < len(text) and text[i] == " ":
            i += 1
        if i >= len(text):
            return "list is not closed with ]"
        if text[i] == "]":
            break
        if text[i] in "\"'":
            got = _quoted(text[i:], text[i])
            if got is None:
                return "unterminated or badly escaped quoted string in list"
            value, rest = got
            i = len(text) - len(rest)
        else:
            m = re.match(r"[^,\]\[#\"']+", text[i:])
            if not m:
                return "nested or malformed list item"
            value, i = m.group(0).strip(), i + m.end()
        items.append(value)
        while i < len(text) and text[i] == " ":
            i += 1
        if i < len(text) and text[i] == ",":
            i += 1
        elif i < len(text) and text[i] != "]":
            return "expected , or ] in list"
    if _strip_comment(text[i + 1 :]) is None:
        return "unexpected text after ]"
    return items


def parse_front_matter(lines: list[str], first_line: int, path: Path | str) -> dict[str, tuple[Value, int]]:
    """Parse the lines between the two `---` markers. Returns key -> (value, line number)."""
    data: dict[str, tuple[Value, int]] = {}
    for n, raw in enumerate(lines, start=first_line):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] in " \t":
            raise CardError(path, n, "indented lines are not allowed (only flat 'key: value' lines)")
        key, sep, rest = raw.partition(":")
        if not sep or not _KEY.fullmatch(key):
            raise CardError(path, n, f"expected 'key: value', got {raw.strip()!r}")
        if key in data:
            raise CardError(path, n, f"duplicate key {key!r}")
        if key not in FIELDS:
            raise CardError(path, n, f"unknown key {key!r}")
        rest = rest.strip()
        if rest.startswith("["):
            got_list = _inline_list(rest)
            if isinstance(got_list, str):
                raise CardError(path, n, f"{key}: {got_list}")
            data[key] = (got_list, n)
            continue
        got = _scalar(rest)
        if isinstance(got, str):
            raise CardError(path, n, f"{key}: {got}")
        value, after = got
        if _strip_comment(after) is None:
            raise CardError(path, n, f"{key}: unexpected text after the value; quote the value")
        data[key] = (value, n)
    return data


# ---- whole card -----------------------------------------------------------------------------------


def _split(text: str, path: Path | str) -> tuple[list[str], int, list[str], int]:
    lines = text.split("\n")
    if lines[0].strip() != "---":
        raise CardError(path, 1, "a card must start with a '---' line (front matter)")
    for i in range(1, len(lines)):
        if lines[i].rstrip() == "---":
            return lines[1:i], 2, lines[i + 1 :], i + 2
    raise CardError(path, 1, "front matter is not closed with a '---' line")


def _sections(body: list[str], first_line: int, path: Path | str) -> list[Section]:
    sections: list[tuple[str, list[str]]] = []
    in_fence = False
    for n, line in enumerate(body, start=first_line):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else re.fullmatch(r"##\s+(\S.*?)\s*#*", line)
        if m:
            sections.append((m.group(1), []))
        elif sections:
            sections[-1][1].append(line)
        elif line.strip():
            raise CardError(path, n, "text before the first '##' section would not be searchable")
    return [Section(h, "\n".join(b).strip()) for h, b in sections]


def _word_count(text: str) -> int:
    return sum(1 for w in text.split() if any(c.isalnum() for c in w))


def parse_card(raw: bytes | str, path: Path | str) -> Card:
    """Parse and validate one card. Raises CardError (the first problem, with its line)."""
    path = Path(path)
    errors = card_errors(raw, path)
    if errors:
        raise errors[0]
    return _build(raw, path)


def card_errors(raw: bytes | str, path: Path | str) -> list[CardError]:
    """Every problem found in one card (a syntax error stops at the first)."""
    path = Path(path)
    try:
        return _check(raw, path)
    except CardError as e:
        return [e]
    except UnicodeDecodeError as e:
        return [CardError(path, 1, f"not valid UTF-8: {e}")]


def _text(raw: bytes | str) -> str:
    text = raw if isinstance(raw, str) else raw.decode("utf-8")
    return text.removeprefix("﻿").replace("\r\n", "\n").replace("\r", "\n")


def _check(raw: bytes | str, path: Path) -> list[CardError]:
    text = _text(raw)
    fm_lines, fm_start, body_lines, body_start = _split(text, path)
    fm = parse_front_matter(fm_lines, fm_start, path)
    errs: list[CardError] = []

    def bad(key: str, msg: str) -> None:
        errs.append(CardError(path, fm[key][1] if key in fm else fm_start - 1, f"{key}: {msg}"))

    for key in FIELDS:
        if key not in fm:
            bad(key, "missing")
    if errs:
        return errs

    def s(key: str) -> str:
        v = fm[key][0]
        return v if isinstance(v, str) else ""

    for key in ("id", "title", "jurisdiction", "kind", "publisher", "source_title", "source_url", "licence"):
        if not isinstance(fm[key][0], str) or not s(key).strip():
            bad(key, "must be non-empty text")
    for key in ("status", "source_date"):
        if not isinstance(fm[key][0], str | date):
            bad(key, "must be text or a date")
    for key, limit in (("title", 300), ("publisher", 300), ("source_title", 500), ("licence", 500)):
        if len(s(key)) > limit:
            bad(key, f"longer than {limit} characters")
    if not errs:
        if not _ID.fullmatch(s("id")) or len(s("id")) > 120:
            bad("id", "use lower case letters, digits and single hyphens (at most 120 characters)")
        elif s("id") != path.stem:
            bad("id", f"{s('id')!r} must equal the file name {path.stem!r}")
        if not _JURISDICTION.fullmatch(s("jurisdiction")):
            bad("jurisdiction", "use `global`, an ISO country (IN) or country-subdivision (IN-KA)")
        if s("kind") not in KINDS:
            bad("kind", f"{s('kind')!r} is not one of {', '.join(KINDS)}")
        if not _URL.fullmatch(s("source_url")) or len(s("source_url")) > 2000:
            bad("source_url", "must be one http(s) URL with no spaces")
        if s("status") != STATUS:
            bad("status", f"must be {STATUS!r} (nothing is professionally checked yet)")
    sd = fm["source_date"][0]
    if not (
        isinstance(sd, date) or (isinstance(sd, str) and (sd == "unknown" or _PARTIAL_DATE.fullmatch(sd)))
    ):
        bad("source_date", "must be an ISO date (2007-06-25, or 2007 / 2007-06) or `unknown`")
    if not isinstance(fm["retrieved"][0], date):
        bad("retrieved", "must be an ISO date such as 2026-12-03")
    if not isinstance(fm["source_opened"][0], bool):
        bad("source_opened", "must be true or false")
    topics = fm["topics"][0]
    if not (isinstance(topics, list) and 1 <= len(topics) <= 20 and all(_ID.fullmatch(t) for t in topics)):
        bad("topics", "must be a [list, of, hyphenated-words] with 1 to 20 items")
    elif len(set(topics)) != len(topics):
        bad("topics", "has a repeated topic")

    sections = _sections(body_lines, body_start, path)
    headings = [x.heading for x in sections]
    for need in REQUIRED_SECTIONS:
        if need not in headings:
            errs.append(CardError(path, body_start, f"missing required section '## {need}'"))
    for h in {h for h in headings if headings.count(h) > 1}:
        errs.append(CardError(path, body_start, f"section '## {h}' appears more than once"))
    for sec in sections:
        if not sec.body:
            errs.append(CardError(path, body_start, f"section '## {sec.heading}' is empty"))
        elif len(sec.heading) > 200:
            errs.append(CardError(path, body_start, "section heading longer than 200 characters"))
    words = _word_count("\n".join(body_lines))
    if not MIN_WORDS <= words <= MAX_WORDS:
        errs.append(
            CardError(
                path, body_start, f"body has {words} words; the spec asks for {MIN_WORDS} to {MAX_WORDS}"
            )
        )
    return errs


def _build(raw: bytes | str, path: Path) -> Card:
    text = _text(raw)
    fm_lines, fm_start, body_lines, body_start = _split(text, path)
    fm = {k: v for k, (v, _) in parse_front_matter(fm_lines, fm_start, path).items()}
    sd = fm["source_date"]
    assert isinstance(fm["retrieved"], date) and isinstance(fm["topics"], list)
    return Card(
        id=str(fm["id"]),
        title=str(fm["title"]),
        jurisdiction=str(fm["jurisdiction"]),
        kind=str(fm["kind"]),
        publisher=str(fm["publisher"]),
        source_title=str(fm["source_title"]),
        source_url=str(fm["source_url"]),
        source_date=sd.isoformat() if isinstance(sd, date) else str(sd),
        retrieved=fm["retrieved"],
        licence=str(fm["licence"]),
        status=str(fm["status"]),
        source_opened=fm["source_opened"] is True,
        topics=list(fm["topics"]),
        sections=_sections(body_lines, body_start, path),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        path=str(path),
    )
