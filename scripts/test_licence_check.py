"""Unit tests for licence_check.py. Run: python3 -m unittest discover -s scripts -p 'test_*.py'"""

import datetime as dt
import unittest

import licence_check as lc

POLICY = {
    "allowed": ["MIT", "Apache-2.0"],
    "exceptions": [
        {
            "component": "lgpl-*",
            "licence": "LGPL-3.0-only",
            "status": "needs-human-decision",
            "reason": "test",
            "expires": "2030-01-01",
        }
    ],
}
TODAY = dt.date(2026, 12, 2)


def sbom(*comps):
    return {"components": [{"name": n, "version": "1", "licenses": l} for n, l in comps]}


def lic(i):
    return [{"license": {"id": i}}]


class ExpressionTests(unittest.TestCase):
    def test_and_needs_all(self):
        self.assertFalse(lc.expression_allowed("MIT AND GPL-3.0-only", {"mit"}))

    def test_or_needs_one(self):
        self.assertTrue(lc.expression_allowed("(GPL-3.0-only OR MIT)", {"mit"}))

    def test_with_exception_must_be_allow_listed(self):
        self.assertTrue(lc.expression_allowed("Apache-2.0 WITH LLVM-exception", {"apache-2.0"}, {"LLVM-exception"}))

    def test_unknown_with_exception_fails(self):
        self.assertFalse(lc.expression_allowed("Apache-2.0 WITH Mystery-exception", {"apache-2.0"}, {"LLVM-exception"}))

    def test_malformed_expressions_are_not_allowed(self):
        allowed = {"mit"}
        for bad in [
            "",
            "   ",
            "MIT AND",
            "MIT OR",
            "AND MIT",
            "MIT AND OR MIT",
            "(MIT",
            "MIT)",
            "(MIT))",
            "()",
            "MIT WITH",
            "MIT WITH AND",
            "MIT MIT",
            "MIT GPL-3.0-only",
            "MIT, GPL-3.0-only",
            "MIT AND (GPL-3.0-only",
        ]:
            with self.subTest(bad=bad):
                self.assertFalse(lc.expression_allowed(bad, allowed))


class CheckTests(unittest.TestCase):
    def test_allowed_passes(self):
        self.assertEqual(lc.check(sbom(("a", lic("MIT"))), POLICY, TODAY)[0], [])

    def test_unapproved_licence_fails(self):
        failures, _, _ = lc.check(sbom(("a", lic("AGPL-3.0-only"))), POLICY, TODAY)
        self.assertEqual(len(failures), 1)

    def test_unknown_licence_fails(self):
        self.assertEqual(len(lc.check(sbom(("a", None)), POLICY, TODAY)[0]), 1)

    def test_exception_passes_with_warning(self):
        failures, warnings, used = lc.check(sbom(("lgpl-x", lic("LGPL-3.0-only"))), POLICY, TODAY)
        self.assertEqual((failures, len(warnings), used), ([], 1, {0}))

    def test_expired_exception_fails(self):
        failures, _, _ = lc.check(sbom(("lgpl-x", lic("LGPL-3.0-only"))), POLICY, dt.date(2031, 1, 1))
        self.assertEqual(len(failures), 1)

    def test_exception_is_per_licence(self):
        failures, _, _ = lc.check(sbom(("lgpl-x", lic("GPL-3.0-only"))), POLICY, TODAY)
        self.assertEqual(len(failures), 1)

    def test_empty_sbom_fails(self):
        self.assertEqual(len(lc.check({"components": []}, POLICY, TODAY)[0]), 1)

    def test_free_text_name_is_not_spdx(self):
        # "MIT" as a free-text name must not be accepted as the SPDX id MIT.
        failures, _, _ = lc.check(sbom(("a", [{"license": {"name": "MIT"}}])), POLICY, TODAY)
        self.assertEqual(len(failures), 1)

    def test_free_text_name_allowed_only_when_mapped(self):
        policy = {**POLICY, "allowed_names": ["BSD License"]}
        self.assertEqual(lc.check(sbom(("a", [{"license": {"name": "BSD License"}}])), policy, TODAY)[0], [])

    def test_name_next_to_spdx_id_is_still_checked(self):
        both = [{"license": {"id": "MIT"}}, {"license": {"name": "GPL v3"}}]
        self.assertEqual(len(lc.check(sbom(("a", both)), POLICY, TODAY)[0]), 1)

    def test_malformed_expression_in_sbom_fails(self):
        failures, _, _ = lc.check(sbom(("a", [{"expression": "MIT AND"}])), POLICY, TODAY)
        self.assertEqual(len(failures), 1)

    def test_unknown_with_exception_in_sbom_fails(self):
        failures, _, _ = lc.check(sbom(("a", [{"expression": "Apache-2.0 WITH Mystery-exception"}])), POLICY, TODAY)
        self.assertEqual(len(failures), 1)


if __name__ == "__main__":
    unittest.main()
