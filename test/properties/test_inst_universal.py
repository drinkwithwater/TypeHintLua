"""Fault injections for whole-family observations and used-instance obligations."""
from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import patch

from . import inst_universal as model, replay


def observed(suite):
    rows = {}
    for s in suite["samples"]:
        target = model.expected(suite, s)
        if suite["plan"] == "families":
            whole = dict(toLeft=False, toRight=False)
            row = dict(facts=target, trace=dict(same=False, assignment=[],
                                                before=whole, after=whole.copy()))
        else:
            n = len(target["signatures"])
            early = dict(total=n, ready=n, entered=0, finished=0)
            row = dict(used=dict(target, early=early))
            if "contrast" in s:
                row["contrast"] = dict(bodies=[], signatures=[], complete=True, diagnostics=[],
                                       early=dict(total=0, ready=0, entered=0, finished=0))
        rows[s["id"]] = row
    return rows


class Families(unittest.TestCase):
    def setUp(self):
        self.data = model.fixed()["INST-13"]
        self.samples = {s["id"]: s for s in self.data["samples"]}

    def test_domain_is_ordered_and_complete(self):
        self.assertEqual(len(self.samples), 7)
        for k, sample in self.samples.items():
            self.assertEqual([tuple(a) for a in sample["arguments"]],
                             list(product(("Integer", "Number", "String"), repeat=2 if k == "swapped" else 1)))
        self.assertEqual(model.expected_count(self.data), 108)

    def test_only_equal_instantiations_would_miss_the_counterexample(self):
        row = model.candidate(self.samples["swapped"])
        for direction in ("toLeft", "toRight"):
            self.assertFalse(row[direction]["holdsInDomain"])
            pairs = row[direction]["counterexamples"]
            self.assertEqual(len(pairs), 5)
            self.assertTrue(all(a != b for a, b in pairs))
            self.assertIn(["Integer", "String"], pairs)
        self.assertIn(["Integer", "Number"], row["toLeft"]["counterexamples"])
        self.assertNotIn(["Integer", "Number"], row["toRight"]["counterexamples"])

    def test_variance_does_not_use_whole_identity(self):
        rows = model.reference_report(self.data)["candidates"]
        for name in ("alias", "distinct", "rename", "input", "read", "write"):
            self.assertEqual(rows[name]["toRight"]["holdsInDomain"], name != "write")
            self.assertEqual(rows[name]["toLeft"]["holdsInDomain"], name in ("alias", "distinct", "rename"))

    def test_whole_policy_is_observed_but_pointwise_failure_is_checked(self):
        rows = observed(self.data)
        with patch.object(model, "run_lua", return_value=rows):
            original = deepcopy(replay.observe("INST-13", model, self.data))
            rows["input"]["trace"]["before"]["toRight"] = True
            changed = replay.observe("INST-13", model, self.data)
            self.assertNotEqual(original["trace"], changed["trace"])
            self.assertEqual(replay.comparisons(original), replay.comparisons(changed))
            rows["input"]["facts"]["p1/toRight"] = False
            result = replay.observe("INST-13", model, self.data)
            self.assertEqual([f["id"] for f in result["failures"]], ["input/p1/toRight"])

    def test_missing_or_untyped_point_is_an_execution_error(self):
        for edit in ("missing", "type", "shape", "trace"):
            rows = observed(self.data)
            sample = rows["swapped"]
            if edit == "missing":
                del sample["facts"]["p9/left"]
            elif edit == "type":
                sample["facts"]["p1/toLeft"] = 1
            elif edit == "shape":
                sample["facts"]["p2/right"]["params"] = []
            else:
                del sample["trace"]["after"]["toRight"]
            with patch.object(model, "run_lua", return_value=rows), self.assertRaises(ValueError):
                replay.observe("INST-13", model, self.data)

    def test_shrinking_does_not_discard_counterexamples_in_the_same_domain(self):
        def fault(_, trial):
            rows = observed(trial)
            if "swapped" in rows:
                rows["swapped"]["facts"]["p3/toRight"] = True
                rows["swapped"]["facts"]["p7/toLeft"] = True
            return rows
        with patch.object(model, "run_lua", side_effect=fault):
            original = replay.observe("INST-13", model, self.data)
            child, = replay.shrink("INST-13", model, self.data, original, 16)["reductions"]
            self.assertEqual(child["instance"]["samples"], [self.samples["swapped"]])
            self.assertEqual(child["result"]["checks"], 36)
            self.assertEqual(len(child["result"]["failures"]), 2)


