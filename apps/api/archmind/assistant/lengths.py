"""Lengths and room names in a user's own words (ARCH-201), for the built-in assistant."""

import re
from dataclasses import dataclass

from archmind.design.layout import Room

MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "ft": 304.8, "in": 25.4}
_UNIT_WORDS = {
    "mm": "mm", "millimetre": "mm", "millimetres": "mm", "millimeter": "mm", "millimeters": "mm",
    "cm": "cm", "centimetre": "cm", "centimetres": "cm", "centimeter": "cm", "centimeters": "cm",
    "m": "m", "metre": "m", "metres": "m", "meter": "m", "meters": "m",
    "ft": "ft", "foot": "ft", "feet": "ft", "'": "ft",
    "in": "in", "inch": "in", "inches": "in", '"': "in",
}  # fmt: skip
_UNIT = r"(millimet(?:re|er)s?|centimet(?:re|er)s?|met(?:re|er)s?|mm|cm|ft|feet|foot|inch(?:es)?|in|m|'|\")"
_NUM = r"(-|minus\s+)?(\d+(?:\.\d+)?|\.\d+)"
# 5 ft 3 in, 5 feet 3 inches, 5'3"
_FT_IN = re.compile(rf"{_NUM}\s*(?:ft|feet|foot|')\s*(\d+(?:\.\d+)?)\s*(?:in|inch(?:es)?|\")?(?![a-z])")
_LEN = re.compile(rf"{_NUM}\s*{_UNIT}(?![a-z])")


@dataclass(frozen=True)
class Length:
    mm: float  # signed, to 0.1 mm
    text: str  # as written
    rounded: bool = False


def _mm(value: float, unit: str) -> tuple[float, bool]:
    raw = value * MM[unit]
    r = round(raw, 1)
    return r, abs(r - raw) > 1e-9


def find_length(text: str) -> tuple[Length, tuple[int, int]] | None:
    """The first length in the text and where it sits, or None. Units: mm, cm, m, ft, in (and words)."""
    m = _FT_IN.search(text)
    if m and (m.group(3) or "").strip():
        neg = bool(m.group(1))
        ft, inch = float(m.group(2)), float(m.group(3))
        mm, rounded = _mm(ft * 12 + inch, "in")
        return Length(-mm if neg else mm, m.group(0).strip(), rounded), m.span()
    m = _LEN.search(text)
    if not m:
        return None
    value = float(m.group(2))
    unit = _UNIT_WORDS[m.group(3)]
    mm, rounded = _mm(value, unit)
    return Length(-mm if m.group(1) else mm, m.group(0).strip(), rounded), m.span()


# ---- rooms --------------------------------------------------------------------------------------------

TYPE_WORDS = {
    "living": "living", "lounge": "living", "hall": "living", "drawing": "living",
    "kitchen": "kitchen", "dining": "dining",
    "bedroom": "bedroom", "bed room": "bedroom", "bedrooms": "bedroom", "master": "bedroom", "br": "bedroom",
    "bathroom": "bathroom", "bath": "bathroom", "toilet": "bathroom", "wc": "bathroom", "washroom": "bathroom",
}  # fmt: skip
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4}
_TYPE_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, TYPE_WORDS), key=len, reverse=True)) + r")\b")


@dataclass(frozen=True)
class RoomMatch:
    room: Room | None = None
    ask: str = ""  # a question for the user when the room is unclear
    span: tuple[int, int] | None = None


def resolve_room(text: str, rooms: list[Room]) -> RoomMatch:
    """Find the room a sentence names. Asks which one instead of guessing when it is ambiguous."""
    mentions = list(_TYPE_RE.finditer(text))
    if not mentions:
        return RoomMatch(ask="Which room? " + _names(rooms))
    # Prefer the room named after "of / in / for / on": "the right wall of the living room".
    after = [
        m for m in mentions if re.search(r"\b(of|in|for|on|to)\s+(the\s+)?(\w+\s+)?$", text[: m.start()])
    ]
    types = {TYPE_WORDS[m.group(1)] for m in mentions}
    m = (after or mentions)[0]
    if len(types) > 1:
        return RoomMatch(ask="I see more than one room in that. Which one? " + _names(rooms))
    rtype = TYPE_WORDS[m.group(1)]
    cands = [r for r in rooms if r.type == rtype]
    if not cands:
        return RoomMatch(ask=f"This design has no {rtype} room. " + _names(rooms))
    # A number right after the name is the room's number ("bedroom 2") unless it carries a unit ("kitchen 30 cm").
    num = re.match(
        r"\s*(?:no\.?\s*|number\s*|#)?(\d+)\b(?!\.\d)(?!\s*(?:mm|cm|m\b|met|ft|feet|foot|'|\"))",
        text[m.end() :],
    )
    ordinal = next((n for w, n in ORDINALS.items() if re.search(rf"\b{w}\s*$", text[: m.start()])), None)
    n = int(num.group(1)) if num else ordinal
    span = (m.start(), m.end() + (num.end() if num else 0))
    if m.group(1) == "master" and n is None:
        n = 1  # documented: "master" means Bedroom 1
    if n is not None:
        hit = [r for r in cands if re.search(rf"\b{n}$", r.name)]
        if len(cands) == 1 and not hit:  # "kitchen 2 in wider": the number is a length, not a room number
            return RoomMatch(room=cands[0], span=(m.start(), m.end()))
        if not hit:
            return RoomMatch(ask=f"There is no {rtype} {n}. " + _names(rooms))
        return RoomMatch(room=hit[0], span=span)
    if len(cands) > 1:
        names = ", ".join(f"{r.name} (floor {r.floor})" for r in cands)
        return RoomMatch(ask=f"Which {rtype} do you mean? {names}.")
    return RoomMatch(room=cands[0], span=span)


def _names(rooms: list[Room]) -> str:
    return "The rooms are: " + ", ".join(f"{r.name} (floor {r.floor})" for r in rooms) + "."
