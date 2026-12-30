"""Cross-check both finite HS-10 evaluators, replay and regression boundaries."""
from copy import deepcopy
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from harness.runner import select
from . import replay, space_edits as edits, space_names, suite


class EditTests(unittest.TestCase):
    def test_negative_lookups_capture_and_reuse(self):
        data = edits.fixed()["SPACE-14"]
        result = replay.observe("SPACE-14", edits, data)
        self.assertEqual(result["failures"], [])
        self.assertEqual(result["checks"], 34)
        shadow = result["trace"]["shadow"]
        # Frame 2 shadows only the caller. Changing frame 1 then affects only capture.
        self.assertEqual(shadow[:3], [[1, 0, 6], [2, 5, 1], [3, 5, 1]])
        self.assertEqual(result["trace"]["capture"][-1], [6, 3, 0])
        self.assertEqual(edits.rebuild(data["samples"][1]["edits"], 1, 2),
                         {"0.1": [0, "String"], "1.1": [0, "String"],
                          "0.2": [0, "Boolean"], "1.2": [0, "Boolean"]})

    def test_no_tracking_of_misses_loses_new_definitions(self):
        query = edits.Environment.query

        def misses(env, frame, key):
            query(env, frame, key)
            coords = env.deps[f"{frame}.{key}"]
            coords.intersection_update({a for a in coords if env.table.get(a)})

        data = edits.fixed()["SPACE-14"]
        with patch.object(edits.Environment, "query", misses):
            observed = replay.observe("SPACE-14", edits, data)
        self.assertIn("shadow/2/lookup", [f["id"] for f in observed["failures"]])

    def test_old_publisher_fault_replays_and_shrinks(self):
        def stale(env, version, query, value):
            env.cache[query] = value

        data = edits.fixed()["SPACE-14"]
        with patch.object(edits.Environment, "publish", stale):
            observed = replay.observe("SPACE-14", edits, data)
            self.assertIn("shadow/1/late", [f["id"] for f in observed["failures"]])
            small = replay.shrink("SPACE-14", edits, data, observed, 32)["reductions"][0]
            self.assertEqual(small["instance"]["samples"], data["samples"][:1])
            self.assertTrue(all(f["id"].startswith("shadow/") for f in small["result"]["failures"]))

    def test_version_order_bounds_and_tampering(self):
        data = edits.generate(random.Random(527), 120, 4, 4)
        self.assertEqual(data, edits.generate(random.Random(527), 120, 4, 4))
        self.assertEqual(replay.observe("SPACE-15", edits, data)["failures"], [])
        for edit in ([False, 0, 1, "Integer"], [1, -1, 1, None], [1, 0, 8, None],
                     [1, 0, 1, "lua()"], [2, 0, 1, "String"]):
            altered = deepcopy(data)
            altered["samples"][0]["edits"][0] = edit
            with self.assertRaises(ValueError):
                edits.validate("SPACE-15", altered)
        traced = replay.observe("SPACE-14", edits, edits.fixed()["SPACE-14"])["trace"]
        traced["capture"][0][0] = True
        with self.assertRaises(ValueError):
            edits.validate_trace(edits.fixed()["SPACE-14"], traced)

    def test_reviewed_history_does_not_exempt_generation_or_children(self):
        args = SimpleNamespace(replay=None, generated_only=False, spec_strict=False, shrink=False,
                               generate=12, seed=1729, depth=3, width=3)
        code = "SPACE-06"
        fixed, = select(list(suite.examples(args)), code, True)
        args.generated_only = True
        generated, = select(list(suite.examples(args)), code, True)
        self.assertIsNone(generated.known)
        self.assertIsNone(fixed.generation)
        self.assertEqual(space_names.expected_count(fixed.instance), 122)
        self.assertEqual([s["events"] for s in fixed.instance["samples"]],
                         [s["events"] for s in generated.instance["samples"]])
        self.assertFalse(space_names.is_reviewed(generated.instance))
        observed = fixed.known["observed"]
        self.assertEqual(suite.classify(fixed.instance, observed, fixed.known), "KNOWN_GAP")
        child = next(space_names.candidates(fixed.instance))
        self.assertEqual(suite.classify(child, observed, fixed.known), "REGRESSION")
        with tempfile.TemporaryDirectory() as temp:
            missing = {"version": 1, "property": code, "instance": generated.instance}
            with self.assertRaises(ValueError):
                replay.load_record(replay.save(missing, Path(temp)), suite.registry()[0])
