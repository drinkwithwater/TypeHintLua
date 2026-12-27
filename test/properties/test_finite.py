"""Guard the scope, counters, oracle and reducer independently of the property registry."""
import json
import random
import unittest
from collections import Counter
from copy import deepcopy
from unittest.mock import patch

from . import finite


class FiniteOracleTests(unittest.TestCase):
    def test_coverage_includes_all_tagged_subsets_and_wide_types(self):
        cases = finite.fixed()
        closed = cases["FIN-01"]
        self.assertEqual(set(closed["atoms"]), {"nil", "false", "true", "int:1", "float:1.0", "str:"})
        legacy = {**closed, "plan": "all-subsets-pairs-triples"}
        finite.validate("FIN-01", legacy)
        self.assertEqual(finite.expected_count(legacy), 1_123_456)
        self.assertEqual(finite.enumeration(legacy), {
            "subsets": 64, "pairs": 4096, "triples": 262144, "mutualSubtypePairs": 64,
            "identityChains": 64, "equivalentChains": 64, "subtypeChains": 4096,
        })
        self.assertEqual(finite.expected_count(closed), 1_195_409)
        self.assertEqual(finite.enumeration(closed), {
            **finite.enumeration(legacy), "subtypePairs": 729, "properSubtypePairs": 665,
            "inhabitedProperSubtypePairs": 602, "commonUpperTriples": 15625,
            "commonLowerTriples": 15625, "inhabitedWitnessPairs": 3367,
            "neverCounterexamplePairs": 602, "overlapUnionRows": 4096,
        })
        wide = cases["FIN-02"]
        self.assertEqual(len(wide["samples"]), 20)
        self.assertEqual(finite.expected_count(wide), 680)
        self.assertEqual(finite.BOUNDS["float:1.0", "Integer"], ("Integer|float:1.0", ""))
        self.assertEqual(finite.BOUNDS["Boolean", "Truth"], ("Truth|false", "true"))

    @classmethod
    def setUpClass(cls):
        # A small real observation keeps these fault injections independent of the oracle.
        cls.instance = {"plan": finite.POWER, "atoms": ["nil", "false", "int:1", "float:1.0"]}
        exprs, cls.reference, cls.names = finite._inputs(cls.instance)
        cls.observed = finite.run_lua("finite.lua", {
            "expressions": exprs, "exhaustive": True, "cross": True,
        })

    def test_real_table_detects_mutated_fields_and_incomplete_responses(self):
        instance, names, result = self.instance, self.names, deepcopy(self.observed)
        with patch.object(finite, "run_lua", return_value=result):
            self.assertEqual(finite.evaluate(instance), (finite.expected_count(instance), []))

        index = names.index("int:1") * len(names) + names.index("float:1.0")
        for group, number, op, bad in [
            ("binary", index, "identity", True),
            ("binary", index, "subtype", True),
            ("binary", index, "equivalent", True),
            ("binary", index, "overlap", True),
            ("binary", index, "join", "int:1"),
            ("binary", index, "meet", "int:1"),
            ("binary", index, "kind", "overlap"),
            ("binary", index, "closed", False),
            ("unary", names.index("false|nil"), "projectionsClosed", False),
            ("unary", names.index("false|nil"), "notnil", ""),
            ("unary", names.index("false|nil"), "truthy", "false"),
            ("unary", names.index("false|nil"), "falsy", "nil"),
        ]:
            with self.subTest(op=op):
                corrupt = deepcopy(result)
                corrupt[group][number][op] = bad
                with patch.object(finite, "run_lua", return_value=corrupt):
                    count, failures = finite.evaluate(instance)
                self.assertEqual(count, 9 * 16 + 10 * 16**2)
                self.assertEqual(len(failures), 1)
                self.assertTrue(finite.can_block(instance, count, failures))
                self.assertFalse(finite.can_block(instance, count - 1, failures))
                failure = failures[0]
                self.assertTrue(failure["id"].startswith(op + "/"))
                self.assertEqual(failure["actual"], bad)
                self.assertNotEqual(failure["expected"], failure["actual"])

        # Independently exercise the composition stage with an in-domain but
        # inconsistent table. A law checker that re-derived unions would miss it.
        corrupt = deepcopy(result)
        corrupt["binary"][index]["join"] = "int:1"
        _, broken = self._compose(corrupt)
        ops = {key.split("/", 1)[0] for key in broken}
        self.assertTrue({"union-commutative", "union-associative", "union-distributes",
                         "union-upper-bound", "union-monotone"} <= ops)
        wider = names.index("int:1") * len(names) + names.index("int:1|nil")
        corrupt["binary"][wider].update(join="int:1", meet="int:1|nil")
        _, broken = self._compose(corrupt)
        for op in ("subtype-union", "subtype-intersection", "intersection-lower-bound"):
            self.assertIn(f"{op}/int:1/int:1|nil", broken)
        self.assertIn("intersection-monotone/int:1/false|int:1", broken)

        result["binary"].pop()
        with patch.object(finite, "run_lua", return_value=result):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                finite.evaluate(instance)

    def test_legacy_replay_and_valid_blocking_reasons(self):
        instance = {**self.instance, "plan": "all-subsets-pairs-triples"}
        for smaller in finite.candidates(instance):
            self.assertEqual(smaller["plan"], instance["plan"])
            finite.validate("FIN-01", smaller)
        self.assertEqual(finite.evaluate(instance), (finite.expected_count(instance), []))
        count = 8 * 16 + 10 * 16**2
        base = {"id": "truthy/nil", "expected": "", "actual": "nil"}
        self.assertTrue(finite.can_block(instance, count, [base]))
        self.assertFalse(finite.can_block(instance, count, []))
        self.assertFalse(finite.can_block(self.instance, count, [base]))
        for bad in [
            {**base, "id": "truthy/absent"}, {**base, "id": "truthy/nil/false"},
            {**base, "expected": "false"}, {**base, "actual": ""},
            {"id": "projectionsClosed/nil", "expected": True, "actual": False},
            {"id": "overlap-nonempty/nil/false", "expected": False, "actual": True},
        ]:
            self.assertFalse(finite.can_block(instance, count, [base, bad]))

    def _compose(self, result):
        # Exercise composition directly. The public evaluator blocks it if
        # any input row disagrees with the independent model.
        counts = Counter()
        checks = finite._Checks()

        def record(op, operands, expected, actual):
            counts[op] += 1
            checks.compare(op, operands, expected, actual)

        table = finite._Tables(result["unary"], result["binary"])
        finite._laws(record, self.names, self.reference, table, cross=True)
        return counts, {failure["id"] for failure in checks.failures}

    def test_correlated_empty_meet_and_missing_edges_do_not_hide_witnesses(self):
        counts, broken = self._compose(self.observed)
        self.assertFalse(broken)
        for op, expected in {
            "subtype-transitive": 256, "subtype-union": 81, "subtype-intersection": 81,
            "union-monotone": 65, "intersection-monotone": 65, "overlap-monotone": 50,
            "union-least": 625, "intersection-greatest": 625, "overlap-union": 256,
            "inhabited-lower-bound": 175, "never-not-a-witness": 50,
        }.items():
            self.assertEqual(counts[op], expected, op)

        corrupt = deepcopy(self.observed)

        def pair(a, b):
            return corrupt["binary"][self.names.index(a) * len(self.names) + self.names.index(b)]

        left, right = "int:1|nil", "false|int:1"
        for a, b in ((left, right), (right, left)):
            pair(a, b).update(overlap=False, meet="", substitutedMeet="", kind="empty")
        with patch.object(finite, "run_lua", return_value=corrupt):
            count, errors = finite.evaluate(self.instance)
        self.assertTrue(finite.can_block(self.instance, count, errors))
        self.assertEqual(len(errors), 8)
        actual, broken = self._compose(corrupt)
        self.assertEqual(actual, counts)
        self.assertIn(f"inhabited-lower-bound/{left}/{right}/int:1", broken)
        self.assertIn(f"intersection-greatest/{left}/{right}/int:1", broken)
        self.assertIn(f"overlap-monotone/int:1/{left}", broken)
        self.assertIn("overlap-union/int:1/nil", broken)
        self.assertNotIn(f"overlap-nonempty/{left}/{right}", broken)
        self.assertNotIn(f"intersection-empty-payload/{left}/{right}", broken)

        pair("int:1", left)["subtype"] = False
        pair("nil", "false")["overlap"] = True
        pair("nil", "false")["kind"] = "exact"
        actual, broken = self._compose(corrupt)
        self.assertEqual(actual, counts)
        self.assertIn(f"subtype-transitive/int:1/int:1/{left}", broken)
        self.assertIn("never-not-a-witness/nil/false", broken)
        self.assertIn("intersection-empty-payload/nil/false", broken)
        self.assertIn("overlap-nonempty/nil/false", broken)

    def test_notnil_is_composed_on_the_measured_outputs(self):
        corrupt = deepcopy(self.observed)
        corrupt["unary"][self.names.index("false")]["notnil"] = ""
        _, broken = self._compose(corrupt)
        self.assertIn("notnil-cover/false", broken)
        self.assertIn("notnil-idempotent/false|nil", broken)
        self.assertIn("notnil-union/false/nil", broken)
        without_nil = {"plan": finite.POWER, "atoms": ["false"]}
        self.assertEqual(finite.evaluate(without_nil), (finite.expected_count(without_nil), []))

    def test_replay_and_shrinking_keep_inputs_bounded_and_stable(self):
        example = finite.generate(random.Random(702), 5, 3, 2)
        self.assertEqual(example, finite.generate(random.Random(702), 5, 3, 2))
        self.assertEqual(finite.expected_count(example), 5 * 34)
        cases = {**finite.fixed(), "FIN-03": example}
        for code, data in cases.items():
            serialized = json.dumps(data)
            finite.validate(code, json.loads(serialized))
            smaller = list(finite.candidates(data))
            self.assertTrue(smaller)
            for item in smaller:
                finite.validate(code, item)
                self.assertLess(len(json.dumps(item)), len(serialized))
            self.assertEqual(serialized, json.dumps(data))
        self.assertTrue(any(len(row["samples"]) == 5 for row in finite.candidates(example)))
        self.assertTrue(any(row["samples"][0]["id"] == "s2" for row in finite.candidates(example)))

    def test_replay_cannot_inject_code_or_exceed_limits(self):
        finite.validate("FIN-03", finite.generate(random.Random(0), 120, 4, 4))
        for args in [(121, 1, 1), (1, 5, 2), (1, 2, 5), (1, 0, 1), (False, 1, 1)]:
            with self.assertRaises(ValueError):
                finite.generate(random.Random(0), *args)
        sample = {"id": "s1", "left": ["int:1"], "right": ["nil"]}
        for samples in [[], [sample, sample], [sample] * 121,
                        [{**sample, "id": "s121"}], [{**sample, "left": []}],
                        [{**sample, "left": ["int:1"] * 5}], [{**sample, "right": [[[[["nil"]]]]]}],
                        [{**sample, "right": ["print(42)"]}], [{**sample, "left": [1.0]}]]:
            with self.assertRaises(ValueError):
                finite.validate("FIN-03", {"plan": finite.TREES, "samples": samples})
        with self.assertRaises(ValueError):
            finite.validate("FIN-02", finite.fixed()["FIN-01"])
        with self.assertRaises(ValueError):
            finite.validate("FIN-01", {"plan": finite.POWER, "atoms": ["nil", "nil"]})
