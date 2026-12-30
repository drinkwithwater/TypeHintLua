"""Controls for recursive template comparisons and bounded growth observations."""
from copy import deepcopy
import subprocess
import unittest
from unittest.mock import patch

from . import inst_recursive as recursive, replay


CODE = "INST-07"


class RecursiveInstanceTests(unittest.TestCase):
    def setUp(self):
        self.data = recursive.fixed()[CODE]
        self.samples = {s["id"]: s for s in self.data["samples"]}
        self.rows = {key: recursive.expected(s) for key, s in self.samples.items()}

    def test_ordered_argument_orbit_and_first_conflict(self):
        for key, values in (("node", ["Integer"]), ("flip-one", ["Integer"]),
                            ("flip-two", ["Integer", "String"]), ("flip-reversed", ["String", "Integer"])):
            row = self.rows[key]
            self.assertEqual(row["instance"], dict(values=values, back=1, shape="node"))
            self.assertEqual(row["reuse"], dict(callbacks=len(values), same=True))
            self.assertTrue(row["forward"] and row["reverse"])
        proof = recursive.comparisons(self.samples["flip-conflict"])
        for direction in ("forward", "reverse"):
            self.assertFalse(proof[direction]["holds"])
            self.assertEqual(proof[direction]["path"], ["next", "value"])

    def test_position_changes_and_second_return_item(self):
        for key, forward, reverse in (
            ("node-wide", True, False), ("cell", True, True), ("cell-wide", False, False),
            ("return", True, False), ("parameter", False, False),
            ("mixed", False, False), ("mixed-same", True, True)
        ):
            row = self.rows[key]
            self.assertEqual((row["forward"], row["reverse"]), (forward, reverse))
            self.assertEqual(row["tagged"], dict(forward=forward, reverse=reverse))
            self.assertEqual(row["repeatQuery"], row["tagged"])
        proof = recursive.comparisons(self.samples["mixed"])
        self.assertEqual(proof["forward"]["path"], ["rl", "apply", "param", "lr", "value"])

    def test_immediate_error_and_bounded_growth_are_separate(self):
        self.assertEqual(self.rows["immediate"],
                         dict(outcome="recursive build type", callbacks=1, unpublished=True))
        self.assertEqual(self.rows["wrapped"]["depths"], [0, 0, 0, 0])
        self.assertEqual(self.rows["growing"]["depths"], [0, 1, 2, 3])
        for key in ("wrapped", "growing"):
            self.assertEqual(self.rows[key]["trace"], dict(stop="limit", nodes=4, arguments=4,
                                                         wrappers=3, callbacks=4, transforms=3))
            self.assertNotIn("outcome", self.rows[key])
        with patch.object(recursive, "run_lua", return_value=self.rows) as host:
            self.assertEqual(replay.observe(CODE, recursive, self.data),
                             dict(checks=91, planned=91, failures=[]))
            host.assert_called_once_with("inst_recursive.lua", self.data, timeout=30)

    def test_cannot_extend_probe_or_change_templates_in_replay(self):
        for index, edit in ((-1, {"bound": 5}), (-2, {"bound": 0}), (-3, {"kind": "node"}),
                            (0, {"args": ["String"]}), (1, {"expansion": ["Integer"]}),
                            (2, {"script": "run.lua"}), (3, {"id": "another"})):
            changed = deepcopy(self.data)
            changed["samples"][index].update(edit)
            with patch.object(recursive, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe(CODE, recursive, changed)
            host.assert_not_called()
        for samples in ([], list(self.samples.values())[::-1], [self.samples["node"]] * 2):
            with self.assertRaises(ValueError):
                recursive.validate(CODE, dict(self.data, samples=samples))

    def test_truncated_observation_and_timeout_are_not_language_results(self):
        for fault in ("sample", "direction", "trace", "type", "prefix", "stop", "error", "edge", "limit"):
            rows = deepcopy(self.rows)
            if fault == "sample":
                del rows["node"]
            elif fault == "direction":
                del rows["mixed"]["tagged"]["forward"]
            elif fault == "trace":
                del rows["wrapped"]["trace"]["arguments"]
            elif fault == "type":
                rows["cell"]["repeatQuery"]["reverse"] = 1
            elif fault == "prefix":
                rows["growing"]["depths"].pop()
            elif fault == "stop":
                rows["wrapped"]["trace"]["stop"] = "timeout"
            elif fault == "error":
                rows["immediate"]["outcome"] = "callback budget"
            elif fault == "edge":
                rows["node"]["instance"]["back"] = 2
            else:
                rows["growing"]["trace"]["callbacks"] = 5
            with patch.object(recursive, "run_lua", return_value=rows), self.assertRaises(ValueError):
                replay.observe(CODE, recursive, self.data)
        with patch.object(recursive, "run_lua", side_effect=subprocess.TimeoutExpired("probe", 30)):
            with self.assertRaises(subprocess.TimeoutExpired):
                replay.observe(CODE, recursive, self.data)

    def test_reject_incorrect_graph_direction_reuse_and_growth(self):
        rows = self.rows
        rows["flip-two"]["instance"]["back"] = 2
        rows["cell-wide"]["forward"] = True
        rows["mixed"]["tagged"]["forward"] = True
        rows["node"]["reuse"]["same"] = False
        rows["immediate"]["unpublished"] = False
        rows["growing"]["depths"] = [0] * 4
        rows["wrapped"]["trace"]["arguments"] = 1
        with patch.object(recursive, "run_lua", return_value=rows):
            result = replay.observe(CODE, recursive, self.data)
        self.assertEqual({f["id"] for f in result["failures"]}, {
            "flip-two/instance", "cell-wide/forward", "mixed/tagged", "node/reuse",
            "immediate/unpublished", "growing/depths", "wrapped/trace"})

    def test_reduction_keeps_recursive_obligations_and_repeat_failure(self):
        def fault(script, data, **kwargs):
            rows = {s["id"]: deepcopy(self.rows[s["id"]]) for s in data["samples"]}
            if "mixed" in rows:
                rows["mixed"]["tagged"]["forward"] = True
                rows["mixed"]["repeatQuery"]["reverse"] = True
            return rows

        with patch.object(recursive, "run_lua", side_effect=fault):
            parent = replay.observe(CODE, recursive, self.data)
            self.assertEqual(len(parent["failures"]), 2)
            reduced = replay.shrink(CODE, recursive, self.data, parent, 64)
            child, = reduced["reductions"]
            self.assertEqual(child["assertion"], "mixed")
            self.assertEqual(child["instance"]["samples"], [self.samples["mixed"]])
            self.assertEqual(child["result"]["checks"], 7)
            self.assertEqual(child["result"]["failures"], parent["failures"])
