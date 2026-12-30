"""Exercise the evaluation oracle independently of the current gap records."""
from copy import deepcopy
import random
import subprocess
import unittest
from unittest.mock import patch

from . import replay, space_eval as ev


def passing(data):
    return {s["id"]: dict(facts=ev.expected(s), trace=dict(tasks=17, waiting=0))
            for s in data["samples"]}


class SpaceEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.fixed = ev.fixed()

    def observe(self, data, rows):
        with patch.object(ev, "run_lua", return_value=rows):
            return replay.observe(data["plan"], ev, data)

    def test_each_stage_detects_its_own_mutation(self):
        # An observation-only trace must never replace an executable assertion.
        faults = [
            ("07", "publication-3", "middle", "resolved", True),
            ("07", "publication-3", "after", "members", False),
            ("07", "publication-3", "early", None, 1),
            ("08", "recursive-3", "nodes", 1, dict(values=["String", "String"], nils=1, count=2)),
            ("08", "loop-3-reverse", "errors", 0, dict(
                file="[test]", line=2, column=1, severity=1, message="recursive build type")),
            ("08", "loop-1", "published", None, True),
            ("09", "template-3", "forward", 2, "Number"),
            ("09", "template-3", "direct", 1, ["String", "Integer", "Nil"]),
            ("09", "template-3", "swapped", 0, "Integer"),
            ("10", "effects-3", "calls", None, 2),
            ("10", "effects-3", "keys", None, 6),
            ("10", "effects-3", "before", None, 0),
            ("11", "failure-3", "atGate", None, 0),
            ("11", "failure-3", "finished", None, 0),
            ("11", "failure-3", "published", None, True),
            ("11", "failure-3", "independent", None, "Never"),
            ("12", "modules-3-reverse", "shared", None, 1),
            ("12", "modules-3", "loads", None, 2),
            ("12", "modules-3", "answers", 1, "String"),
        ]
        for code, name, stage, key, mutation in faults:
            with self.subTest(name=name, stage=stage):
                data = self.fixed["SPACE-" + code]
                rows = passing(data)
                target = rows[name]["facts"]
                if key is None:
                    target[stage] = mutation
                else:
                    target[stage][key] = mutation
                failure, = self.observe(data, rows)["failures"]
                self.assertEqual(failure["id"], name + "/" + stage)

    def test_unregistered_history_never_executes(self):
        code = "SPACE-09"
        rows = self.fixed[code]["samples"]
        for invalid in ([], rows[::-1], rows[:1]*2, [dict(rows[0], depth=True)],
                        [dict(rows[0], kind="effects")], [dict(rows[0], source="lua")]):
            with patch.object(ev, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe(code, ev, dict(plan=code, samples=invalid))
            host.assert_not_called()
        with patch.object(ev, "run_lua", side_effect=subprocess.TimeoutExpired("probe", 1)):
            with self.assertRaises(subprocess.TimeoutExpired):
                replay.observe(code, ev, self.fixed[code])

    def test_static_and_generated_shape_checks(self):
        for code, data in self.fixed.items():
            result = self.observe(data, passing(data))
            self.assertEqual(result["checks"], ev.expected_count(data))
            self.assertEqual(result["failures"], [])
            for child in ev.candidates(data):
                ev.validate(code, child)
        for depth, width in ((1, 1), (2, 4), (4, 2), (4, 4)):
            args = 120, depth, width
            batch = ev.generate(random.Random(527), *args)
            self.assertEqual(batch, ev.generate(random.Random(527), *args))
            ev.validate(ev.GENERATED, batch)
            self.assertEqual({s["kind"] for s in batch["samples"]}, set(ev.KINDS))
            for s in batch["samples"]:
                ev.check_bounds(s, depth, width)
                for child in ev.candidates(dict(batch, samples=[s])):
                    ev.validate(ev.GENERATED, child)
                    self.assertLess(len(child["samples"][0]["steps"]), len(s["steps"]))
                    self.assertEqual(ev.expected(child["samples"][0]), ev.expected(s))
        first = batch["samples"][0]
        for field, value in (("depth", 5), ("width", 0), ("insert", "bad"),
                             ("steps", ["members", "alias"]), ("steps", []),
                             ("steps", ["members"] + ["relay"]*4), ("steps", True),
                             ("reverse", 1), ("kind", "failure"),
                             ("kind", "unknown"), ("id", "s01"), ("id", "s121")):
            sample = dict(first, **{field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                ev.validate(ev.GENERATED, dict(batch, samples=[sample]))

    def test_removing_forwarders_shrinks_a_single_generated_sample(self):
        data = ev.generate(random.Random(527), 1, 4, 4)
        data["samples"][0]["steps"] = ["members", "relay", "relay"]

        def injected(script, instance, timeout):
            rows = passing(instance)
            rows["s1"]["facts"]["middle"]["resolved"] = True
            return rows

        with patch.object(ev, "run_lua", side_effect=injected):
            original = replay.observe(ev.GENERATED, ev, data)
            child, = replay.shrink(ev.GENERATED, ev, data, original, 8)["reductions"]
        self.assertEqual(child["instance"]["samples"][0]["steps"], ["members"])
        self.assertEqual(child["result"]["failures"], original["failures"])

    def test_malformed_evidence_and_trace(self):
        data = self.fixed["SPACE-09"]
        key = "template-1"
        rows = passing(data)
        for role, stage, value in (("trace", "waiting", 19), ("trace", "tasks", True),
                                   ("facts", "calls", True), ("facts", "direct", []),
                                   ("facts", "forward", ["Nil"]), ("facts", "errors", [{}])):
            broken = deepcopy(rows)
            broken[key][role][stage] = value
            with self.subTest(stage=stage), self.assertRaises(ValueError):
                self.observe(data, broken)
        rows[key]["trace"]["tasks"] = 23
        self.assertFalse(self.observe(data, rows)["failures"])
        del rows[key]["facts"]["calls"]
        with self.assertRaises(ValueError):
            self.observe(data, rows)

    def test_shrink_keeps_both_failed_terminal_observations(self):
        code = "SPACE-11"
        data = self.fixed[code]
        name = "failure-3-reverse"

        def injected(script, instance, timeout):
            self.assertEqual(script, "space_eval.lua")
            rows = passing(instance)
            if name in rows:
                rows[name]["facts"].update(failed=0, finished=0)
            return rows

        with patch.object(ev, "run_lua", side_effect=injected):
            original = replay.observe(code, ev, data)
            child, = replay.shrink(code, ev, data, original, 32)["reductions"]
        self.assertEqual(child["assertion"], name)
        self.assertEqual(child["instance"]["samples"], [data["samples"][-1]])
        self.assertEqual(child["result"]["failures"], original["failures"])
        self.assertEqual(len(original["failures"]), 2)
