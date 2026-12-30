"""Counterexamples must remain reproducible without widening the gap allowance."""
import copy
import json
import random
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from harness.catalog import ROOT, TEST, load, read_json
from harness.runner import select
from . import contexts, replay, sources, suite


class PropertyEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry, cls.fixed, cls.gaps = suite.registry()

    def test_registration_tracks_docs_operations_and_existing_evidence(self):
        spec = ROOT / "docs/type-spec/operations/10-algebraic-laws.md"
        headings = re.findall(r"^### ([A-Z]+-\d\d) (.+)$", spec.read_text(encoding="utf-8"), re.MULTILINE)
        space = ROOT / "docs/type-spec/hint-space"
        headings += re.findall(r"^### (SPACE-\d\d) (.+)$",
                               (space / "properties.md").read_text(encoding="utf-8"), re.MULTILINE)
        self.assertCountEqual(headings, [(key, item["title"]) for key, item in self.registry.items()])
        rules = {case["rule"] for case in load()[0] if "rule" in case}
        probes = {p["id"] for p in read_json(TEST / "internal/cases.json")}
        self.assertEqual(set.union(*(set(e["operations"]) for e in self.registry.values())),
                         suite.OPERATIONS | suite.SPACE_OPERATIONS)
        for key, entry in self.registry.items():
            if key.startswith("SPACE-"):
                self.assertLessEqual(set(entry["rules"]), rules | {"HS-10"}, key)
                adapter = suite.adapter_for(key)
                source = Path(adapter.__file__)
                if adapter not in (suite.space_edits, suite.space_points):
                    source = source.with_suffix(".lua")
                self.assertTrue(source.is_file())
                self.assertEqual(entry["probes"], [source.name])
                self.assertEqual(entry["shrink"], "group")
                continue
            self.assertLessEqual(set(entry["rules"]), rules, key)
            self.assertLessEqual(set(entry["probes"]), probes, key)

    def test_filter_resolves_operation_rule_and_property(self):
        code = "SRC-02"
        case = suite.PropertyCase(code, self.registry[code], self.fixed[code], None, self.gaps[code], True, 0)
        for name in ("Overlap", "OBJ-04", code, case.id()):
            self.assertEqual(select([case], name, True), [case])
        with self.assertRaises(ValueError):
            select([case], "REL-01", True)

    def test_gap_is_exact_for_the_entire_reviewed_input(self):
        gap = self.gaps["SRC-01"]
        instance, observed = gap["instance"], gap["observed"]
        self.assertEqual(suite.classify(instance, observed, gap), "KNOWN_GAP")
        self.assertEqual(suite.classify(instance, [], gap), "RESOLVED")
        self.assertEqual(suite.classify(instance, observed[:1], gap), "REGRESSION")
        subset = dict(instance, assertions=["number"])
        self.assertEqual(suite.classify(subset, observed, gap), "REGRESSION")
        self.assertEqual(suite.classify(subset, [], gap), "PASS")
        self.assertNotEqual(replay.canonical(True), replay.canonical(1))

    def test_dual_modes_do_not_mask_an_incomplete_or_failed_observation(self):
        code = "SRC-01"
        known = self.gaps[code]
        failures = known["observed"]
        for status, result, allowed in [
            ("KNOWN_GAP", (2, failures), (True, False)),
            ("RESOLVED", (2, []), (False, True)),
            ("REGRESSION", (2, failures[:1]), (False, False)),
            ("ERROR", (1, failures), (False, False)),
            ("ERROR", TimeoutError("checker"), (False, False)),
        ]:
            for strict in (False, True):
                item = suite.PropertyCase(code, self.registry[code], known["instance"], None,
                                          known, strict, 0)
                with self.subTest(status=status, strict=strict, observed=result), patch.object(
                        sources, "evaluate", side_effect=[result]), patch.object(
                        suite, "save", return_value=ROOT / "test.json"), patch.object(
                        suite, "binary_digest", return_value="fake"):
                    outcome = item.run()
                    self.assertEqual(item.observation["status"], status)
                    self.assertEqual(outcome.wasSuccessful(), allowed[strict])
                    self.assertEqual(bool(outcome.errors), status == "ERROR")

    def test_record_is_data_only_and_rejects_redirected_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = {"version": 1, "property": "SRC-02", "instance": self.fixed["SRC-02"]}
            file = replay.save(record, Path(tmp))
            self.assertEqual(replay.load_record(file, self.registry), record)
            for invalid in [dict(record, version=True), dict(record, version=2), dict(record, result=None),
                            dict(record, result={"checks": True, "planned": 1, "failures": []}),
                            dict(record, generation={"version": 99, "count": -1}),
                            dict(record, property="../probe"), dict(record, instance={})]:
                file.write_text(json.dumps(invalid), encoding="utf-8")
                with self.assertRaises(ValueError):
                    replay.load_record(file, self.registry)
        data = copy.deepcopy(self.fixed["CTX-01"])
        data["cases"][0]["source"] = "unregistered"
        with patch.object(contexts, "check_source") as checker, self.assertRaises(ValueError):
            replay.observe("CTX-01", contexts, data)
        checker.assert_not_called()
        data = dict(self.fixed["SRC-01"], members=['Literal(1)', 'Literal("x")', 'unregistered'])
        with self.assertRaises(ValueError):
            sources.validate("SRC-01", data)

    def test_dropped_comparisons_and_duplicate_failures_cannot_pass(self):
        failure = self.gaps["SRC-01"]["observed"][0]
        for result in ((0, []), (1, []), (1, [failure]), (1, self.gaps["SRC-01"]["observed"]),
                       (2, [failure, failure]), (2, [dict(failure, actual=failure["expected"])])):
            with patch.object(sources, "evaluate", return_value=result), self.assertRaises(ValueError):
                replay.observe("SRC-01", sources, self.fixed["SRC-01"])

    def test_only_a_recorded_reduction_can_keep_a_partial_generated_batch(self):
        meta = dict(version=1, seed=819, count=3, depth=3, width=3)
        with tempfile.TemporaryDirectory() as tmp:
            def load(data):
                path = replay.save(data, Path(tmp))
                args = SimpleNamespace(replay=path, generated_only=False, spec_strict=False, shrink=False)
                return list(suite.examples(args))[0]

            for code in sorted(suite.GENERATED):
                instance = suite.adapter_for(code).generate(random.Random(819), 3, 3, 3)
                original = dict(version=1, property=code, instance=instance, generation=meta)
                self.assertEqual(load(original).instance, instance)
                samples = instance["samples"]
                partial = dict(original, instance=dict(instance, samples=samples[1:]))
                with self.assertRaises(ValueError):
                    load(partial)
                child = dict(partial, parent=replay.save(original, Path(tmp)).name, assertion="s2/test")
                with patch.object(suite.adapter_for(code), "generate", side_effect=AssertionError):
                    case = load(child)
                    with patch.object(suite, "binary_digest", return_value="test"):
                        saved = suite.report_record(code, case.instance, meta, {"error": "test"}, case.replay)
                    self.assertEqual(load(saved).instance, partial["instance"])
                    self.assertEqual(saved["parent"], child["parent"])
                for bad in (dict(child, parent="../other.json"), dict(child, assertion=""),
                            dict(child, instance=dict(instance, samples=[dict(samples[0], id="s95")])),
                            dict(original, instance=dict(instance, samples=samples[::-1]))):
                    with self.assertRaises(ValueError):
                        load(bad)

    def test_replay_checks_declared_size_not_only_the_global_limit(self):
        meta = dict(version=1, seed=1, count=1, depth=1, width=1)
        for code, value in [("FIN-03", [["true"]]), ("FIN-03", ["true", "false"]),
                            ("STR-03", {"kind": "Fn", "params": ["Integer", "String"],
                                        "returns": ["Integer"]}),
                            ("STR-03", {"kind": "Interface", "fields": {
                                "x": {"kind": "Interface", "fields": {"y": "Integer"}}}})]:
            data = {"samples": [{"id": "s1", "left": value, "right": value}]}
            with self.assertRaisesRegex(ValueError, "bounds"):
                suite.check_batch(code, data, meta, False)

    def test_single_shrinking_preserves_failure_class_and_required_steps(self):
        def fake_checker(source):
            if "False" not in source:
                return [dict(self.gaps["SRC-01"]["observed"][0]["expected"][0],
                             line=1, message="unrelated internal diagnostic")]
            return []

        data = self.fixed["SRC-01"]
        with patch.object(sources, "check_source", side_effect=fake_checker):
            actual = replay.observe("SRC-01", sources, data)
            small = replay.shrink("SRC-01", sources, data, actual, 60)
        self.assertEqual(actual["failures"], self.gaps["SRC-01"]["observed"])
        self.assertEqual(data["assertions"], ["number", "string"])
        self.assertEqual([x["assertion"] for x in small["reductions"]], ["number", "string"])
        for item in small["reductions"]:
            self.assertEqual(item["instance"]["assertions"], [item["assertion"]])
            self.assertIn("False", item["instance"]["members"])
            self.assertEqual(item["result"]["failures"][0]["expected"][0]["line"], 2)

    def test_group_reduction_preserves_both_orders(self):
        data = self.fixed["SRC-02"]
        failure = self.gaps["SRC-02"]["observed"]
        with patch.object(sources, "check_source", side_effect=failure[0]["actual"] * 4):
            original = replay.observe("SRC-02", sources, data)
            pair = replay.shrink("SRC-02", sources, data, original, 8)["reductions"][0]
        self.assertEqual(pair["instance"]["fields"], ["x"])
        self.assertEqual(pair["result"], original)
        for key in ("query", "orders"):
            self.assertEqual(pair["instance"][key], data[key])
        with self.assertRaises(ValueError):
            sources.validate("SRC-02", dict(data, orders=data["orders"][:1]))

    def test_unstable_original_and_exhausted_budget(self):
        data = self.fixed["SRC-01"]
        with patch.object(sources, "check_source", return_value=[]):
            observed = replay.observe("SRC-01", sources, data)
            small = replay.shrink("SRC-01", sources, data, observed, 1)
            self.assertEqual(small["reductions"][0]["stop"], "budget-exhausted")
            self.assertEqual(small["unprocessed"], 1)
        with patch.object(sources, "evaluate", return_value=(2, [])), self.assertRaisesRegex(
                ValueError, "did not reproduce"):
            replay.shrink("SRC-01", sources, data, observed, 1)

    def test_final_candidate_must_reproduce_without_the_trial_cache(self):
        data = self.fixed["SRC-02"]
        failure = self.gaps["SRC-02"]["observed"]
        with patch.object(sources, "evaluate", side_effect=[(1, failure)] * 3 + [(1, [])]):
            original = replay.observe("SRC-02", sources, data)
            with self.assertRaisesRegex(ValueError, "reduced failure"):
                replay.shrink("SRC-02", sources, data, original, 8)

    def test_changed_replay_cannot_shrink_a_different_failure(self):
        code = "SRC-01"
        previous = {"result": {"checks": 2, "planned": 2, "failures": []}}
        item = suite.PropertyCase(code, self.registry[code], self.fixed[code], None,
                                  self.gaps[code], False, 20, previous)
        with patch.object(sources, "check_source", return_value=[]), patch.object(
                suite, "save", return_value=ROOT / "test.json"), patch.object(
                suite, "binary_digest", return_value="fake"), patch.object(suite, "save_reductions") as reduce:
            with self.assertRaisesRegex(AssertionError, "REGRESSION"):
                item.runTest()
            reduce.assert_not_called()
        self.assertFalse(item.observation["reproduced"])
        # A previously unreviewed failure that disappears is not evidence
        # that the saved observation was reproducible, even in strict mode.
        previous = {"result": {"checks": 2, "planned": 2, "failures": self.gaps[code]["observed"]}}
        item = suite.PropertyCase(code, self.registry[code], self.fixed[code], None, None, True, 0, previous)
        with patch.object(sources, "evaluate", return_value=(2, [])), patch.object(
                suite, "save", return_value=ROOT / "test.json"), patch.object(
                suite, "binary_digest", return_value="fake"):
            with self.assertRaisesRegex(AssertionError, "REGRESSION"):
                item.runTest()
        self.assertFalse(item.observation["reproduced"])
