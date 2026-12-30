"""Generic invocation controls. The fabricated observations here only test the adapter."""
from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import patch

from . import inst_calls as calls, replay


class FunctionInstances(unittest.TestCase):
    def setUp(self):
        self.data = calls.fixed()["INST-03"]
        self.rows = {s["id"]: s for s in self.data["samples"]}

    def test_arity_is_separate_from_values_and_results(self):
        self.assertEqual(calls.expected_count(self.data), 15)
        for name in ("ordinary", "reverse", "dots-empty", "dots-extra"):
            self.assertEqual(calls.expected_diagnostics(self.rows[name]), [])
        for name in ("short", "long", "dots-short", "value1", "value2", "result1", "result2"):
            row = self.rows[name]
            line = calls.program(row).splitlines()[3]
            error, = calls.expected_diagnostics(row)
            position = {"result1": "x:", "result2": "y:"}.get(name, "swap@")
            self.assertEqual((error["line"], error["column"]), (4, line.index(position) + 1))
            message = ("template args num not enough" if name == "dots-short" else
                       "template args num not match" if name in ("short", "long") else "type not match")
            self.assertEqual(error["message"], message)

    def test_return_only_body_and_assignment_are_both_required(self):
        self.assertEqual(calls.expected_diagnostics(self.rows["only-integer"]), [])
        body, = calls.expected_diagnostics(self.rows["only-string"])
        self.assertEqual((body["line"], body["message"]), (2, "return match failed"))
        for key, line in (("valid-first", 4), ("invalid-first", 5)):
            actual, assignment = calls.expected_diagnostics(self.rows[key])
            self.assertEqual(actual, body)
            self.assertEqual((assignment["line"], assignment["message"]), (line, "type not match"))

    def test_edited_grammar_or_duplicate_is_rejected_before_checking(self):
        for change in ("types", "duplicate", "plan", "dots", "source"):
            trial = deepcopy(self.data)
            row = trial["samples"][0]
            if change == "types":
                row["types"][0] = "Integer>() print('untrusted')"
            elif change == "duplicate":
                trial["samples"].append(row)
            elif change == "plan":
                trial["plan"] = "methods"
            elif change == "dots":
                row["dots"] = 0
            else:
                row["source"] = "not a registered case"
            with patch.object(calls, "check_source") as checker, self.assertRaises(ValueError):
                replay.observe("INST-03", calls, trial)
            checker.assert_not_called()

    def test_independent_reductions_keep_every_diagnostic(self):
        answers = {calls.program(s): calls.expected_diagnostics(s) for s in self.rows.values()}
        answers[calls.program(self.rows["valid-first"])].pop()
        answers[calls.program(self.rows["result2"])] *= 2
        with patch.object(calls, "check_source", side_effect=answers.__getitem__):
            original = replay.observe("INST-03", calls, self.data)
            self.assertEqual(len(original["failures"]), 2)
            reduced = replay.shrink("INST-03", calls, self.data, original, 32)
            self.assertEqual(reduced["unprocessed"], 0)
            self.assertEqual(len(reduced["reductions"]), 2)
            for child in reduced["reductions"]:
                source, = child["instance"]["samples"]
                failure, = child["result"]["failures"]
                self.assertEqual(child["assertion"], source["id"] + "/diagnostics")
                self.assertIn(failure, original["failures"])
                self.assertEqual(child["result"]["checks"], 1)


class MethodInstances(unittest.TestCase):
    def setUp(self):
        self.data = calls.fixed()["INST-04"]
        self.samples = self.data["samples"]
        self.observed = {s["id"]: calls.method_expected(s) for s in self.samples}
        self.key = self.samples[0]["id"]

    def test_all_four_pairs_at_both_entry_points(self):
        self.assertEqual(calls.expected_count(self.data), 96)
        first = set()
        pairs = set(product(("a", "b"), ("Integer", "String")))
        for s in self.samples:
            order = s["calls"]
            first.add((order[0]["receiver"], order[0]["arg"], order[0]["syntax"]))
            for i, entry in enumerate(order[:4]):
                later = order[-1-i]
                self.assertNotEqual(later["syntax"], entry["syntax"])
                self.assertEqual((entry["receiver"], entry["arg"]), (later["receiver"], later["arg"]))
            self.assertEqual({(q["receiver"], q["arg"]) for q in order[:4]}, pairs)
            self.assertEqual(self.observed[s["id"]]["bodies"],
                             sorted(f"{a}/{a}/{t}/{t}" for a, t in pairs))
        self.assertEqual(len(first), 8)

    def test_missing_or_reordered_control_is_rejected_before_host(self):
        for change in ("receiver", "arg", "syntax", "drop", "order"):
            trial = deepcopy(self.data)
            order = trial["samples"][0]["calls"]
            if change == "drop":
                order.pop()
            elif change == "order":
                order.reverse()
            else:
                order[-1][change] = "unregistered"
            with patch.object(calls, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("INST-04", calls, trial)
            host.assert_not_called()

    def test_malformed_readback_is_an_execution_error(self):
        for change in ("empty", "slot", "missing", "label", "unknown", "diagnostics"):
            trace = deepcopy(self.observed)
            row = trace[self.key]
            if change == "empty":
                row["bodies"] = []
            elif change == "slot":
                row["repeat3"].pop()
            elif change == "missing":
                del row["first1"]
            elif change == "label":
                row["signatures"] = ["b/b/Number/Number"]
            elif change == "unknown":
                trace["unknown"] = row
            else:
                row["diagnostics"] = [{}]
            with patch.object(calls, "run_lua", return_value=trace), self.assertRaises(ValueError):
                replay.observe("INST-04", calls, self.data)

    def test_mixed_receiver_and_argument_changes_are_detected(self):
        row = self.observed[self.key]
        row["receivers"] = False
        row["bodies"] = sorted(["a/b/Integer/Integer", *row["bodies"][1:]])
        row["signatures"].pop()
        row["first1"] = ["a", "String"]
        with patch.object(calls, "run_lua", return_value=self.observed):
            result = replay.observe("INST-04", calls, self.data)
        self.assertEqual({f["id"] for f in result["failures"]},
                         {self.key + "/" + stage for stage in ("receivers", "bodies", "signatures", "first1")})

    def test_repeat_failures_preserve_both_directions_and_all_calls(self):
        self.observed[self.key]["repeat1"][0] = "other"
        self.observed[self.key]["repeat3"][1] = "other"

        def fault(script, data):
            self.assertEqual(script, "inst_calls.lua")
            return {s["id"]: self.observed[s["id"]] for s in data["samples"]}

        with patch.object(calls, "run_lua", side_effect=fault):
            original = replay.observe("INST-04", calls, self.data)
            reduced = replay.shrink("INST-04", calls, self.data, original, 16)
        self.assertEqual(len(original["failures"]), 2)
        child, = reduced["reductions"]
        self.assertEqual(child["assertion"], self.key)
        self.assertEqual(child["result"]["failures"], original["failures"])
        self.assertEqual(child["result"]["checks"], 12)
        self.assertEqual(child["instance"]["samples"], self.samples[:1])
