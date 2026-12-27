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
        self.assertEqual(structures.expected_count(records), 2296)
        self.assertEqual(structures.expected_count(signatures), 1381)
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
                             "nested-overlap", "temporary", "opposed", "parameter-count", "return-count"},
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

    def test_mutable_slots_are_invariant_even_under_a_read_only_wrapper(self):
        integer = {"kind": "Struct", "fields": {"x": "Integer", "y": "String"}}
        number = {"kind": "Struct", "fields": {"y": "String", "x": "Number"}}
        view = {"kind": "Interface", "fields": {"x": "Number"}}
        self.assertTrue(structures.contains(view, integer))
        self.assertFalse(structures.contains(integer, view))
        self.assertTrue(structures._same_shape(integer, dict(integer, fields={"y": "String", "x": "Integer"})))
        for a, b in ((integer, number), (number, integer)):
            self.assertFalse(structures.contains(a, b))
            self.assertFalse(structures.contains(
                {"kind": "Interface", "fields": {"cell": a}},
                {"kind": "Interface", "fields": {"cell": b}}))

    def test_legacy_plans_have_their_original_check_counts(self):
        fixed = structures.fixed()
        legacy = dict(fixed["STR-01"], plan="records",
                      samples=[p for p in fixed["STR-01"]["samples"] if p["id"] != "temporary"])
        signatures = dict(fixed["STR-02"], plan="signatures")
        generated = structures.generate(random.Random(1729), 12, 3, 3)
        self.assertEqual(structures.expected_count(legacy), 1741)
        self.assertEqual(structures.expected_count(signatures), 1117)
        self.assertEqual(structures.expected_count(dict(generated, plan="generated")), 1308)
        self.assertEqual(structures.expected_count(generated), 1600)
        with self.assertRaises(ValueError):
            structures.validate("STR-01", dict(fixed["STR-01"], plan="records"))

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

    def test_cold_hypotheses_do_not_publish_or_survive_exceptions(self):
        records = structures.fixed()["STR-01"]
        batch = dict(records, samples=[s for s in records["samples"]
                                       if s["id"] in ("Point-Pixel", "complement", "temporary")])
        rows = structures.run_lua("structures.lua", batch)
        with patch.object(structures, "run_lua", return_value=rows):
            self.assertEqual(structures.evaluate(batch), (structures.expected_count(batch), []))
            for key, bad in (("assumed", False), ("symmetric", False), ("reverse", True),
                             ("separate", True), ("directed", True), ("unwound", False),
                             ("active.lr", ">"), ("afterRetry.rl", "&"),
                             ("retryInclude", True), ("retryOverlap", True)):
                with self.subTest(key=key), patch.dict(rows[1]["temporary"], {key: bad}):
                    _, failures = structures.evaluate(batch)
                    self.assertEqual(failures[0]["id"], "temporary/create-left/query-rl/" + key)
            # The implementation can report self-consistent includeAll and
            # Equal facts while selecting the wider operand for an exact meet.
            point = rows[1]["Point-Pixel"]["leftType"]
            for name, key, bad in (("Point-Pixel", "lr.type", point),
                                   ("Point-Pixel", "rl.type", point),
                                   ("Point-Pixel", "lr.empty", True),
                                   ("complement", "witnessType", point)):
                with self.subTest(name=name, key=key), patch.dict(rows[1][name], {key: bad}):
                    _, failures = structures.evaluate(batch)
                    self.assertEqual(failures[0]["id"], f"{name}/create-left/query-rl/{key}")

    def test_symmetric_but_impossible_intersections_cannot_pass(self):
        fixed = structures.fixed()
        data = fixed["STR-02"]
        data["samples"] = [s for s in data["samples"] if s["id"] == "opposed"]
        rows = structures.run_lua("structures.lua", data)
        a, c = fixed["STR-04"]["A"], fixed["STR-04"]["C"]
        # No claim about which representation the general algorithm must choose.
        # Enforce the protocol even if the fault occurs identically in all sessions.
        for kind, value, nonempty, valid in [
                ("overlap", "unrepresented", True, True),
                ("empty", "Never", True, False),
                ("overlap", "unrepresented", False, False),
                ("exact", c, True, True),
                ("exact", a, True, False)]:
            changed = deepcopy(rows)
            for session in changed:
                for side in ("lr.", "rl."):
                    payload = {"overlap": "false", "empty": "Never", "exact": "type"}[kind]
                    session["opposed"].update({side + "kind": kind, side + "payload": payload,
                                               side + "empty": kind == "empty", side + "type": value,
                                               side + "nonempty": nonempty})
            with self.subTest(kind=kind, valid=valid), patch.object(
                    structures, "run_lua", return_value=changed):
                count, failures = structures.evaluate(data)
                self.assertEqual(count, structures.expected_count(data))
                self.assertEqual(len(failures), 0 if valid else 8)
                self.assertTrue(all(f["id"].endswith(".protocol") for f in failures))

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
        malformed.append(dict(instance, samples=instance["samples"][::-1]))
        malformed.append(dict(instance, samples=[dict(point, left=point["right"])]))
        for fields in ({"x": "Never"}, {"x": "os.exit()"}, {}, dict.fromkeys("abcde", "Integer")):
            altered = {**point, "left": {"kind": "Interface", "fields": fields}}
            malformed.append({**instance, "samples": [altered]})
        for changed in malformed:
            with self.assertRaises(ValueError):
                structures.validate("STR-01", changed)
        generated = structures.generate(random.Random(31), 2, 4, 4)
        left = {"kind": "Interface", "fields": dict.fromkeys("abcd", "Integer")}
        right = {"kind": "Interface", "fields": dict.fromkeys("efgh", "Integer")}
        too_wide = dict(generated, samples=[structures._pair("s1", left, right)])
        with self.assertRaises(ValueError):
            structures.validate("STR-03", too_wide)
        with self.assertRaises(ValueError):
            structures.validate("STR-03", dict(generated, samples=generated["samples"][::-1]))
