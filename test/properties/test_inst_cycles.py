"""Counterexamples for non-root cycles, truncation and replay evidence."""
from copy import deepcopy
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from harness.catalog import ROOT
from . import inst_cycles as cycles, inst_recursive, replay, suite


def observations(data):
    rows = {}
    for sample in data["samples"]:
        facts = cycles.expected(sample)
        trace = dict(callbacks=1, same=True)
        if sample["kind"] == "prefix":
            del facts["common"]
            trace = dict(short=3, long=6)
        if sample["kind"] == "blocked":
            trace = dict(callbacks=2)
        # Model assertions are independent even if two stages expect equal answers.
        rows[sample["id"]] = dict(facts=json.loads(replay.canonical(facts)), trace=trace)
    return rows


class InstanceCycleTests(unittest.TestCase):
    def setUp(self):
        self.data = cycles.fixed()["INST-15"]
        self.by_id = {s["id"]: s for s in self.data["samples"]}

    def test_stem_periods_and_direction_changes(self):
        for name, length, end in (("stem", 2, 2), ("two", 2, 1), ("three", 3, 1),
                                  ("collapse", 1, 1), ("twice", 2, 1)):
            graph = cycles.orbit(self.by_id[name])
            self.assertEqual((len(graph["values"]), graph["back"]), (length, end))
        for name, forward, reverse in (("stem", True, True), ("stem-wrong-root", False, False),
                                       ("stem-wide", True, False), ("negative-cell", False, False),
                                       ("negative-param", False, False), ("negative-ret", True, False),
                                       ("third-position", False, True)):
            self.assertEqual(cycles.expected(self.by_id[name])["first"],
                             dict(forward=forward, reverse=reverse))

    def test_equal_unrolling_and_different_future(self):
        original = cycles.orbit(self.by_id["two"])
        twice = dict(original, values=original["values"] * 2)
        self.assertTrue(cycles.same_sequence(original, twice))
        self.assertFalse(cycles.same_sequence(original, dict(twice, back=2)))
        self.assertFalse(cycles.same_sequence(original, dict(twice, shape="cell")))

    def test_growth_cannot_be_inferred_from_first_three_positions(self):
        for a, b in (("stable", "late"), ("grow", "plateau")):
            x, y = (cycles.expected(self.by_id[k]) for k in (a, b))
            self.assertEqual(x["short"], y["short"])
            self.assertNotEqual(x["long"], y["long"])
        rows = observations(self.data)
        rows["late"]["facts"]["long"][1] = 1
        rows["stem"]["facts"]["repeated"]["back"] = 1
        rows["positive-param"]["facts"]["tagged"]["reverse"] = False
        rows["pure-loop"]["facts"]["unpublished"] = False
        with patch.object(cycles, "run_lua", return_value=rows):
            result = replay.observe("INST-15", cycles, self.data)
        self.assertEqual(result["checks"], 136)
        self.assertEqual({f["id"] for f in result["failures"]},
                         {"late/long", "late/common", "stem/repeated", "positive-param/tagged",
                          "pure-loop/unpublished"})

    def test_missing_steps_and_invalid_edges_cannot_pass(self):
        for name, stage, replacement in (("three", "first", {}), ("grow", "short", [0, 1]),
                                         ("stem", "instance", dict(shape="node", values=["String"], back=2)),
                                         ("stem", "warm", dict(forward=1, reverse=False))):
            rows = observations(self.data)
            rows[name]["facts"][stage] = replacement
            with patch.object(cycles, "run_lua", return_value=rows), self.assertRaises(ValueError):
                replay.observe("INST-15", cycles, self.data)
        self.data["samples"][-1]["bound"] = 999
        with patch.object(cycles, "run_lua") as host, self.assertRaises(ValueError):
            replay.observe("INST-15", cycles, self.data)
        host.assert_not_called()

    def test_seeded_domains_have_witnesses_and_controls(self):
        for count, seed, limit in ((12, 1729, 3), (120, 527, 4), (12, 42, 1)):
            data = cycles.generate(random.Random(seed), count, limit, limit)
            self.assertEqual(data, cycles.generate(random.Random(seed), count, limit, limit))
            cycles.validate("INST-17", data)
            report = cycles.reference_report(data)
            self.assertEqual(set(report["shapes"]), set(cycles.SHAPES))
            self.assertEqual(len(report["histories"]), 4)
            self.assertTrue(0 < report["conflicts"] < 2 * count)
            self.assertEqual(bool(report["nonRoot"]), limit > 1)
            for sample in data["samples"]:
                cycles.check_bounds(sample, limit, limit)

    def test_generated_histories_reject_unbounded_or_injected_steps(self):
        original = cycles.generate(random.Random(527), 4, 4, 4)
        for edit in (dict(back=False), dict(back=0), dict(args=["Integer"]*5), dict(shape="script"),
                     dict(kind="prefix"), dict(reverse=1), dict(id="s999"), dict(body="extra")):
            data = deepcopy(original)
            data["samples"][0].update(edit)
            with patch.object(cycles, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("INST-17", cycles, data)
            host.assert_not_called()
        with self.assertRaises(ValueError):
            cycles.check_bounds(original["samples"][1], 1, 1)

    def test_reduction_preserves_period_and_warm_only_failure(self):
        row = cycles.sample("s1", "rotate", ["Integer", "String"]*2,
                            ["Integer", "String"], shape="mixed", manual=True)
        data = dict(plan="generated-instance-orbits", samples=[row])

        def fault(_, data, **kwargs):
            rows = observations(data)
            rows["s1"]["facts"]["warm"]["reverse"] = False
            return rows

        with patch.object(cycles, "run_lua", side_effect=fault):
            result = replay.observe("INST-17", cycles, data)
            child, = replay.shrink("INST-17", cycles, data, result, 16)["reductions"]
        reduced, = child["instance"]["samples"]
        self.assertEqual(reduced, dict(row, args=["Integer", "String"]))
        self.assertEqual(child["result"]["failures"], result["failures"])

    def test_implementation_drift_is_distinguishable_from_semantic_failure(self):
        code = "INST-07"
        data = inst_recursive.fixed()[code]
        rows = {s["id"]: inst_recursive.expected(s) for s in data["samples"]}
        rows["node"]["reuse"].update(same=False, callbacks=2)
        rows["mixed"]["tagged"]["forward"] = True
        case = suite.PropertyCase(code, suite.registry()[0][code], data, None, None, True, 0)
        with patch.object(inst_recursive, "run_lua", return_value=rows), patch.object(
                suite, "save", return_value=ROOT / "test.json"), patch.object(
                suite, "binary_digest", return_value="test"), self.assertRaises(AssertionError):
            case.runTest()
        self.assertEqual(case.observation["status"], "REGRESSION")
        self.assertEqual(len(case.observation["implementationChecks"]), 15)
        self.assertEqual(case.observation["implementationDrift"], ["node/reuse"])
        self.assertEqual(case.observation["semanticFailures"], ["mixed/tagged"])

    def test_versioned_trace_cannot_authorize_or_mask_results(self):
        code = "INST-15"
        catalog = suite.registry()[0]
        rows = observations(self.data)
        with patch.object(cycles, "run_lua", return_value=rows):
            original = replay.observe(code, cycles, self.data)
        with patch.object(suite, "binary_digest", return_value="test"):
            record = suite.report_record(code, self.data, None, original)
        self.assertEqual(record["version"], 2)
        with tempfile.TemporaryDirectory() as folder:
            def load(item):
                return replay.load_record(replay.save(item, Path(folder)), catalog)
            saved = load(record)
            self.assertEqual(saved, record)
            for key in ("trace", "count", "downgrade", "stripped", "missing"):
                changed = deepcopy(record)
                if key == "trace":
                    changed["result"].pop("trace")
                elif key == "count":
                    changed["result"]["trace"]["grow"]["long"] = 7
                elif key in ("downgrade", "stripped"):
                    changed["version"] = 1
                    if key == "stripped":
                        del changed["result"]["trace"]
                else:
                    del changed["result"]["trace"]["two"]
                with self.assertRaises(ValueError):
                    load(changed)
        rows["stem"]["trace"]["same"] = False
        case = suite.PropertyCase(code, catalog[code], self.data, None, None, True, 0, saved)
        with patch.object(cycles, "run_lua", return_value=rows), patch.object(
                suite, "save", return_value=ROOT / "test.json"), patch.object(
                suite, "binary_digest", return_value="test"):
            case.runTest()
        self.assertTrue(case.observation["reproduced"])
        self.assertFalse(case.observation["traceMatches"])
        self.assertEqual(case.observation["status"], "PASS")
