"""Independent examples and fault injection for the structural oracle."""
from copy import deepcopy
import json
import random
import unittest
from unittest.mock import patch

from . import structures


class StructureOracleTests(unittest.TestCase):
    def test_direction_table_and_intersection_witnesses(self):
        fixed = structures.fixed()
        records, signatures = fixed["STR-01"], fixed["STR-02"]
        self.assertEqual(structures.expected_count(records), 1741)
        self.assertEqual(structures.expected_count(signatures), 1117)
        pairs = {p["id"]: p for p in records["samples"] + signatures["samples"]}
        # The target is always on the left. In particular, only the callback
        # case has two nested contravariant parameter positions.
        expected = {
            (True, True): {"Point-reuse", "Pixel-reuse", "Point-copy", "Pixel-copy",
                           "write-copy", "same-signature"},
            (True, False): {"Point-Pixel", "read", "read-mutable", "nested-read",
                            "parameter", "combined", "second-parameter", "second-result",
                            "record-slots"},
            (False, True): {"result", "callback"},
            (False, False): {"write", "write-width", "conflict", "complement", "nested-write",
                             "nested-overlap", "opposed", "parameter-count", "return-count"},
        }
        self.assertEqual(pairs.keys(), set.union(*expected.values()))
        for directions, names in expected.items():
            for name in names:
                with self.subTest(name=name):
                    row = structures._expected(pairs[name])
                    self.assertEqual((row["lr.first"], row["rl.first"]), directions)
                    if name in ("complement", "nested-overlap"):
                        self.assertEqual(row["lr.kind"], "overlap")
                        witness = pairs[name]["witness"]
                        self.assertEqual(witness["kind"], "Struct")
                        for side in ("left", "right"):
                            self.assertTrue(structures.contains(pairs[name][side], witness))
                    elif any(directions):
                        self.assertEqual(row["lr.kind"], "exact")
                    elif pairs[name]["left"]["kind"] != "Fn":
                        self.assertEqual(row["lr.kind"], "empty")
        self.assertEqual(pairs["complement"]["witness"]["fields"],
                         {"x": "Integer", "color": "String"})

    def test_common_function_witness_requires_both_directions_and_all_three_types(self):
        instance = structures.fixed()["STR-04"]
        self.assertEqual(structures.expected_count(instance), 1)
        self.assertEqual(list(structures.candidates(instance)), [])
        for a, b in instance["query"]:
            self.assertFalse(structures.contains(instance[a], instance[b]))
            self.assertTrue(structures.contains(instance[a], instance["C"]))
        for data in (dict(instance, query=["AB"]), dict(instance, C=instance["A"]),
                     dict(instance, create=["A", "B"])):
            with self.assertRaises(ValueError):
                structures.validate("STR-04", data)
        expected = {k: dict(contains=False, acceptsC=True, overlap=True, nonempty=True)
                    for k in ("AB", "BA")}
        with patch.object(structures, "run_lua", return_value=expected):
            self.assertEqual(structures.evaluate(instance), (1, []))
        for direction in expected:
            for key in expected[direction]:
                changed = deepcopy(expected)
                changed[direction][key] = not changed[direction][key]
                with patch.object(structures, "run_lua", return_value=changed):
                    self.assertEqual(structures.evaluate(instance), (1, [
                        {"id": "common-witness", "expected": expected, "actual": changed}
                    ]))
        with patch.object(structures, "run_lua", return_value={"AB": expected["AB"]}):
            with self.assertRaises(ValueError):
                structures.evaluate(instance)

    def test_real_session_is_sensitive_to_direction_cache_and_alias_errors(self):
        # Get the data under test from the checker, independent of Python's oracle.
        instance = structures.generate(random.Random(41), 6, 3, 3)
        rows = structures.run_lua("structures.lua", instance)
        with patch.object(structures, "run_lua", return_value=rows):
            self.assertEqual(structures.evaluate(instance), (structures.expected_count(instance), []))
            for sample, key in [("s1", "sameObject"), ("s1", "cold.lr"),
                                ("s1", "published.rl"), ("s1", "lr.first"),
                                ("s1", "rl.repeat"), ("s1", "rl.walk"),
                                ("s2", "lr.params"), ("s3", "lr.equal"),
                                ("s4", "rl.returns"), ("s5", "lr.kind"),
                                ("s5", "rl.witness"), ("s6", "lr.matchesSource")]:
                with self.subTest(sample=sample, field=key):
                    row = rows[2][sample]
                    old = row[key]
                    row[key] = not old if type(old) is bool else "corrupt"
                    count, failures = structures.evaluate(instance)
                    self.assertEqual(count, structures.expected_count(instance))
                    prefix = f"{sample}/create-right/query-lr/"
                    self.assertEqual([f["id"] for f in failures], [prefix + key, prefix + "order"])
                    self.assertEqual(failures[0]["expected"], old)
                    self.assertEqual(failures[0]["actual"], row[key])
                    row[key] = old
            with self.assertRaises(ValueError):
                rows[0]["s1"]["sameObject"] = 0
                structures.evaluate(instance)
            with self.assertRaises(ValueError):
                del rows[0]["s1"]
                structures.evaluate(instance)
            with self.assertRaises(ValueError):
                rows.pop()
                structures.evaluate(instance)

    def test_seeded_round_trip_and_pair_preserving_reductions(self):
        sample = structures.generate(random.Random(819), 12, 3, 3)
        self.assertEqual(sample, structures.generate(random.Random(819), 12, 3, 3))
        self.assertEqual(len(sample["samples"]), 12)
        self.assertEqual({(p["create"][0], p["query"][0]) for p in sample["sessions"]},
                         {("left", "lr"), ("left", "rl"), ("right", "lr"), ("right", "rl")})
        fixed = structures.fixed()
        for code, instance in (("STR-01", fixed["STR-01"]), ("STR-02", fixed["STR-02"]),
                               ("STR-03", sample)):
            serialized = json.dumps(instance, sort_keys=True)
            restored = json.loads(serialized)
            structures.validate(code, restored)
            original_ids = [p["id"] for p in restored["samples"]]
            edits = set()
            for candidate in structures.candidates(restored):
                structures.validate(code, candidate)
                self.assertLess(len(json.dumps(candidate, sort_keys=True)), len(serialized))
                self.assertEqual(candidate["sessions"], instance["sessions"])
                ids = [p["id"] for p in candidate["samples"]]
                self.assertTrue(set(ids) <= set(original_ids))
                edits.add("structure" if ids == original_ids else "samples")
            self.assertEqual(edits, {"structure", "samples"})
            self.assertEqual(restored, instance)

    def test_generation_honors_both_bounds_and_exercises_nested_slots(self):
        def dimensions(spec):
            if isinstance(spec, str):
                return 0, 0
            slots = ([spec["params"], spec["returns"]] if spec["kind"] == "Fn"
                     else [list(spec["fields"].values())])
            shapes = [dimensions(child) for items in slots for child in items]
            depth = 1 + max(d for d, _ in shapes)
            width = max(max(map(len, slots)), max(w for _, w in shapes))
            return depth, width

        for depth, width in ((1, 1), (1, 4), (3, 2), (4, 1), (4, 4)):
            instance = structures.generate(random.Random(8), 24, depth, width)
            self.assertEqual({p["left"]["kind"] for p in instance["samples"]},
                             {"Interface", "Struct", "Fn"})
            for pair in instance["samples"]:
                for side in ("left", "right", "witness"):
                    if side in pair:
                        d, w = dimensions(pair[side])
                        self.assertLessEqual(d, depth)
                        self.assertLessEqual(w, width)
            signature = instance["samples"][1]["left"]
            self.assertEqual(dimensions(signature), (depth, width))
            self.assertEqual(len(signature["params"]), width)
            self.assertEqual(len(signature["returns"]), width)

    def test_replay_rejects_changed_domain_history_or_witness(self):
        for limit in (1, 4):
            structures.validate("STR-03", structures.generate(random.Random(7), 120, limit, limit))
        for bounds in [(121, 2, 3), (True, 1, 1), (1, 5, 2), (1, 1, 0)]:
            with self.assertRaises(ValueError):
                structures.generate(random.Random(7), *bounds)
        instance = structures.fixed()["STR-01"]
        point = instance["samples"][0]
        malformed = [
            {**instance, "samples": []},
            {**instance, "samples": [point, point]},
            {**instance, "samples": [{**point, "right": "reuse"}]},
            {**instance, "sessions": instance["sessions"][:-1]},
            {**instance, "plan": "generated"},
            {**instance, "samples": [{**point, "witness": point["left"]}]},
        ]
        fake = deepcopy(instance)
        fake["sessions"][0]["query"].reverse()
        malformed.append(fake)
        for fields in ({"x": "Never"}, {"x": "os.exit()"}, {}, dict.fromkeys("abcde", "Integer")):
            altered = {**point, "left": {"kind": "Interface", "fields": fields}}
            malformed.append({**instance, "samples": [altered]})
        for changed in malformed:
            with self.assertRaises(ValueError):
                structures.validate("STR-01", changed)
