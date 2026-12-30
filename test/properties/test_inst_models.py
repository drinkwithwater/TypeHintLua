"""Counterexamples for positional substitution, comparison and blocked queries."""
from copy import deepcopy
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from unittest.mock import patch
import unittest

from harness.catalog import TEST
from . import inst_relations as relations, inst_templates as templates, inst_tuples as results
from . import replay, suite, tuples


def rows(data):
    return {s["id"]: templates.expected(data, s) for s in data["samples"]}


class BindingTests(unittest.TestCase):
    def test_parameter_count_and_single_value(self):
        data = templates.fixed()["INST-01"]
        facts = rows(data)
        for key in ("fixed-0", "fixed-1", "fixed-3", "tail-0", "table", "exception"):
            self.assertIn("error", facts[key]["input"])
        self.assertEqual(facts["tail-1"]["input"], {"args": ["Integer"], "result": "Integer"})
        self.assertEqual(facts["tail-3"]["input"]["result"], "String")
        self.assertEqual(facts["empty"], facts["nil-first"])
        self.assertEqual(facts["nil-type"]["input"], {"result": "Nil"})
        self.assertEqual(facts["multi"]["input"], {"result": "Integer"})

    def test_inner_binder_and_use_sites(self):
        fixed = rows(templates.fixed()["INST-02"])
        self.assertEqual(fixed["inner"]["instance"], ["capture", "String", "Integer"])
        self.assertEqual(fixed["shadow"]["instance"],
                         ["capture", ["capture", ["fields", "Number", "Number"], "Integer"], "Integer"])
        self.assertEqual(fixed["repeat"]["swapped"], ["fields", "Number", "Number"])
        self.assertEqual(fixed["ignore"]["instance"], fixed["ignore"]["swapped"])
        self.assertEqual(sum(fixed[f"p{i}"]["instance"] != fixed[f"p{i}"]["swapped"]
                             for i in range(9)), 6)

    def test_swap_capture_and_warm_failures(self):
        data = templates.fixed()["INST-02"]
        got = rows(data)
        got["inner"]["instance"] = ["capture", "String", "String"]
        got["p1"]["permuted"] = got["p1"]["swapped"]
        got["p1"]["again"] = got["p1"]["swapped"]
        with patch.object(templates, "run_lua", return_value=got):
            result = replay.observe("INST-02", templates, data)
        self.assertEqual(result["checks"], 98)
        self.assertEqual({f["id"] for f in result["failures"]},
                         {"inner/instance", "p1/permuted", "p1/again"})

    def test_missing_stage_and_modified_controls(self):
        for code, data in templates.fixed().items():
            got = rows(data)
            got[data["samples"][0]["id"]].clear()
            with patch.object(templates, "run_lua", return_value=got), self.assertRaises(ValueError):
                replay.observe(code, templates, data)
            data["samples"][0]["args"].append("String")
            with patch.object(templates, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe(code, templates, data)
            host.assert_not_called()

    def test_deterministic_batches_with_active_premises(self):
        for seed, count, limit in ((1729, 12, 3), (527, 120, 4), (1, 8, 1)):
            data = templates.generate(random.Random(seed), count, limit, limit)
            templates.validate("INST-10", data)
            meta = dict(count=count, depth=limit, width=limit)
            suite.check_batch("INST-10", data, meta, False)
            self.assertEqual(data, templates.generate(random.Random(seed), count, limit, limit))
            report = templates.reference_report(data)
            self.assertEqual(set(report["contexts"]), set(templates.LAYERS))
            if limit > 1:
                self.assertGreater(report["distinguishable"], 0)
                self.assertLess(report["distinguishable"], count)
                self.assertGreater(report["repeated"], 0)

    def test_bounds_and_closed_description(self):
        data = templates.generate(random.Random(1729), 4, 3, 3)
        for update in ({"uses": [True]}, {"uses": [0]}, {"uses": [5]}, {"layers": ["code"]},
                       {"layers": ["node"] * 5}, {"args": ["Boolean"]}, {"id": "s0"}):
            invalid = deepcopy(data)
            invalid["samples"][0].update(update)
            with patch.object(templates, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("INST-10", templates, invalid)
            host.assert_not_called()
        with self.assertRaises(ValueError):
            suite.check_batch("INST-10", data, dict(count=4, width=1, depth=1), False)
        record = dict(version=1, property="INST-10", instance=dict(data, samples=data["samples"][1:]))
        with tempfile.TemporaryDirectory() as td, self.assertRaisesRegex(ValueError, "generator metadata"):
            replay.load_record(replay.save(record, Path(td)), suite.registry()[0])

    def test_generated_shrink_keeps_history_and_bindings(self):
        def fault(_, data):
            got = rows(data)
            if "s2" in got:
                got["s2"].update(forward=False, reverse=False)
            return got
        data = templates.generate(random.Random(527), 8, 4, 4)
        with patch.object(templates, "run_lua", side_effect=fault):
            original = replay.observe("INST-10", templates, data)
            child, = replay.shrink("INST-10", templates, data, original, 30)["reductions"]
        sample, = child["instance"]["samples"]
        for key in ("id", "uses", "layers"):
            self.assertEqual(sample[key], data["samples"][1][key])
        self.assertEqual(child["result"]["checks"], 7)
        self.assertEqual(child["result"]["failures"], original["failures"])

    def test_independent_failures_replay_from_file_in_fresh_process(self):
        # A deliberately faulty test double. A replay never supplies executable code.
        program = """
from properties import inst_templates as t, replay, suite
from unittest.mock import patch
from pathlib import Path
import sys
def fault(_, data):
    got = {s["id"]: t.expected(data, s) for s in data["samples"]}
    for k in ("multi", "nil-type"):
        if k in got:
            got[k]["input"]["result"] = "String"
    return got
with patch.object(t, "run_lua", side_effect=fault):
    code = "INST-01"
    path = Path(sys.argv[1])
    if path.is_dir():
        data = t.fixed()[code]
        raw = replay.observe(code, t, data)
        record = dict(version=1, property=code, instance=data, result=raw)
        parent = replay.save(record, path)
        for item in replay.shrink(code, t, data, raw, 64)["reductions"]:
            replay.save(dict(record, parent=parent.name, assertion=item["assertion"],
                             instance=item["instance"], result=item["result"]), path)
    else:
        record = replay.load_record(path, suite.registry()[0])
        raw = replay.observe(code, t, record["instance"])
        if raw != record["result"]:
            raise ValueError("changed fault")
        print(raw["checks"], len(raw["failures"]))
"""
        with tempfile.TemporaryDirectory() as td:
            def run(path):
                return subprocess.check_output([sys.executable, "-c", program, str(path)],
                                               cwd=TEST, text=True, timeout=30).strip()
            run(td)
            self.assertEqual(sorted(run(p) for p in Path(td).glob("*.json")), ["1 1", "1 1", "15 2"])


class InstanceRelationTests(unittest.TestCase):
    def test_matrix_has_both_directions_and_constant_controls(self):
        data = relations.fixed()["INST-05"]
        self.assertEqual(len(data["samples"]), 54)
        self.assertEqual(relations.reference_report(data)["coverage"],
                         {"read": 4, "input": 4, "output": 4, "write": 3, "both": 3, "constant": 9})
        expected = {s["id"]: relations.expected(s) for s in data["samples"]}
        self.assertEqual(expected["input-Integer-Number"]["again"], [True, False])
        self.assertEqual(expected["output-Integer-Number"]["again"], [False, True])
        self.assertTrue(expected["both-Integer-String"]["lr"]["nonempty"])
        self.assertTrue(expected["write-Integer-Number"]["lr"]["empty"])
        self.assertNotIn("nonempty", expected["output-Integer-String"]["lr"])

    def test_faults_distinguish_permissions_and_repeated_results(self):
        data = relations.fixed()["INST-05"]
        got = {s["id"]: relations.expected(s) for s in data["samples"]}
        got["write-Integer-Number"]["rl"]["include"] = True
        got["input-Integer-Number"]["again"].reverse()
        with patch.object(relations, "run_lua", return_value=got):
            result = replay.observe("INST-05", relations, data)
            self.assertEqual(len(result["failures"]), 2)
            del got["read-String-String"]["rl"]["members"]
            with self.assertRaises(ValueError):
                replay.observe("INST-05", relations, data)

    def test_substitution_can_create_overlapping_heads(self):
        samples = {s["id"]: s for s in results.expand(results.fixed()["INST-06"])["samples"]}
        self.assertEqual(samples["merge"]["left"][1]["items"], ["Integer", "String"])
        self.assertEqual(samples["before"]["left"][1]["items"], ["True", "String"])
        self.assertEqual(samples["variable"]["left"][0]["tail"], "String")
        self.assertEqual(samples["missing"]["left"][0]["items"][1], ["Nil", "String"])
        self.assertIsNotNone(tuples.model.difference(samples["missing"]["right"], samples["missing"]["left"]))
        self.assertIsNone(tuples.model.difference(samples["cover"]["right"], samples["cover"]["left"]))

    def test_replay_cannot_fabricate_completed_or_blocked_queries(self):
        registry, _, gaps = suite.registry()
        gap = gaps["INST-06"]
        record = dict(version=1, property="INST-06", instance=gap["instance"],
                      result=dict(checks=32, planned=36, failures=gap["observed"],
                                  blocked="Tuple construction failed. Dependent queries were not run."))
        with tempfile.TemporaryDirectory() as td:
            def load(obj):
                return replay.load_record(replay.save(obj, Path(td)), registry)
            self.assertEqual(load(record), record)
            for mode in ("too-few", "full", "reason", "query", "wrong-shape"):
                modified = deepcopy(record)
                result = modified["result"]
                if mode == "full":
                    result["checks"] = 36
                    del result["blocked"]
                elif mode == "too-few":
                    result["checks"] = 31
                elif mode == "query":
                    result["failures"][0]["id"] = "merge/0/0/lr"
                elif mode == "reason":
                    result["blocked"] = "unsupported"
                else:
                    result["failures"][-1]["expected"] = {}
                with self.subTest(mode=mode), self.assertRaises(ValueError):
                    load(modified)