class UsedApplications(unittest.TestCase):
    def setUp(self):
        self.data = model.fixed()["INST-14"]
        self.samples = {s["id"]: s for s in self.data["samples"]}

    def test_independent_branch_obligations(self):
        expected = model.reference_report(self.data)["stages"]
        self.assertEqual(expected["integer"]["diagnostics"], [])
        self.assertEqual([d["line"] for d in expected["first"]["diagnostics"]], [6])
        self.assertEqual([d["line"] for d in expected["second"]["diagnostics"]], [4])
        for name in ("both", "reversed", "again"):
            self.assertEqual([d["line"] for d in expected[name]["diagnostics"]], [4, 6])
        self.assertEqual(model.expected_count(self.data), 44)

    def test_only_actual_use_and_completion_are_obligations(self):
        rows = observed(self.data)
        rows["alias"]["contrast"] = deepcopy(rows["alias"]["used"])
        rows["integer"]["used"]["early"]["entered"] = 1
        rows["repeat"]["used"]["bodies"].append("String")
        with patch.object(model, "run_lua", return_value=rows):
            self.assertFalse(replay.observe("INST-14", model, self.data)["failures"])
            rows["alias"]["used"]["complete"] = False
            rows["repeat"]["used"]["diagnostics"] *= 2
            rows["reversed"]["used"]["bodies"].pop()
            rows["both"]["used"]["signatures"].pop()
            actual = replay.observe("INST-14", model, self.data)
            self.assertEqual({f["id"] for f in actual["failures"]},
                             {"alias/complete", "repeat/diagnostics", "reversed/bodies", "both/signatures"})

    def test_unobserved_timing_cannot_be_substituted_for_a_control(self):
        for edit in ("contrast", "count", "phase", "premature", "file"):
            rows = observed(self.data)
            sample = rows["callback"]
            if edit == "contrast":
                del sample["contrast"]
            elif edit == "count":
                sample["contrast"]["early"]["total"] = True
            elif edit == "phase":
                del sample["used"]["early"]["ready"]
            elif edit == "premature":
                sample["used"]["early"]["finished"] = 2
            else:
                sample["used"]["diagnostics"][0]["file"] = "wrong"
            with patch.object(model, "run_lua", return_value=rows), self.assertRaises(ValueError):
                replay.observe("INST-14", model, self.data)

    def test_shrink_keeps_used_history_and_its_contrast(self):
        def fault(_, trial):
            rows = observed(trial)
            if "callback" in rows:
                rows["callback"]["used"].update(diagnostics=[], bodies=[])
            return rows
        with patch.object(model, "run_lua", side_effect=fault):
            original = replay.observe("INST-14", model, self.data)
            child, = replay.shrink("INST-14", model, self.data, original, 16)["reductions"]
            self.assertEqual(child["instance"]["samples"], [self.samples["callback"]])
            self.assertIn("contrast", child["result"]["trace"]["callback"])
            self.assertEqual(child["result"]["checks"], 4)
            self.assertEqual(len(child["result"]["failures"]), 2)

    def test_replay_rejects_changed_control_or_extra_source_before_launch(self):
        for code in model.fixed():
            for edit in ("duplicate", "order", "domain", "program", "empty"):
                data = model.fixed()[code]
                rows = data["samples"]
                if edit == "duplicate":
                    rows.append(rows[0])
                elif edit == "order":
                    rows.reverse()
                elif edit == "domain":
                    rows[-1]["arguments" if code == "INST-13" else "types"].pop()
                elif edit == "program":
                    rows[0]["source"] = "unregistered"
                else:
                    rows.clear()
                with patch.object(model, "run_lua") as host, self.assertRaises(ValueError):
                    replay.observe(code, model, data)
                host.assert_not_called()
