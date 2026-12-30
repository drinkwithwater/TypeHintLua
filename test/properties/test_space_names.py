"""Independent name-model examples, observation faults and replay boundaries."""
from copy import deepcopy
import random
import unittest
from unittest.mock import patch

from . import replay, space_names as names


def reference(data):
    return {s["id"]: names.expected(s) for s in data["samples"]}


class NameTests(unittest.TestCase):
    def test_reserving_does_not_change_lookup_and_definition_does(self):
        before = reference(names.fixed()["SPACE-02"])
        self.assertEqual(before["pending"]["e3"]["result"], "missing")
        self.assertEqual(before["pending"]["e3"]["slot"], "reserved")
        self.assertEqual(before["outer"]["e3"]["result"], "1")
        self.assertEqual(before["outer"]["e6"]["result"], "2")
        after = reference(names.fixed()["SPACE-03"])
        self.assertEqual(after["parentFirst"]["e4"]["result"], "1")
        self.assertEqual(after["parentFirst"]["e6"]["result"], "2")
        self.assertEqual(after["parentFirst"]["e7"]["result"], "1")
        self.assertEqual(after["nearest"]["e3"]["result"], "2")
        self.assertEqual(after["nearest"]["e6"]["result"], "3")

    def test_identity_side_effect_and_visibility_faults_are_failures(self):
        mutations = {
            "SPACE-01": [("identity", "e1", "pure", False), ("identity", "e5", "stable", False)],
            "SPACE-02": [("pending", "e3", "result", "1"), ("outer", "e4", "result", "2"),
                         ("completion", "localTemplate", None, False)],
            "SPACE-03": [("parentFirst", "e3", "result", "parent"), ("nearest", "e3", "result", "1")],
            "SPACE-04": [("single", "e2", "rhs", 2), ("closed", "e7", "result", "ok"),
                         ("alias", "sameComponent", None, False)],
            "SPACE-05": [("nestedRead", "implicit", None, True), ("nestedWrite", "access", None, "ok"),
                         ("shared", "sameMember", None, False), ("easy", "byKey", None, "Integer")],
        }
        for code, data in names.fixed().items():
            rows = reference(data)
            with self.subTest(code=code), patch.object(names, "run_lua", return_value=rows):
                self.assertFalse(replay.observe(code, names, data)["failures"])
                for sample, stage, field, replacement in mutations[code]:
                    if field is None:
                        rows[sample][stage] = replacement
                    else:
                        rows[sample][stage][field] = replacement
                result = replay.observe(code, names, data)
                self.assertEqual([f["id"] for f in result["failures"]],
                                 [s+"/"+k for s, k, _, _ in mutations[code]])

    def test_invalid_event_or_trace_cannot_be_replayed(self):
        data = names.generate(random.Random(23), 2, 1, 1)
        for event in ([1, "eval", 1, 1], [1, "put", True, 1], [2, "put", 1, 1],
                      [1, "close", 1, 0], [1, "bare", 2, 1], [1, "put", 1, 1, "x"]):
            invalid = deepcopy(data)
            invalid["samples"][0]["events"][0] = event
            with self.subTest(event=event), self.assertRaises(ValueError):
                names.validate(names.GENERATED, invalid)
        for bad in ("yes", 1, None):
            rows = reference(data)
            rows["s1"]["e1"]["stable"] = bad
            with self.assertRaises(ValueError):
                names.validate_trace(data, rows)
        mutated = names.fixed()["SPACE-02"]
        mutated["samples"][0]["events"].pop()
        with self.assertRaises(ValueError):
            names.validate("SPACE-02", mutated)
        rows = reference(data)
        del rows["s1"]["e1"]
        with self.assertRaises(ValueError):
            names.validate_trace(data, rows)

    def test_seed_limits_and_order_across_reductions(self):
        for depth, width in ((1, 1), (1, 4), (4, 1), (4, 4)):
            data = names.generate(random.Random(527), 120, depth, width)
            names.validate(names.GENERATED, data)
            self.assertEqual(data, names.generate(random.Random(527), 120, depth, width))
            for s in data["samples"]:
                names.check_bounds(s, depth, width)
            single = next(names.candidates(data))
            initial = single["samples"][0]["events"]
            for smaller in names.candidates(single):
                names.validate(names.GENERATED, smaller)
                events = smaller["samples"][0]["events"]
                self.assertEqual(len(events), len(initial)-1)
                self.assertEqual(events, [e for e in initial if e in events])

    def test_reduction_keeps_correlated_failures_and_their_premise(self):
        # The injected defect needs both the reservation and later definition.
        data = dict(samples=[names.scenario("s1", 1, 1, "local11 reserve11 put11 lookup11"),
                             names.scenario("s2", 1, 1, "bare11")])

        def faulty(_, batch):
            rows = reference(batch)
            for s in batch["samples"]:
                events = [op for _, op, _, _ in s["events"]]
                if "reserve" in events and "put" in events:
                    rows[s["id"]]["e2"]["stable"] = False
                    rows[s["id"]]["e3"]["key"] = 2
            return rows

        with patch.object(names, "run_lua", side_effect=faulty):
            old = replay.observe(names.GENERATED, names, data)
            reduced = replay.shrink(names.GENERATED, names, data, old, 32)["reductions"]
        self.assertEqual(len(reduced), 1)
        self.assertEqual(reduced[0]["assertion"], "s1")
        self.assertEqual(reduced[0]["result"]["failures"], old["failures"])
        self.assertEqual(reduced[0]["instance"]["samples"][0]["events"],
                         [[2, "reserve", 1, 1], [3, "put", 1, 1]])
