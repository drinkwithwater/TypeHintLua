"""Fault doubles for INST-11/12, independent of any permitted failures."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from . import inst_reuse as reuse, replay


def passing(data):
    defaults = {str: "Integer", int: 1, bool: False}
    return {s["id"]: dict(facts=reuse.expected(s),
                          trace={k: defaults[t] for k, t in reuse.trace_shape(s["kind"]).items()})
            for s in data["samples"]}


class ReuseTests(unittest.TestCase):
    def setUp(self):
        self.pairs, self.sessions = reuse.fixed().values()

    def observe(self, data, rows):
        code = "INST-11" if data["plan"] == "equivalent-arguments" else "INST-12"
        with patch.object(reuse, "run_lua", return_value=rows):
            return replay.observe(code, reuse, data)

    def test_product_checks_negative_positions_and_second_node(self):
        rows = passing(self.pairs)
        self.assertEqual(len(rows), 30)
        self.assertEqual(reuse.reference_report(self.pairs)["equivalentInputs"], 12)
        for context in reuse.CONTEXTS:
            with self.subTest(context=context):
                def directions(key):
                    row = rows[context+"-"+key]["facts"]
                    return row["lr"], row["rl"]
                self.assertEqual(directions("equal"), (True, True))
                self.assertEqual(directions("unroll"), (True, True))
                self.assertEqual(directions("other"), (False, False))
                self.assertEqual(directions("deep"), (False, False))
                expected = {"input": (True, False), "write": (False, False), "mixed": (False, False)}
                self.assertEqual(directions("wider"), expected.get(context, (False, True)))
        self.assertEqual(rows["tags-deep"]["facts"]["second"], "tags/cycle/Integer/String/String")
        self.assertEqual(self.observe(self.pairs, rows)["checks"], 300)

    def test_role_inversion_wrong_payload_and_warm_only_error(self):
        rows = passing(self.pairs)
        rows["input-wider"]["facts"]["lr"] = False
        rows["mixed-wider"]["facts"]["rl"] = True
        rows["write-wider"]["facts"]["rl"] = True
        rows["tags-deep"]["facts"]["second"] = "tags/cycle/Integer/String"
        rows["read-equal"]["facts"]["repeatQuery"][0] = False
        failures = self.observe(self.pairs, rows)["failures"]
        self.assertEqual({f["id"] for f in failures},
                         {"input-wider/lr", "mixed-wider/rl", "write-wider/rl",
                          "tags-deep/second", "read-equal/repeatQuery"})

    def test_trace_changes_do_not_strengthen_the_law(self):
        for data in (self.pairs, self.sessions):
            rows = passing(data)
            first = self.observe(data, deepcopy(rows))
            if data is self.pairs:
                rows["read-unroll"]["trace"].update(sameAfter=True, callbacks=2)
            else:
                rows["nested-identity"]["trace"]["step2"] = "String"
                rows["nested-table"]["trace"]["step3"] = "String"
                rows["nested-effect"]["trace"]["effect3"] = 3
                rows["capture-afterRead"]["trace"]["old"] = "String"
                rows["capture-during"]["trace"]["sameKey"] = "String"
                rows["delayed-equal"]["trace"]["sameFn"] = True
                rows["sealed-equal"]["trace"]["method"] = 4
            changed = self.observe(data, rows)
            self.assertNotEqual(first["trace"], changed["trace"])
            self.assertEqual(replay.comparisons(first), replay.comparisons(changed))
            self.assertFalse(changed["failures"])

    def test_templates_and_completed_seal_signatures_have_independent_checks(self):
        rows = passing(self.sessions)
        self.assertEqual(len(rows), 13)
        self.assertEqual(self.observe(self.sessions, rows)["checks"], 71)
        self.assertEqual(rows["sealed-distinct"]["facts"]["method"],
                         ["a/a/Integer/Integer", "a/a/String/String", "b/b/String/String"])
        self.assertEqual(rows["sealed-same"]["facts"]["method"],
                         ["a/a/Integer/Integer", "b/b/Integer/Integer"])
        self.assertEqual(rows["delayed-distinct"]["facts"]["pair"], ["Integer", "String"])
        rows["sealed-equal"]["facts"]["owners"][1] = "a"
        rows["sealed-distinct"]["facts"]["method"].pop()
        rows["delayed-same"]["facts"]["unpublished"] = False
        rows["delayed-distinct"]["facts"]["secondFn"][1] = "Integer"
        rows["capture-after"]["facts"]["old"] = False
        rows["capture-stable"]["facts"]["newTemplate"] = "String"
        rows["nested-effect"]["facts"]["step2"] = "String"
        errors = self.observe(self.sessions, rows)["failures"]
        self.assertEqual({e["id"] for e in errors},
                         {"sealed-equal/owners", "sealed-distinct/method", "delayed-same/unpublished",
                          "delayed-distinct/secondFn", "capture-after/old", "capture-stable/newTemplate",
                          "nested-effect/step2"})

    def test_incomplete_stages_and_invalid_trace_data_are_errors(self):
        for issue in ("stage", "count", "items", "type", "key", "empty", "label", "marker"):
            rows = passing(self.sessions)
            if issue == "stage":
                del rows["nested-table"]["facts"]["step2"]
            elif issue == "count":
                rows["delayed-distinct"]["trace"]["templateCalls"] = True
            elif issue == "items":
                rows["sealed-same"]["facts"]["payloads"].pop()
            elif issue == "type":
                rows["sealed-same"]["facts"]["results"][0] = False
            elif issue == "key":
                del rows["nested-identity"]["trace"]["effect1"]
            elif issue == "empty":
                del rows["capture-during"]
            elif issue == "label":
                rows["capture-afterRead"]["trace"]["firstRead"] = "unpublished"
            else:
                rows["sealed-equal"]["trace"]["fn"] = -1
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                self.observe(self.sessions, rows)

    def test_replay_controls_are_closed_and_ordered(self):
        for code, data in reuse.fixed().items():
            for mutation in ("repeat", "reverse", "inject", "empty", "changed"):
                attack = deepcopy(data)
                samples = attack["samples"]
                if mutation == "reverse":
                    samples.reverse()
                elif mutation == "repeat":
                    samples[1] = samples[0]
                elif mutation == "inject":
                    samples[0]["body"] = "foreign"
                elif mutation == "empty":
                    samples.clear()
                elif code == "INST-11":
                    samples[0]["right"] = ["String"]
                else:
                    samples[-1]["values"] = ["Integer"]
                with self.subTest(code=code, mutation=mutation), patch.object(reuse, "run_lua") as host:
                    with self.assertRaises(ValueError):
                        replay.observe(code, reuse, attack)
                    host.assert_not_called()

    def test_reduced_sessions_keep_bindings_directions_and_later_queries(self):
        def fault(_, data):
            rows = passing(data)
            if "write-wider" in rows:
                rows["write-wider"]["facts"].update(rl=True, repeatQuery=[False, True])
            if "sealed-distinct" in rows:
                row = rows["sealed-distinct"]["facts"]
                row["owners"][1] = "a"
                row["payloads"][2] = "Integer"
            return rows
        for code, data in reuse.fixed().items():
            with self.subTest(code=code), patch.object(reuse, "run_lua", side_effect=fault):
                original = replay.observe(code, reuse, data)
                reduction, = replay.shrink(code, reuse, data, original, 64)["reductions"]
                row, = reduction["instance"]["samples"]
                self.assertEqual(row["id"], reduction["assertion"])
                self.assertIn(row, data["samples"])
                self.assertEqual(reduction["result"]["failures"], original["failures"])
                self.assertEqual(len(original["failures"]), 2)
                self.assertEqual(reduction["result"]["checks"], 10 if code == "INST-11" else 6)
