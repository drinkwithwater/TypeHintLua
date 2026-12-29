"""Controls for recursive methods, generated signature histories and replay."""
from copy import deepcopy
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from . import graph_combined as combined, graph_generated as generated, graph_signatures as signatures
from . import replay, suite
from .test_graph_signatures import simulate


class CombinedTests(unittest.TestCase):
    def setUp(self):
        self.data = combined.fixed()["GRAPH-11"]
        self.observed = {s["id"]: combined.expected(s) for s in self.data["samples"]}

    def test_only_one_position_changes(self):
        expected = {"read": (True, True), "writable": (True, True), "require-write": (False, True),
                    "return-view": (True, True), "return-cell": (True, True), "widen-write": (True, False),
                    "late": (True, True), "late-widen": (True, False)}
        for key, (args, ret) in expected.items():
            row = self.observed[key]
            self.assertEqual((row["args"], row["returns"]), (args, ret))
            self.assertEqual([row[k] for k in ("signature", "object", "again")], [args and ret] * 3)
        self.assertNotIn("object", self.observed["cycle"])
        self.assertEqual(combined.expected_count(self.data), 58)

    def test_failing_combinations_are_identified_by_stage(self):
        self.observed["late-widen"]["again"] = True
        self.observed["read"]["receiver"] = False
        self.observed["require-write"]["args"] = True
        self.observed["cycle"].update(clean=False, unpublished=False)
        with patch.object(combined, "run_lua", return_value=self.observed):
            result = replay.observe("GRAPH-11", combined, self.data)
        self.assertEqual(set(replay.reduction_units("GRAPH-11", result["failures"])),
                         {"read", "require-write", "late-widen", "cycle"})
        self.assertEqual(len(result["failures"]), 5)

    def test_omitted_or_malformed_stage_is_an_error(self):
        for field in ("missing", "wrong-type", "unexpected"):
            rows = deepcopy(self.observed)
            if field == "missing":
                del rows["late"]["guard"]
            elif field == "wrong-type":
                rows["read"]["receiver"] = 1
            else:
                rows["cycle"]["returns"] = False
            with patch.object(combined, "run_lua", return_value=rows), self.assertRaises(ValueError):
                replay.observe("GRAPH-11", combined, self.data)
        self.data["samples"][0]["stage"] = "publish"
        with patch.object(combined, "run_lua") as host, self.assertRaises(ValueError):
            replay.observe("GRAPH-11", combined, self.data)
        host.assert_not_called()


class GeneratedSignatureTests(unittest.TestCase):
    def test_reproduce_and_check_declared_budgets(self):
        for seed, count, n in [(1729, 12, 3), (527, 120, 4), (22, 9, 1)]:
            data = generated.generate(random.Random(seed), count, n, n)
            self.assertEqual(data, generated.generate(random.Random(seed), count, n, n))
            generated.validate("GRAPH-12", data)
            suite.check_batch("GRAPH-12", data, dict(depth=n, width=n, count=count), False)
            self.assertEqual(generated.expected_count(data), 40 * count)
            evidence = generated.reference_report(data)
            self.assertEqual(set(evidence["shapes"]), set(signatures.SHAPES))
            self.assertGreaterEqual(evidence["renamings"], 4)
            self.assertGreater(evidence["failedDirections"], 0)
            for s in data["samples"]:
                if generated.values(s["left"]) == generated.values(s["right"]):
                    for d in ("lr", "rl"):
                        self.assertTrue(evidence["proofs"][s["id"]][d]["holds"])

    def test_generation_bounds_and_topology_checked_before_host(self):
        data = generated.generate(random.Random(1729), 4, 3, 3)
        for failure in ("width", "depth", "cycle", "edge", "root", "order", "unknown", "sessions"):
            request = deepcopy(data)
            sample = request["samples"][0]
            if failure in ("depth", "width"):
                sample.update(left=signatures.cycle(*["Integer"] * 3), right=signatures.cycle(*["Number"] * 3))
                with self.assertRaisesRegex(ValueError, "bounds"):
                    width, depth = (1, 3) if failure == "width" else (3, 1)
                    suite.check_batch("GRAPH-12", request, dict(depth=depth, width=width, count=4), False)
                continue
            if failure == "edge":
                sample["right"]["nodes"][0]["edge"] = 0
            elif failure == "root":
                sample["left"]["root"] = True
            elif failure == "order":
                request["samples"].reverse()
            elif failure == "sessions":
                request["sessions"].pop()
            elif failure == "unknown":
                sample["shape"] = "call arbitrary hint"
            else:
                sample.update(left=signatures.cycle("Integer", "Number"),
                              right=signatures.cycle("Integer", "Number", end=2))
            with patch.object(signatures, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("GRAPH-12", generated, request)
            host.assert_not_called()

    def test_shrink_keeps_both_directions_cycle_and_repeat_failure(self):
        data = generated.generate(random.Random(819), 4, 3, 3)
        graph = signatures.cycle(*["Integer"] * 4, end=4)
        data["samples"][2] = signatures.pair("s3", "mixed", graph, deepcopy(graph))

        def fault(script, request):
            batches = simulate(script, request)
            if "s3" in batches[4]:
                batches[4]["s3"]["queries"][2]["record"] = False
                batches[4]["s3"]["queries"][3]["fn"] = False
            return batches

        with patch.object(signatures, "run_lua", side_effect=fault), tempfile.TemporaryDirectory() as tmp:
            original = replay.observe("GRAPH-12", generated, data)
            child, = replay.shrink("GRAPH-12", generated, data, original, 30)["reductions"]
            sample, = child["instance"]["samples"]
            self.assertEqual(len(sample["left"]["nodes"]), 1)
            self.assertEqual(generated.invariant(sample), generated.invariant(data["samples"][2]))
            self.assertEqual(child["result"]["failures"], original["failures"])
            self.assertEqual(child["result"]["checks"], 40)
            parent = dict(version=1, property="GRAPH-12", instance=data, result=original)
            saved = dict(parent, parent=replay.save(parent, Path(tmp)).name, assertion="s3",
                         instance=child["instance"], result=child["result"])
            registry = suite.registry()[0]
            loaded = replay.load_record(replay.save(saved, Path(tmp)), registry)
            self.assertEqual(replay.observe("GRAPH-12", generated, loaded["instance"]), loaded["result"])
            saved["result"].update(checks=39, planned=39)
            with self.assertRaisesRegex(ValueError, "count"):
                replay.load_record(replay.save(saved, Path(tmp)), registry)

    def test_cannot_shorten_a_negative_conflict_path(self):
        data = generated.generate(random.Random(819), 1, 3, 3)
        a = signatures.cycle("Integer", "Integer", "Integer", end=3)
        b = signatures.cycle("Integer", "Integer", "Number", end=3)
        data["samples"] = [signatures.pair("s1", "param", a, b)]
        self.assertEqual(list(generated.candidates(data)), [])
