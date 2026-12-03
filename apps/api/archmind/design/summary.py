"""Result summary (ARCH-193). The one place that decides how a set of checks is headlined.

A rule pack counts as verified only when an architect has verified its bylaw rules. Until then no
summary may read as an approval: 'verified' tone (green in the web app, 'All hard-rule checks pass')
is returned for verified packs only. Individual failing or unknown checks are never softened."""

from typing import Literal

from pydantic import BaseModel

from archmind.design.rules import RulePack

PackStatus = Literal["provisional", "verified"]
Tone = Literal["verified", "neutral", "fail"]

# A clause with no final full stop, like every other summary text: clients join it to more text
# ("... Indicative cost", " · 2 unknown"), and a stop here printed "architect.. Indicative" (ARCH-196).
PROVISIONAL_OK = "No problems found against the provisional rules. Not checked by an architect"


class CheckSummary(BaseModel):
    pack_status: PackStatus
    tone: Tone
    text: str


def pack_status(pack: RulePack) -> PackStatus:
    """Verified only if at least one rule is verified and no bylaw rule is still provisional.
    'internal' rules are ArchMind defaults, not bylaws, so they neither verify nor block."""
    statuses = {r.status for r in pack.rules}
    return "verified" if "verified" in statuses and "provisional" not in statuses else "provisional"


def check_summary(pack: RulePack, fails: int, unknowns: int) -> CheckSummary:
    status = pack_status(pack)
    unknown = f" · {unknowns} unknown" if unknowns else ""
    if fails:
        return CheckSummary(pack_status=status, tone="fail", text=f"{fails} failed checks{unknown}")
    if status == "verified" and not unknowns:
        return CheckSummary(pack_status=status, tone="verified", text="All hard-rule checks pass")
    base = "No failed checks" if status == "verified" else PROVISIONAL_OK
    return CheckSummary(pack_status=status, tone="neutral", text=f"{base}{unknown}")
