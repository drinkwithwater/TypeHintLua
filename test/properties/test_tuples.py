"""Hand-derived answers, independent enumeration and faults in the tuple adapters."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from . import replay, suite, tuple_model as m, tuples
from .tuple_model import branch as row


class TupleModelTests(unittest.TestCase):
    def test_never_empty_sequence_nil_and_absence(self):
        self.assertEqual(len(set(m.universe())), 21)
        self.assertEqual(m.window([row("Never")], 2), set())
        self.assertEqual(m.window([row(tail="Never")], 2), {()})
        self.assertEqual(m.window([row("Nil")], 2), {("Nil",)})
        self.assertEqual(m.difference([row()], []), ())
        self.assertIsNone(m.difference([], [row()]))
        self.assertNotEqual(m.window([row("Integer")], 1), m.window([row("Number")], 1))
        self.assertFalse(m.accepts([row("Integer")], ("Float",)))
        self.assertFalse(m.accepts([row("Integer")], ("True",)))

    def test_caller_omission_is_separate_from_return_arity(self):
        slots = ["Integer", ["String", "Nil"]]
        self.assertTrue(m.accepts(m.param_domain(slots), ("Integer",)))
        self.assertFalse(m.accepts([row(*slots)], ("Integer",)))
        self.assertTrue(m.accepts([row(*slots)], ("Integer", "Nil")))
        self.assertFalse(m.accepts(m.param_domain(slots[::-1]), ("Integer",)))
        self.assertTrue(m.accepts(m.param_domain(slots[::-1]), ("Nil", "Integer")))

    def test_joint_coverage_and_crossed_values(self):
        split, both = [row("True"), row("False")], [row("Boolean")]
        for x, y in ((split, both), (both, split)):
            self.assertIsNone(m.difference(x, y))
        a = [row("True", "Integer"), row("False", "String")]
        b = [row("False", "Integer"), row("True", "String")]
        self.assertEqual(m.intersect(a, b), [])
        self.assertEqual(m.window(a + b, 2), m.window([row("Boolean", ["Integer", "String"])], 2))
        self.assertEqual(m.window(b, 2) - m.window(a, 2), {("True", "String"), ("False", "Integer")})

    def test_a_matching_window_is_not_a_tail_proof(self):
        mixed = [row(tail="Boolean")]
        uniform = [row(tail="True"), row(tail="False")]
        self.assertEqual(m.window(mixed, 1), m.window(uniform, 1))
        self.assertIn(m.difference(mixed, uniform), {("True", "False"), ("False", "True")})
        self.assertEqual(m.intersect(uniform[:1], uniform[1:]), [row()])
        self.assertEqual(m.window(m.intersect([row("Integer", tail="String")],
                                              [row("Integer", "String", tail="Boolean")]), 5),
                         {("Integer", "String")})

    def test_generated_overlaps_and_repeated_prefixes_against_membership(self):
        rng = random.Random(23491)
        alphabet = ("Nil", "True", "False")
        slots = (*alphabet, "Boolean", "Never", ["True", "Nil"])

        def family():
            return [row(*(rng.choice(slots) for _ in range(rng.randrange(3))),
                        tail=rng.choice((*slots, None))) for _ in range(rng.randint(1, 3))]

        for _ in range(80):
            a, b = family(), family()
            cap = max(len(r["items"]) for r in a + b) + max(1, sum("tail" in r for r in b))
            vectors = m.universe(alphabet, cap)
            x, y = ({v for v in vectors if m.accepts(rows, v)} for rows in (a, b))
            witness = m.difference(a, b)
            self.assertEqual(witness is None, x <= y)
            if witness is not None:
                self.assertIn(witness, x - y)
            self.assertEqual(m.window(m.intersect(a, b), cap), x & y)

    def test_finite_laws_require_actual_products_and_valid_premises(self):
        data = tuples.fixed()["TUP-02"]
        facts = tuples.reference_report(data)["laws"]
        self.assertEqual(facts["triples"], 16 ** 3)
        self.assertGreater(facts["chains"], 16)
        self.assertGreater(facts["replacementTriples"], 16 ** 2)
        with self.assertRaises(ValueError):
            m.laws([])
        with patch.object(m, "intersect", return_value=[]), self.assertRaises(ValueError):
            tuples.reference_report(data)

    def test_adjustment_retains_trailing_nils_only_in_expanded_positions(self):
        self.assertEqual(tuples.adjust([]), [[], ["Nil"], ["Nil", "Nil"], ["False"], ["Nil"], []])
        sequence = ["True", "Nil", "String"]
        self.assertEqual(tuples.adjust(sequence), [
            sequence, ["True"], ["True", "Nil"], ["False"] + sequence, ["True"] + sequence, sequence,
        ])


def observations(request):
    """Stand-in only for injecting faults into observation and replay handling."""
    return [{s["id"]: {**{side: m.snapshot(s[side], s.get(side + "Params", []))
                         for side in ("left", "right")},
                       "queries": [m.expected(s, d) for d in plan["query"]]}
             for s in request["samples"]} for plan in request["sessions"]]


class TupleAdapterTests(unittest.TestCase):
    def test_duplicate_context_cannot_replace_an_identical_observation(self):
        output = "".join(f"0\t{name}\t1\tinteger\n" for name in tuples.CONTEXTS)
        self.assertEqual(tuples.parse_runtime(output, 1), [[["Integer"]] * 6])
        for invalid in (output.replace("forward", "direct"), output.replace("0\t", "1\t"),
                        output.split("\n", 1)[1], output.replace("\t1\t", "\t2\t")):
            with self.assertRaises(ValueError):
                tuples.parse_runtime(invalid, 1)

    def test_warm_only_failure_must_not_shrink_to_cold_failure(self):
        data = tuples.generate(random.Random(1), 1, 3, 3)
        data["samples"][0]["left"] = [row("Integer", tail="String")]

        def unstable(_, request):
            sample = request["samples"][0]
            results = observations(request)
            queries = results[0]["s1"]["queries"]
            queries[2]["fn"] ^= True
            if "tail" not in sample["left"][0]:
                queries[0]["fn"] ^= True
            return results

        with patch.object(tuples, "run_lua", side_effect=unstable):
            result = replay.observe("TUP-06", tuples, data)
            child = replay.shrink("TUP-06", tuples, data, result, 32)["reductions"][0]
        self.assertEqual(child["assertion"], "s1")
        self.assertEqual(child["instance"]["samples"][0]["left"][0]["tail"], "String")
        self.assertEqual([f["id"] for f in child["result"]["failures"]], ["s1/0/2/lr"])

    def test_exact_semantics_permit_normalization_but_reject_column_merge(self):
        for name in ("merge", "duplicate", "absorbed", "third", "mixed", "cross"):
            s = next(s for s in tuples.fixed()["TUP-03"]["samples"] if s["id"] == name)
            x, y = [m.snapshot(s[k], []) for k in ("left", "right")]
            self.assertEqual(tuples.same_shape(x, y), name not in ("mixed", "cross"), name)
        a = m.snapshot([row("Integer", "Nil")], [])
        self.assertFalse(tuples.same_shape(a, m.snapshot([row("Integer")], [])))
        changed = deepcopy(a)
        changed["branches"][0]["next"] = ["Integer"]
        self.assertFalse(tuples.same_shape(a, changed))

    def test_constructor_failure_blocks_exactly_its_own_queries(self):
        data = tuples.fixed()["TUP-03"]
        actual = observations(tuples.probe(data))
        record = actual[0]["length"]
        record["left"] = tuples.ERROR
        with patch.object(tuples, "run_lua", return_value=actual):
            with self.assertRaises(ValueError):
                replay.observe("TUP-03", tuples, data)
            record.pop("queries")
            result = replay.observe("TUP-03", tuples, data)
            self.assertEqual((result["planned"], result["checks"]), (40, 38))
            self.assertEqual([f["id"] for f in result["failures"]], ["length/0/construct/left"])
            self.assertFalse(tuples.can_block(data, 36, result["failures"]))
            record["left"] = {"error": "still pending"}
            with self.assertRaises(ValueError):
                replay.observe("TUP-03", tuples, data)

    def test_omissions_or_wrong_order_are_not_a_successful_query(self):
        data = tuples.generate(random.Random(119), 4, 3, 3)
        for fault in ("missing", "repeat", "count", "direction", "waiting", "session"):
            observed = observations(tuples.probe(data))
            group = observed[1]["s2"]
            if fault == "missing":
                del observed[1]["s4"]
            elif fault == "repeat":
                group["queries"][2]["fn"] ^= True
            elif fault == "count":
                group["queries"].pop()
            elif fault == "direction":
                group["queries"][1]["ret"] ^= True
            elif fault == "waiting":
                group["queries"][0]["params"] = None
            else:
                observed.pop()
            with self.subTest(fault=fault), patch.object(tuples, "run_lua", return_value=observed):
                if fault in ("repeat", "direction"):
                    result = replay.observe("TUP-06", tuples, data)
                    self.assertEqual(len(result["failures"]), 1)
                    self.assertTrue(result["failures"][0]["id"].startswith("s2/1/"))
                else:
                    with self.assertRaises(ValueError):
                        replay.observe("TUP-06", tuples, data)

    def test_runtime_dropped_nil_and_group_reduction(self):
        data = tuples.fixed()["TUP-05"]

        def drop(values):
            result = [tuples.adjust(v) for v in values]
            for r in result:
                if r[0] == ["Integer", "Nil"]:
                    r[0] = ["Integer"]
            return result

        with patch.object(tuples, "runtime", side_effect=drop):
            bad = replay.observe("TUP-05", tuples, data)
            reduced = replay.shrink("TUP-05", tuples, data, bad, 20)
        self.assertEqual(len(reduced["reductions"]), 1)
        child = reduced["reductions"][0]
        self.assertEqual(child["instance"]["values"], [["Integer", "Nil"]])
        self.assertEqual(len(child["result"]["failures"][0]["actual"]), 6)

    def test_two_independent_failures_can_keep_different_controls(self):
        data = tuples.fixed()["TUP-02"]

        def observe(_, request):
            results = observations(request)
            for name in ("absent", "split"):
                if name in results[0]:
                    results[0][name]["queries"][1]["ret"] ^= True
            return results

        with patch.object(tuples, "run_lua", side_effect=observe):
            bad = replay.observe("TUP-02", tuples, data)
            shrunk = replay.shrink("TUP-02", tuples, data, bad, 32)
        self.assertEqual([[s["id"] for s in c["instance"]["samples"]] for c in shrunk["reductions"]],
                         [["absent"], ["split"]])

    def test_generated_bounds_replay_and_corruption(self):
        for depth, width in product((1, 4), repeat=2):
            args = (12, depth, width)
            data = tuples.generate(random.Random(527), *args)
            self.assertEqual(data, tuples.generate(random.Random(527), *args))
            tuples.validate("TUP-06", data)
            meta = dict(count=12, depth=depth, width=width)
            suite.check_batch("TUP-06", data, meta, False)
            for child in tuples.candidates(dict(data, samples=data["samples"][1:2])):
                tuples.validate("TUP-06", child)
                suite.check_batch("TUP-06", child, meta, True)
        with self.assertRaisesRegex(ValueError, "bounds"):
            suite.check_batch("TUP-06", data, dict(count=12, depth=1, width=1), False)
        data["samples"][0]["left"][0]["items"] = ["untrusted()"]
        with patch.object(tuples, "run_lua") as runner, self.assertRaises(ValueError):
            replay.observe("TUP-06", tuples, data)
        runner.assert_not_called()
        for code, damaged in (("TUP-05", {"plan": "adjust", "values": [["untrusted()"]]}),
                              ("TUP-01", {"plan": "members", "values": []})):
            with self.assertRaises(ValueError):
                tuples.validate(code, damaged)

    def test_blocked_record_requires_matching_constructor_evidence(self):
        registry, fixed, gaps = suite.registry()
        result = dict(checks=26, planned=40, failures=gaps["TUP-03"]["observed"], blocked="constructor")
        record = dict(version=1, property="TUP-03", instance=fixed["TUP-03"], result=result)
        with tempfile.TemporaryDirectory() as tmp:
            path = replay.save(record, Path(tmp))
            self.assertEqual(replay.load_record(path, registry), record)
            for invalid in (dict(result, checks=24), dict(result, planned=42),
                            dict(result, failures=result["failures"][:-1])):
                path = replay.save(dict(record, result=invalid), Path(tmp))
                with self.assertRaises(ValueError):
                    replay.load_record(path, registry)
