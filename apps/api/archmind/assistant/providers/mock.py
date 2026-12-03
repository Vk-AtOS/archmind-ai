"""The built-in assistant (ARCH-201): a deterministic parser, no model and no network. It understands the
phrasings in HELP (and docs/assistant.md); anything else gets a plain list of them. It asks which room
when a name is ambiguous instead of guessing, and every number it shows comes from assistant.tools."""

import re

from archmind.assistant.lengths import find_length, resolve_room
from archmind.assistant.providers.base import Turn
from archmind.assistant.schemas import EditProposal, Reply, TemperatureExplanation
from archmind.assistant.tools import (
    ToolContext,
    describe_design,
    explain_temperature,
    propose_edit,
    search_knowledge,
    what_changed,
)
from archmind.design.edits import ChangeBrief, EditOp, MoveWall, ResizeRoom

HELP = [
    'move / extend / push the right wall of the living room by 1 mm  (also: shrink, pull in, "in" / "out"; units mm, cm, m, ft, in)',
    "make the kitchen 30 cm wider  (or deeper, longer, narrower, shallower, shorter), or: make the living room 4 m wide",
    "add a bedroom / remove a bedroom",
    "make it 2 floors",
    "what does that do to the temperature?  (after a proposal), or: what is the indoor temperature?",
    "what is the minimum bedroom size in Bengaluru?  /  what do the rules say about setbacks?",
    "what changed?  (this revision against the one it was edited from)",
]
FALLBACK = (
    "I did not understand that. I am the built-in assistant (no AI model), so I only know these phrasings:\n- "
    + "\n- ".join(HELP)
)
_STOP = set(
    "what is the a an are of in on for to do does say about rules rule minimum maximum min max required "
    "requirement requirements please tell me how much many big small should be can i my it that this "
    "bengaluru bangalore karnataka india indian".split()
)  # fmt: skip
_SOFT = {
    "size",
    "sizes",
    "area",
    "areas",
    "room",
    "rooms",
    "house",
    "houses",
    "width",
    "depth",
    "big",
    "large",
}
_ROOM_WORDS = {
    "bedroom",
    "bedrooms",
    "bathroom",
    "bathrooms",
    "kitchen",
    "living",
    "dining",
    "toilet",
    "habitable",
}
_JURISDICTION = (("IN-KA", r"bengaluru|bangalore|karnataka|bbmp"), ("IN", r"\bindia(n)?\b|\bnbc\b"))
_OUT = r"\b(extend\w*|expand\w*|grow\w*|enlarg\w*|widen\w*|lengthen\w*|stretch\w*|increas\w*|outwards?|out|bigger|larger)\b"
_IN = r"\b(shrink\w*|reduc\w*|decreas\w*|contract\w*|inwards?|smaller|pull\w*|bring\w*)\b|\bin\s*(?:by\s*)?(?=-|minus|\d|\.\d)"
_MOVE_VERB = (
    r"\b(mov\w*|push\w*|shift\w*|nudg\w*|pull\w*|bring\w*|extend\w*|expand\w*|grow\w*|enlarg\w*|widen\w*"
    r"|lengthen\w*|stretch\w*|increas\w*|shrink\w*|reduc\w*|decreas\w*|contract\w*)\b"
)
_SIDE = r"\b(front|rear|back|left|right)\b(?:[- ]hand)?(?: side)?\s+(?:outer |external |exterior )?wall"
_SIDE2 = r"\bwall\s+(?:on|at)\s+the\s+(front|rear|back|left|right)\b"
_NUMWORD = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "an": 1, "a": 1, "another": 1}


def _norm(text: str) -> str:
    t = text.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", t).strip()


def _side(t: str) -> str | None:
    m = re.search(_SIDE, t) or re.search(_SIDE2, t)
    if not m:
        return None
    return "rear" if m.group(1) == "back" else m.group(1)


