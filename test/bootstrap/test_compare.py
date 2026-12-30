"""BOOT-10/11/12/13. Distinguish production changes from broken observations."""
from copy import deepcopy
from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from bootstrap.scripts.compare import compare_cells
from bootstrap.scripts.suite import classify, compare_suites, comparison_digest, dual_suite, validate_report


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.cells = {f"D{i}": {"accepted": True, "check": {"observation": "known", "diagnostics": []},
                                  "compile": {"records": {"m": {"sha256": "input"}}}}
                      for i in range(1, 5)}
        self.ok = dict(id="language.example", expected=[], actual=[], status="PASS")
        self.bad = dict(self.ok, actual=["a"], status="KNOWN_GAP")

    def test_cross_version_and_cross_input_diffs(self):
        self.cells["D2"]["compile"]["records"]["m"]["sha256"] = "different"
        self.assertFalse(compare_cells(self.cells)["accepted"])
        self.cells["D4"] = deepcopy(self.cells["D2"])
        result = compare_cells(self.cells)
        self.assertTrue(result["accepted"])
        self.assertTrue(result["compiled"]["D1-D2"])
        self.assertFalse(result["compiled"]["D2-D4"])

    def test_aborted_cell_never_passes(self):
        with self.assertRaisesRegex(ValueError, "incomplete matrix"):
            compare_cells({"D1": self.cells["D1"]})
        for key in self.cells:
            cells = dict(self.cells)
            cells[key] = {"error": "broken compiler", "accepted": False}
            self.assertFalse(compare_cells(cells)["accepted"])

    def test_three_way_comparison(self):
        for old, new, want in [(self.ok, self.ok, "unchanged-pass"), (self.bad, self.ok, "resolved"),
                               (self.ok, self.bad, "regression"), (self.bad, self.bad, "unchanged-gap"),
                               (self.bad, dict(self.bad, actual=["b"]), "changed-gap")]:
            self.assertEqual(classify(old, new), want)
        self.assertEqual(classify(self.ok, dict(self.ok, actual=0, expected=False)), "different-targets")

    def test_return_count_exit_code_stdout_and_errors(self):
        original = dict(code=0, out="1\t2\n", err="")
        left = dict(self.ok, actual=original, expected=original)
        for edit in (dict(code=1), dict(out="1\n"), dict(err="error")):
            self.assertEqual(classify(left, dict(left, actual=dict(original, **edit))), "regression")

    def test_probe_failures_do_not_become_semantic_diffs(self):
        old = dict(id="property.GRAPH-10", property="GRAPH-10", failures=[], status="PASS", checks=48)
        self.assertEqual(classify(old, dict(old, status="ERROR")), "probe-or-runner-error")
        self.assertEqual(classify(old, dict(old, checks=47)), "changed-coverage")

    def test_mismatched_reports_and_nonzero_exit(self):
        data = dict(binary="stable", filter="", mode="regression", successful=True,
                    results=[self.ok], counts={"PASS": 1})
        ids = [self.ok["id"]]
        validate_report(data, 0, "stable", ids, False)
        for edit in (dict(filter="only"), dict(results=[]), dict(counts={}), dict(binary="dev")):
            with self.assertRaises(ValueError):
                validate_report(dict(data, **edit), 0, "stable", ids, False)
        with self.assertRaises(ValueError):
            validate_report(data, 1, "stable", ids, False)
        with self.assertRaises(ValueError):
            validate_report(dict(data, successful=False), 1, "stable", ids, False)

    def test_one_snapshot_two_report_roots(self):
        started = Barrier(2, timeout=10)

        def isolate(path):
            path.mkdir()
            (path / "input").write_text("initial")

        def run(folder, binary):
            read_policy.assert_called_once()
            self.assertEqual((folder / "input").read_text(), "initial")
            self.assertFalse((folder / "report").exists())
            (folder / "input").write_text("changed by first runner")
            started.wait()
            (folder / "report").write_text(binary)
            return {"language.example": self.ok}

        with tempfile.TemporaryDirectory() as work, \
                patch("bootstrap.scripts.suite.suite_input", side_effect=isolate) as snapshot, \
                patch("bootstrap.scripts.suite.run_suite", side_effect=run), \
                patch("bootstrap.scripts.suite.read", return_value={"devOnly": {}}) as read_policy:
            root = Path(work)
            self.assertTrue(dual_suite(root, "stage0", "dev")["accepted"])
            read_policy.assert_called_once()
            snapshot.assert_called_once()
            self.assertEqual((root / "suite-stable/report").read_text(), "stage0")
            self.assertEqual((root / "suite-dev/report").read_text(), "dev")

    def test_dev_only_cannot_waive_a_dev_regression(self):
        old, new = {"test": self.bad}, {"test": self.ok}
        approved = dict(reason="new syntax", sha256=comparison_digest(self.bad, self.ok))
        policy = {"devOnly": {"test": approved}}
        self.assertTrue(compare_suites(old, new, policy)["accepted"])
        broken = {"test": dict(self.bad, status="ERROR")}
        self.assertFalse(compare_suites(broken, new, policy)["accepted"])
        self.assertFalse(compare_suites(old, new, {"devOnly": {}})["accepted"])
        new["test"] = dict(self.bad, status="REGRESSION")
        self.assertFalse(compare_suites(old, new, policy)["accepted"])
        with self.assertRaises(ValueError):
            compare_suites(old, {}, policy)
        with self.assertRaises(ValueError):
            compare_suites(old, new, {"devOnly": {"test": "missing observation digest"}})

    def test_reviews_require_the_exact_pair_and_a_supported_change(self):
        old = dict(id="property.example", property="example", checks=2, planned=2,
                   failures=["first", "second"], status="REGRESSION")
        new = dict(old, failures=["second"], status="KNOWN_GAP")
        review = dict(reason="fixed first assertion", sha256=comparison_digest(old, new))
        policy = {"devOnly": {"example": review}}

        def accepted(a, b):
            return compare_suites({"example": a}, {"example": b}, policy)["accepted"]

        self.assertTrue(accepted(old, new))
        self.assertFalse(accepted(old, dict(new, failures=["first"])))
        self.assertFalse(accepted(dict(old, checks=1), new))
        self.assertFalse(accepted(new, new))
        for before, after in ((self.ok, self.bad), (dict(self.bad, status="ERROR"), self.ok),
                              (self.bad, dict(self.ok, expected=["new goal"])),
                              (new, dict(new, checks=1))):
            review["sha256"] = comparison_digest(before, after)
            self.assertFalse(accepted(before, after))
