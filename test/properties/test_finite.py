"""Guard the scope, counters, oracle and reducer independently of the property registry."""
import json
import random
import unittest
from copy import deepcopy
from unittest.mock import patch

from . import finite


class FiniteOracleTests(unittest.TestCase):
    def test_coverage_includes_all_tagged_subsets_and_wide_types(self):
        cases = finite.fixed()
        closed = cases["FIN-01"]
        self.assertEqual(set(closed["atoms"]), {"nil", "false", "true", "int:1", "float:1.0", "str:"})
        self.assertEqual(finite.expected_count(closed), 1_123_456)
        self.assertEqual(finite.enumeration(closed), {
            "subsets": 64, "pairs": 4096, "triples": 262144, "mutualSubtypePairs": 64,
            "identityChains": 64, "equivalentChains": 64, "subtypeChains": 4096,
        })
        wide = cases["FIN-02"]
        self.assertEqual(len(wide["samples"]), 20)
        self.assertEqual(finite.expected_count(wide), 680)
        self.assertEqual(finite.BOUNDS["float:1.0", "Integer"], ("Integer|float:1.0", ""))
        self.assertEqual(finite.BOUNDS["Boolean", "Truth"], ("Truth|false", "true"))

    def test_real_table_detects_mutated_fields_and_incomplete_responses(self):
        # A small real observation keeps these fault injections independent of the oracle.
        instance = {"plan": finite.POWER, "atoms": ["nil", "false", "int:1", "float:1.0"]}
        exprs, _, names = finite._inputs(instance)
        result = finite.run_lua("finite.lua", {"expressions": exprs, "exhaustive": True})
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
            ("unary", names.index("false|nil"), "notnil", ""),
            ("unary", names.index("false|nil"), "truthy", "false"),
            ("unary", names.index("false|nil"), "falsy", "nil"),
        ]:
            with self.subTest(op=op):
                corrupt = deepcopy(result)
                corrupt[group][number][op] = bad
                with patch.object(finite, "run_lua", return_value=corrupt):
                    count, failures = finite.evaluate(instance)
                self.assertEqual(count, 8 * 16 + 10 * 16**2)
                self.assertEqual(len(failures), 1)
                failure = failures[0]
                self.assertTrue(failure["id"].startswith(op + "/"))
                self.assertEqual(failure["actual"], bad)
                self.assertNotEqual(failure["expected"], failure["actual"])

        # Independently exercise the composition stage with an in-domain but
        # inconsistent table. A law checker that re-derived unions would miss it.
        corrupt = deepcopy(result["binary"])
        corrupt[index]["join"] = "int:1"
        broken = set()

        def compare(op, operands, left, right):
            if left != right:
                broken.add(op)

        finite._laws(compare, names, result["unary"], corrupt)
        self.assertTrue({"union-commutative", "union-associative", "union-distributes"} <= broken)

        result["binary"].pop()
        with patch.object(finite, "run_lua", return_value=result):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                finite.evaluate(instance)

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
