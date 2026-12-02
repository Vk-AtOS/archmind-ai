#!/usr/bin/env python3
"""Check the licences recorded in CycloneDX SBOMs against docs/supply-chain/licence-policy.json.

Standard tools produce the SBOMs; this only applies the allow-list, because no stock tool
combines SPDX expressions, an allow-list and exceptions that expire. Standard library only.

Exit 1 if any component has a licence that is not allowed and not covered by an unexpired
exception. Exceptions marked "needs-human-decision" pass but are printed as WARN every run.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import re
import sys
from pathlib import Path

TOKEN = re.compile(r"\(|\)|[^\s()]+")


def _parse(tokens: list[str], pos: int, allowed: set[str]) -> tuple[bool, int]:
    """OR binds looser than AND; WITH exceptions are ignored (the base licence decides)."""
    ok, pos = _parse_and(tokens, pos, allowed)
    while pos < len(tokens) and tokens[pos].upper() == "OR":
        rhs, pos = _parse_and(tokens, pos + 1, allowed)
        ok = ok or rhs
    return ok, pos


def _parse_and(tokens: list[str], pos: int, allowed: set[str]) -> tuple[bool, int]:
    ok, pos = _atom(tokens, pos, allowed)
    while pos < len(tokens) and tokens[pos].upper() == "AND":
        rhs, pos = _atom(tokens, pos + 1, allowed)
        ok = ok and rhs
    return ok, pos


def _atom(tokens: list[str], pos: int, allowed: set[str]) -> tuple[bool, int]:
    if pos >= len(tokens):
        return False, pos
    if tokens[pos] == "(":
        ok, pos = _parse(tokens, pos + 1, allowed)
        return ok, pos + 1  # skip ")"
    ok = tokens[pos].removesuffix("+").lower() in allowed
    pos += 1
    if pos + 1 < len(tokens) and tokens[pos].upper() == "WITH":
        pos += 2
    return ok, pos


def expression_allowed(expression: str, allowed: set[str]) -> bool:
    return _parse(TOKEN.findall(expression), 0, allowed)[0]


def component_licences(component: dict) -> list[str]:
    """Licence strings of a component; free-text classifier names are dropped when an SPDX id exists."""
    found: list[str] = []
    for entry in component.get("licenses") or []:
        lic = entry.get("license") or {}
        found.append(lic.get("id") or lic.get("name") or entry.get("expression") or "")
    found = [f for f in found if f]
    spdx = [f for f in found if not f.startswith("License ::")]
    return spdx or found or ["UNKNOWN"]


def check(sbom: dict, policy: dict, today: dt.date) -> tuple[list[str], list[str], set[int]]:
    allowed = {a.lower() for a in policy["allowed"]}
    exceptions = policy.get("exceptions", [])
    failures: list[str] = []
    warnings: list[str] = []
    used: set[int] = set()
    components = sbom.get("components") or []
    if not components:
        failures.append("SBOM has no components (empty or failed generation)")
    for comp in components:
        name, version = comp.get("name", "?"), comp.get("version", "")
        if not version:
            failures.append(f"{name}: SBOM entry has no version")
        for lic in component_licences(comp):
            if lic != "UNKNOWN" and expression_allowed(lic, allowed):
                continue
            match = next(
                (
                    i
                    for i, ex in enumerate(exceptions)
                    if fnmatch.fnmatch(name.lower(), ex["component"].lower()) and ex["licence"] == lic
                ),
                None,
            )
            if match is None:
                failures.append(f"{name} {version}: licence '{lic}' is not on the allow-list")
                continue
            ex = exceptions[match]
            used.add(match)
            if dt.date.fromisoformat(ex["expires"]) < today:
                failures.append(f"{name} {version}: exception for '{lic}' expired on {ex['expires']}")
            elif ex["status"] == "needs-human-decision":
                warnings.append(f"{name} {version}: '{lic}' awaits a human decision (until {ex['expires']})")
    return failures, warnings, used


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy", required=True, type=Path)
    ap.add_argument("sbom", nargs="+", type=Path)
    args = ap.parse_args()
    policy = json.loads(args.policy.read_text())
    today = dt.date.today()
    bad = 0
    all_used: set[int] = set()
    for path in args.sbom:
        failures, warnings, used = check(json.loads(path.read_text()), policy, today)
        all_used |= used
        print(f"{path}: {len(failures)} failure(s), {len(warnings)} warning(s)")
        for line in warnings:
            print(f"  WARN {line}")
        for line in failures:
            print(f"  FAIL {line}")
        bad += len(failures)
    for i, ex in enumerate(policy.get("exceptions", [])):
        if i not in all_used:
            print(f"  NOTE unused exception: {ex['component']} / {ex['licence']} (remove it)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