class MockProvider:
    name = "mock"
    label = "Built-in assistant (no AI model)"

    def available(self) -> str | None:
        return None

    def reply(self, ctx: ToolContext, text: str, history: list[Turn]) -> Reply:
        t = _norm(text)
        last = next((h.proposal for h in reversed(history) if h.role == "assistant" and h.proposal), None)
        for step in (self._help, self._bedrooms, self._floors, self._move, self._resize):
            out = step(ctx, t)
            if out is not None:
                return out
        if re.search(
            r"what('s| has| have)? (has )?changed|what did (i|we|you) change|\bchanges?\b.*\b(parent|previous|original|before)\b",
            t,
        ):
            return self._changed(ctx)
        if re.search(r"temperature|hotter|cooler|warmer|colder|\bheat(ing)?\b|thermal|\bwarm\b|\bcool\b", t):
            return self._temperature(ctx, last)
        if re.search(
            r"\b(minimum|maximum|min|max|rules?|bylaws?|by-laws?|regulations?|code|requirements?|standards?|setbacks?)\b",
            t,
        ):
            return self._knowledge(ctx, t)
        return Reply(text=FALLBACK)

    # ---- intents --------------------------------------------------------------------------------------

    def _help(self, ctx: ToolContext, t: str) -> Reply | None:
        if t.strip("?! .") in (
            "help",
            "what can you do",
            "what can i ask",
            "commands",
            "hi",
            "hello",
        ) or t.startswith("help "):
            d = describe_design(ctx)
            return Reply(
                text="I am the built-in assistant (no AI model). I propose edits; nothing is saved until you press Apply. "
                f"This design has {d.floors} floor(s) and {len(d.rooms)} rooms: "
                + ", ".join(r.name for r in d.rooms)
                + ".\nYou can say:\n- "
                + "\n- ".join(HELP)
            )
        return None

    def _bedrooms(self, ctx: ToolContext, t: str) -> Reply | None:
        have = describe_design(ctx).bedrooms
        m = re.search(
            r"\b(add|remove|delete|drop|get rid of)\b\s*(?:(\d+|one|two|three|an?|another)\s+)?(?:extra |more |one )?bed ?rooms?\b",
            t,
        )
        if m:
            n = m.group(2)
            k = int(n) if n and n.isdigit() else _NUMWORD.get(n or "", 1)
            want = have + k if m.group(1) == "add" else have - k
        else:
            m = re.search(
                r"\b(?:make|want|have|need|set|change)\b.*?\b(\d+|one|two|three|four|five|six)\s+bed ?rooms?\b",
                t,
            )
            if not m:
                return None
            want = int(m.group(1)) if m.group(1).isdigit() else _NUMWORD[m.group(1)]
        if not 1 <= want <= 6:
            return Reply(
                text=f"A brief can have 1 to 6 bedrooms; this design has {have}, so {want} is not possible."
            )
        if want == have:
            return Reply(text=f"The design already has {have} bedroom(s).")
        return self._propose(ctx, ChangeBrief(bedrooms=want), t)

    def _floors(self, ctx: ToolContext, t: str) -> Reply | None:
        m = re.search(r"\b(\d+|one|two|three|single|double)[- ]?(?:floors?|storeys?|stories|story)\b", t)
        if not m or not re.search(r"\b(make|change|set|want|build|have|need|go)\b", t):
            return None
        n = {"single": 1, "double": 2}.get(m.group(1)) or (
            int(m.group(1)) if m.group(1).isdigit() else _NUMWORD[m.group(1)]
        )
        if n not in (1, 2):
            return Reply(text=f"The generator draws 1 or 2 floors; {n} is not supported.")
        if n == len(ctx.layout.floors):
            return Reply(text=f"The design already has {n} floor(s).")
        return self._propose(ctx, ChangeBrief(floors=1 if n == 1 else 2), t)

    def _move(self, ctx: ToolContext, t: str) -> Reply | None:
        side = _side(t)
        if not re.search(_MOVE_VERB, t):
            return None
        if side is None:
            if re.search(r"\bwall\b", t) and find_length(t):
                return Reply(text="Which wall: front, rear, left or right?")
            return None
        rooms = [r for _, r in ctx.rooms()]
        whole = re.search(r"\b(house|building|footprint|whole)\b", t)
        room_id: str | None = None
        floor: int | None = None
        rest = t
        if whole:
            floor = 1 if re.search(r"\b(first|upper|top)\b", t) else 0
        else:
            m = resolve_room(t, rooms)
            if m.room is None:
                return Reply(text=m.ask)
            room_id = m.room.id
            if m.span:
                rest = t[: m.span[0]] + " " + t[m.span[1] :]
        found = find_length(rest)
        if found is None:
            return Reply(text="By how much? Give a distance, for example 5 mm, 2 cm, 0.3 m, 1 ft or 2 in.")
        length, _ = found
        out, inn = bool(re.search(_OUT, rest)), bool(re.search(_IN, rest))
        if out and inn:
            return Reply(text="Do you want the wall moved out (room bigger) or in (room smaller)?")
        if not (out or inn) and length.mm >= 0:
            return Reply(
                text='Which way: out (the room gets bigger) or in (the room gets smaller)? Say, for example, "push the wall out by 5 cm".'
            )
        mm = abs(length.mm) * (-1 if inn else 1) * (-1 if length.mm < 0 else 1)
        extra = (
            f" (I rounded {length.text} to {abs(mm):g} mm, the finest step the engine keeps.)"
            if length.rounded
            else ""
        )
        return self._propose(ctx, MoveWall(room_id=room_id, floor=floor, side=side, distance_mm=mm), t, extra)  # type: ignore[arg-type]

    def _resize(self, ctx: ToolContext, t: str) -> Reply | None:
        comp = re.search(r"\b(wider|narrower|deeper|shallower|longer|shorter)\b", t)
        absolute = re.search(r"\b(wide|deep|long)\b", t)
        if not (comp or absolute) or not re.search(r"\b(make|set|change|resize|want|need)\b", t):
            return None
        rooms = [r for _, r in ctx.rooms()]
        m = resolve_room(t, rooms)
        if m.room is None:
            return Reply(text=m.ask)
        rest = t[: m.span[0]] + " " + t[m.span[1] :] if m.span else t
        found = find_length(rest)
        if found is None:
            return Reply(text="By how much, or to what size? For example: make the kitchen 30 cm wider.")
        length, _ = found
        f = next(f for f, r in ctx.rooms() if r.id == m.room.id)
        clear = f.clear(m.room.rect)
        word = comp.group(1) if comp else absolute.group(1)  # type: ignore[union-attr]
        dim = "width" if word in ("wider", "narrower", "wide") else "depth"
        now_mm = (clear.w if dim == "width" else clear.d) * 1000
        if comp:
            sign = -1 if word in ("narrower", "shallower", "shorter") else 1
            size = round(now_mm + sign * abs(length.mm), 1)
        else:
            size = abs(length.mm)
        if size <= 0:
            return Reply(text=f"That would leave the {m.room.name} no {dim}.")
        return self._propose(ctx, ResizeRoom(room_id=m.room.id, dimension=dim, size_mm=size), t)  # type: ignore[arg-type]

    def _changed(self, ctx: ToolContext) -> Reply:
        w = what_changed(ctx)
        if not w.has_parent or w.checks is None or w.cost is None:
            return Reply(
                text="This option was not edited from another one, so there is nothing to compare it with."
            )
        lines = [f"Compared with {w.parent_label}:"]
        lines += [f"- {r.name}: {r.before} -> {r.after}" for r in w.rooms] or ["- no room changed size"]
        lines.append(_checks_text(w.checks))
        lines.append(_cost_text(w.cost.delta, w.cost.currency))
        if w.temperature:
            lines.append(_temp_text(w.temperature.display, w.temperature.direction, w.temperature.caveat))
        return Reply(text="\n".join(lines))

    def _temperature(self, ctx: ToolContext, last: EditProposal | None) -> Reply:
        if last and last.op is not None:
            return self._propose(ctx, last.op, "", lead_temperature=True)
        e: TemperatureExplanation = explain_temperature(ctx)
        return Reply(
            text=f"The thermal model gives an annual mean indoor temperature of {e.indoor_mean_c:.1f} C "
            f"(outdoor mean {e.outdoor_mean_c:.1f} C; hottest month {e.indoor_max_c:.1f} C, coolest {e.indoor_min_c:.1f} C). "
            f"{e.label} {e.orientation_note} {len(e.unverified_figures)} of its {len(e.assumptions)} figures are "
            'not verified. Propose a change (for example "extend the right wall of the living room by 1 mm") '
            "and I will show what it does to this number."
        )

    def _knowledge(self, ctx: ToolContext, t: str) -> Reply:
        jur = next((j for j, rx in _JURISDICTION if re.search(rx, t)), None)
        words = [w for w in re.findall(r"[a-z0-9]+", t) if w not in _STOP and len(w) > 1]
        if not words:
            return Reply(
                text="What would you like to know? For example: what is the minimum bedroom size in Bengaluru?"
            )
        ans = search_knowledge(ctx, " ".join(words), jurisdiction=jur)
        broad = list(dict.fromkeys("room" if w in _ROOM_WORDS else w for w in words))
        if not ans.count and broad != words:  # the cards speak of "rooms": "bedroom size" -> "room size"
            ans = search_knowledge(ctx, " ".join(broad), jurisdiction=jur)
        if not ans.count and len(words) > 1:
            # Drop one word at a time, but only a word the library knows ("size"): a made-up word stays
            # in the query, so a question about something the library lacks finds nothing.
            for i, w in enumerate(words):
                if search_knowledge(ctx, w, jurisdiction=jur, limit=1).count == 0:
                    continue
                ans = search_knowledge(ctx, " ".join(words[:i] + words[i + 1 :]), jurisdiction=jur)
                if ans.count:
                    break
        if not ans.count:
            return Reply(
                text="I do not know: the knowledge library has nothing on that. Try other words, or ask an architect."
            )
        lines = ["From the knowledge library (summaries, not checked by a professional):"]
        lines += [f"- {c.heading}: {c.title} ({c.publisher}, {c.source_date})" for c in ans.citations]
        return Reply(text="\n".join(lines), citations=ans.citations)

    # ---- proposals ------------------------------------------------------------------------------------

    def _propose(
        self, ctx: ToolContext, op: EditOp, t: str, extra: str = "", lead_temperature: bool = False
    ) -> Reply:
        p = propose_edit(ctx, op)
        if not p.ok or p.refused:
            msg = p.refused.message if p.refused else "The edit could not be worked out."
            return Reply(text=f"I cannot propose that: {msg} Nothing was changed.", proposal=p)
        assert p.checks and p.cost and p.temperature
        asked = lead_temperature or bool(re.search(r"temperature|hotter|cooler|warmer|colder|\bheat", t))
        temp = _temp_text(p.temperature.display, p.temperature.direction, p.temperature.caveat)
        lines = [f"{p.summary}.{extra}"]
        if asked:
            lines.append(temp)
        lines += [f"- {r.name}: {r.before or 'new'} -> {r.after or 'removed'}" for r in p.rooms[:4]]
        lines.append(_checks_text(p.checks))
        lines.append(_cost_text(p.cost.delta, p.cost.currency))
        if not asked:
            lines.append(temp)
        lines.append("Nothing is saved until you press Apply.")
        return Reply(text="\n".join(lines), proposal=p)


def _checks_text(c: object) -> str:
    k = c  # ChecksOut
    fails = ", ".join(f"{x.rule_id} ({x.subject})" for x in k.newly_failing)  # type: ignore[attr-defined]
    head = f"Checks: {len(k.newly_failing)} newly failing, {len(k.newly_resolved)} no longer failing, {k.unchanged_count} unchanged. {k.summary_after}."  # type: ignore[attr-defined]
    return head + (f" Newly failing: {fails}." if fails else "")


def _cost_text(delta: float, currency: str) -> str:
    sign = "+" if delta >= 0 else "-"
    return f"Indicative cost difference: {sign}{abs(delta):,.2f} {currency}."


def _temp_text(display: str, direction: str, caveat: str) -> str:
    return f"Indicative annual mean indoor temperature difference: {display} ({direction}). {caveat}"
