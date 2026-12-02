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
OPERATORS = {"AND", "OR", "WITH"}


class BadExpression(ValueError):
    """Malformed SPDX expression: never allowed."""


class _Parser:
    def __init__(self, tokens: list[str], allowed: set[str], exceptions: set[str]):
        self.tokens, self.allowed, self.exceptions, self.pos = tokens, allowed, exceptions, 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> str:
        tok = self.peek()
        if tok is None:
            raise BadExpression("unexpected end of expression")
        self.pos += 1
        return tok

    def expr(self) -> bool:  # OR binds looser than AND; no short-circuit so the whole text is parsed
        ok = self.conj()
        while (self.peek() or "").upper() == "OR":
            self.pos += 1
            ok = self.conj() or ok
        return ok

    def conj(self) -> bool:
        ok = self.atom()
        while (self.peek() or "").upper() == "AND":
            self.pos += 1
            ok = self.atom() and ok
        return ok

    def atom(self) -> bool:
        tok = self.take()
        if tok == "(":
            ok = self.expr()
            if self.take() != ")":
                raise BadExpression("expected )")
            return ok
        if tok == ")" or tok.upper() in OPERATORS:
            raise BadExpression(f"unexpected {tok!r}")
        ok = tok.removesuffix("+").lower() in self.allowed
        if (self.peek() or "").upper() == "WITH":
            self.pos += 1
            exc = self.take()
            if exc in ("(", ")") or exc.upper() in OPERATORS:
                raise BadExpression("WITH needs an exception id")
            ok = ok and exc.lower() in self.exceptions
        return ok


def expression_allowed(expression: str, allowed: set[str], exceptions: set[str] | frozenset[str] = frozenset()) -> bool:
    """True only if the whole expression parses and every required licence and WITH exception is allowed."""
    tokens = TOKEN.findall(expression)
    if not tokens or "".join(tokens) != re.sub(r"\s+", "", expression):
        return False
    parser = _Parser(tokens, allowed, {e.lower() for e in exceptions})
    try:
        ok = parser.expr()
    except BadExpression:
        return False
    return ok and parser.pos == len(tokens)


def component_licences(component: dict) -> list[tuple[str, bool]]:
    """(licence string, is_spdx) per entry. Only license.id and expression are SPDX; license.name is free text."""
    found: list[tuple[str, bool]] = []
    for entry in component.get("licenses") or []:
        lic = entry.get("license") or {}
        if lic.get("id"):
            found.append((lic["id"], True))
        elif entry.get("expression"):
            found.append((entry["expression"], True))
        elif lic.get("name"):
            found.append((lic["name"], False))
    return found or [("UNKNOWN", False)]


def check(sbom: dict, policy: dict, today: dt.date) -> tuple[list[str], list[str], set[int]]:
    allowed = {a.lower() for a in policy["allowed"]}
    allowed_exceptions = set(policy.get("allowed_exceptions", []))
    allowed_names = set(policy.get("allowed_names", []))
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
        for lic, is_spdx in component_licences(comp):
            if lic != "UNKNOWN" and (
                expression_allowed(lic, allowed, allowed_exceptions) if is_spdx else lic in allowed_names
            ):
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
