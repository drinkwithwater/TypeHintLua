"""Exercise the failure paths without invoking the language implementation."""
import copy
import io
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from . import language
from .catalog import CASES, TEST, load, validate_cases, validate_gaps
from .language import classify, must_fail, parse_check
from .runner import Results, reproduce, select

ERROR = {"file": "main.thlua", "line": 2, "column": 4, "severity": 1, "message": "wrong type"}
SAMPLE = {"name": "test/sample", "description": "test input", "source": "cases/hints/dollar_type.thlua"}


def checked(values, code=1):
    p = subprocess.CompletedProcess([], code, json.dumps(values), "")
    return parse_check(p, Path.cwd())


class HarnessTests(unittest.TestCase):
    def test_duplicate_diagnostics_are_counted(self):
        actual = checked([ERROR, ERROR])
        self.assertEqual(len(actual), 2)
        self.assertEqual(classify([ERROR], actual, None), "REGRESSION")

    def test_missing_diagnostic_fails(self):
        self.assertEqual(classify([ERROR], checked([], 0), None), "REGRESSION")

    def test_wrong_location_or_severity_fails(self):
        for key, value in (("file", "other"), ("line", 4), ("column", 6), ("severity", 2),
                           ("message", "another wrong type")):
            with self.subTest(key=key):
                changed = dict(ERROR, **{key: value})
                self.assertEqual(classify([], [changed], {"observed": [ERROR]}), "REGRESSION")

    def test_valid_empty_diagnostics(self):
        self.assertEqual(checked([], 0), [])

    def test_invalid_checker_output_fails(self):
        for invalid in ({}, None, ["oops"], [dict(ERROR, severity=True)], [dict(ERROR, extra=1)],
                        [dict(ERROR, column=-1)], [dict(ERROR, line=0)], [dict(ERROR, message=42)]):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                checked(invalid)
        duplicate = json.dumps([ERROR]).replace('"line": 2', '"line": 1, "line": 2')
        for output in ("bad", duplicate):
            with self.assertRaises(ValueError):
                parse_check(subprocess.CompletedProcess([], 1, output, ""), Path.cwd())
        for values, status in (([], 1), ([ERROR], 0), ([], 2)):
            with self.assertRaises(ValueError):
                checked(values, status)

    def test_classification(self):
        gap = {"observed": []}
        self.assertEqual(classify([], [], None), "PASS")
        self.assertEqual(classify([ERROR], [], gap), "KNOWN_GAP")
        self.assertEqual(classify([ERROR], [ERROR], gap), "RESOLVED")
        self.assertFalse(must_fail("KNOWN_GAP", False))
        self.assertTrue(must_fail("KNOWN_GAP", True))
        self.assertTrue(must_fail("RESOLVED", False))
        self.assertFalse(must_fail("RESOLVED", True))
        for mode in (False, True):
            for status in ("REGRESSION", "ERROR"):
                self.assertTrue(must_fail(status, mode))
            self.assertFalse(must_fail("KNOWN_FAILURE", mode))
            for phase in ("compile", "run"):
                self.assertTrue(must_fail("RESOLVED", mode, phase))
                self.assertEqual(classify("ok", "bad", {"observed": "bad"}, phase), "KNOWN_FAILURE")

    def test_known_gap_cannot_mask_crash(self):
        case = {"name": "types/demo", "source": "cases/unused", "diagnostics": [ERROR]}
        for fault in (subprocess.TimeoutExpired("check", 1),
                      subprocess.CompletedProcess([], 1, "broken", ""),
                      subprocess.CompletedProcess([], 0, "[]", "crash")):
            test = language.LanguageCase(case, "check", {"observed": [], "reason": "missing"}, False)
            test.cwd = Path.cwd()
            test.entry = "main.thlua"
            with patch.object(test, "invoke", side_effect=[fault]), self.assertRaises(
                    (subprocess.TimeoutExpired, ValueError)):
                test.runTest()
            self.assertEqual(test.observation["status"], "ERROR")

    def test_manifest_rejects_duplicate_names(self):
        cases, _ = load()
        for name in ("a/b_c", "a_b/c"):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                validate_cases([dict(cases[0], name="a/b_c"), dict(cases[1], name=name)])

    def test_manifest_cannot_drop_or_redirect_a_phase(self):
        for fields in ({}, {"diagnostic": []}, {"compile": False},
                       {"entry": "../file.thlua", "diagnostics": []},
                       {"run": "../file.thlua", "stdout": ""},
                       {"origin": "legacy/old", "diagnostics": [ERROR]}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate_cases([dict(SAMPLE, **fields)])

    def test_gap_cannot_impersonate_a_non_type_failure(self):
        case = dict(SAMPLE, diagnostics=[ERROR], rule="TEST-01")
        gap = {"observed": [], "reason": "missing diagnostic"}
        validate_gaps([case], {case["name"]: gap})
        for invalid in (dict(gap, phase="check"), dict(gap, reason=" "), dict(gap, observed=[ERROR])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_gaps([case], {case["name"]: invalid})
        self.assertEqual(classify([ERROR], [], dict(gap, phase="check"), "check"), "KNOWN_GAP")

    def test_known_failure_requires_a_distinct_exact_signature(self):
        observed = {"code": 1, "out": "", "err": "runtime failure"}
        for bad in (None, dict(observed, code=True), dict(observed, code=0, err=""),
                    dict(observed, err=None), {"code": 1, "err": "runtime failure"}):
            failure = {"phase": "run", "reason": "reviewed", "observed": bad}
            with self.subTest(observed=bad), self.assertRaises(ValueError):
                validate_cases([dict(SAMPLE, stdout="", knownFailure=failure)])

    def test_report_distinguishes_strict_gap_cleanup_error_and_skip(self):
        def gap_test(strict):
            case = dict(SAMPLE, rule="TEST-01", diagnostics=[ERROR])
            gap = {"observed": [], "reason": "missing diagnostic"}
            test = language.LanguageCase(case, "check", gap, strict)
            test.setUp = lambda: None
            test.check = lambda: ([ERROR], [])
            return test

        broken = gap_test(False)
        broken.addCleanup(self.fail, "cleanup failed")
        skipped = gap_test(True)
        skipped.setUp = lambda: self.skipTest("unavailable")
        suite = unittest.TestSuite([gap_test(False), gap_test(True), broken, skipped])
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=Results).run(suite)
        self.assertEqual([r["status"] for r in result.rows],
                         ["KNOWN_GAP", "KNOWN_GAP", "ERROR", "SKIPPED"])
        self.assertEqual(len(result.failures), 2)
        self.assertIn("cleanup failed", result.rows[2]["detail"])
        self.assertEqual(result.rows[3]["reason"], "unavailable")
        strict = reproduce(result.rows[1], True, "release build/thlua")
        self.assertIn("--binary 'release build/thlua'", strict)
        self.assertIn("--spec-strict --filter language.test_sample_check", strict)
        self.assertNotIn("--spec-strict", reproduce({"id": "integration.demo"}, True, "thlua"))

    def test_all_new_fixtures_are_registered(self):
        cases, _ = load()
        projects = {TEST / c["project"] for c in cases if "project" in c}
        fixtures = {p for p in CASES.rglob("*.thlua") if not projects.intersection(p.parents)}
        self.assertEqual(fixtures, {TEST / c["source"] for c in cases if "source" in c})
        self.assertEqual(set((TEST / "baselines").rglob("*.lua")), {TEST / c["lua"] for c in cases if "lua" in c})

    def test_legacy_markers_match_manifest(self):
        import re
        severity = {"E": 1, "W": 2, "I": 3, "H": 4}
        for case in load()[0]:
            if not case.get("legacyMarkers"):
                continue
            with self.subTest(case=case["name"]):
                lines = (TEST / case["source"]).read_text(encoding="utf-8").splitlines()
                marks = {(i, severity[m[1]]) for i, line in enumerate(lines, 1)
                         if (m := re.search(r"--([EWIH])(?:\s*$|:)", line))}
                self.assertEqual(marks, {(d["line"], d["severity"]) for d in case["diagnostics"]})

    def test_unknown_known_failure_phase_rejected(self):
        case = copy.deepcopy(load()[0][0])
        case["knownFailure"] = {"phase": "typo", "reason": "test", "observed": []}
        with self.assertRaisesRegex(ValueError, "phase"):
            validate_cases([case])

    def test_filter_needs_a_real_match(self):
        for items, pattern, strict in (([self], "absent", False), ([self], "", True),
                                       ([], "", False), ([self, self], "", False)):
            with self.assertRaises(ValueError):
                select(items, pattern, strict)
