"""BOOT-03/04/08/09/11. Exact observations and independent coverage."""
from copy import deepcopy
import json
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from bootstrap.scripts.common import CONFIG, ROOT, decode, git, read
from bootstrap.scripts.diagnostics import classify, delta, ordered, parse_check, variants
from bootstrap.scripts.inventory import audit, compile_modules, coverage, coverage_policy, inventory
from bootstrap.scripts.suite import comparison_digest


def process(data, code=1, err=""):
    result = subprocess.CompletedProcess([], code, json.dumps(data), err)
    result.seconds = 0.01
    return result


class SelfCheckTests(unittest.TestCase):
    def setUp(self):
        self.lock = read(CONFIG / "toolchain.json")
        self.policy = coverage_policy(self.lock, "S1", "dev")
        self.data = read(CONFIG / "baselines/self-check.json")
        self.base = variants(self.data, self.lock["revision"], "S0")
        self.rows = self.base["core"]

    def test_known_only_in_regression(self):
        for label, rows in self.base.items():
            self.assertEqual(classify(rows, self.base)["observation"], label)
            self.assertTrue(classify(rows, self.base)["accepted"])
            self.assertFalse(classify(rows, self.base, strict=True)["accepted"])

    def test_missing_half_a_pair_or_duplicate(self):
        group = self.base["with-esc-pair"]
        for changed in (group[:4]+group[5:], group[:5]+group[6:], group+[group[4]], self.rows[1:]):
            self.assertFalse(classify(ordered(changed), self.base)["accepted"])

    def test_promoted_diagnostics_match_both_source_snapshots(self):
        self.assertEqual(variants(self.data, self.lock["revision"], "S1"), self.base)
        self.assertEqual({k: len(rows) for k, rows in self.base.items()}, {"core": 6, "with-esc-pair": 8})
        self.assertEqual([change["after"]["line"] for change in delta(self.rows, self.base["with-esc-pair"])],
                         [62, 63])

    def test_message_position_and_severity(self):
        for edit, kind in ((dict(line=57, column=4), "DIFF-03"), (dict(severity=3), "DIFF-04"),
                           (dict(message="changed"), "DIFF-05")):
            changed = ordered([dict(self.rows[0], **edit), *self.rows[1:]])
            result = classify(changed, self.base)
            self.assertFalse(result["accepted"])
            self.assertEqual(result["changes"][0]["kind"], kind)

    def test_deletion_is_reviewed_and_extra_errors_fail_strict(self):
        self.assertEqual(classify([], self.base)["status"], "RESOLVED")
        self.assertFalse(classify([], self.base)["accepted"])
        self.assertTrue(classify([], self.base, strict=True)["accepted"])
        added = self.rows + [dict(self.rows[0], line=222)]
        self.assertFalse(classify(added, self.base, strict=True)["accepted"])
        self.assertEqual(delta(self.rows, added)[0]["kind"], "DIFF-01")
        self.assertEqual(delta(added, self.rows)[0]["kind"], "DIFF-02")

    def test_order_slashes_and_exact_whitespace(self):
        rows = list(reversed(deepcopy(self.base["with-esc-pair"])))
        for row in rows:
            row["file"] = "./" + row["file"].replace("/", "\\")
            row["message"] = row["message"].replace("thlua/", "thlua\\")
        self.assertTrue(classify(parse_check(process(rows)), self.base)["accepted"])
        rows[0]["message"] += " "
        self.assertFalse(classify(parse_check(process(rows)), self.base)["accepted"])

    def test_malformed_json_invalid_exit_and_partial_fields(self):
        for p in (process([], 1), process(self.rows, 0), process([], 0, "crash"),
                  process({"done": False}), process([{}]), process([dict(self.rows[0], column=True)]),
                  process([dict(self.rows[0], file="../unrelated")]),
                  subprocess.CompletedProcess([], 1, "[", "")):
            with self.assertRaises(ValueError):
                parse_check(p)

    def test_corrupt_registry_is_not_accepted(self):
        for key, value in (("revision", "UNKNOWN"), ("observations", {}),
                           ("diagnostics", self.data["diagnostics"] * 2)):
            with self.assertRaises(ValueError):
                variants(dict(self.data, **{key: value}), self.lock["revision"], "S0")

    def test_promoted_coverage_matches_both_compilers_and_sources(self):
        for source in ("S0", "S1"):
            for compiler in ("stable", "dev"):
                with self.subTest(source=source, compiler=compiler):
                    self.assertEqual(coverage_policy(self.lock, source, compiler), self.policy)

    def test_only_stackful_builders_require_dev(self):
        reviews = read(CONFIG / "baselines/compatibility.json")["devOnly"]
        name = "integration.test_future.FutureTests.test_stackful_builders"
        stable = dict(id=name, status="PASS", expected="stackful", actual="no withoutYield")
        dev = dict(stable, actual="stackful")
        self.assertEqual(set(reviews), {name})
        self.assertEqual(reviews[name]["sha256"], comparison_digest(stable, dev))

    def test_invalid_coverage_changes_are_rejected(self):
        for key, names in (("add", ["x", "x"]), ("add", ["thlua/boot.lua"]), ("remove", ["unknown"])):
            broken = read(CONFIG / "baselines/compatibility.json")
            broken["changes"]["sources"][key] = names
            with patch("bootstrap.scripts.inventory.read", return_value=broken), self.assertRaises(ValueError):
                coverage_policy(self.lock, "S1", "dev")

    def test_dropped_file_or_runtime_module(self):
        for group in ("files", "modules", "sources"):
            observed, rows = deepcopy(self.policy), inventory(ROOT)
            if group == "sources":
                rows.pop("thlua/boot.lua")
            else:
                observed[group].pop()
            self.assertIn(group, audit(rows, observed, self.policy)["drift"])

    def test_duplicate_coverage_baseline_is_rejected(self):
        broken = dict(self.policy, files=self.policy["files"] * 2)
        with self.assertRaisesRegex(ValueError, "coverage group"):
            audit(inventory(ROOT), self.policy, broken)

    def test_virtual_declarations_are_not_disk_checks(self):
        rows = inventory(ROOT)
        self.assertFalse(audit(rows, self.policy, self.policy)["drift"])
        self.assertEqual(rows["thlua/global/debug.thlua"]["checked"], "compiler-global")
        self.assertEqual(rows["thlua/code/ParseEnv.lua"]["checked"], "not-observed")
        self.assertFalse(rows["thlua/server/json.lua"]["loaded"])

    def test_invalid_coverage_cannot_become_no_changes(self):
        for item in ({}, {"files": [], "modules": ["a"]},
                     {"files": ["x", "./x"], "modules": ["a"]}):
            with patch("bootstrap.scripts.inventory.invoke", return_value=process(item, 0)), \
                    self.assertRaises(ValueError):
                coverage("compiler", ROOT)

    def test_compile_rejection_and_empty_observation_are_different(self):
        rows = {"main.thlua": {"compile": True}}
        with tempfile.TemporaryDirectory() as work:
            with patch("bootstrap.scripts.inventory.invoke", return_value=process([], 0)), \
                    self.assertRaises(ValueError):
                compile_modules("compiler", ROOT, rows, Path(work) / "empty")
            fail = [{"path": "main.thlua", "failure": "unsupported syntax"}]
            with patch("bootstrap.scripts.inventory.invoke", return_value=process(fail, 0)):
                report = compile_modules("compiler", ROOT, rows, Path(work) / "rejected")
                self.assertEqual(report["failures"], ["main.thlua"])


class FutureMigrationTests(unittest.TestCase):
    """Replay the reviewed 001 to Future transition independently of the active lock."""

    @classmethod
    def setUpClass(cls):
        candidate = "b02ec7726e835ac33344f4165ca8b8abe9e6c5e6"
        cls.lock = decode(git("show", f"{candidate}:bootstrap/toolchain.json"))
        cls.data = decode(git("show", f"{candidate}:bootstrap/baselines/self-check.json"))
        cls.policy = decode(git("show", f"{candidate}:bootstrap/baselines/compatibility.json"))

    def test_archived_diagnostics_do_not_leak_into_current_sources(self):
        base = variants(self.data, self.lock["revision"], "S0")
        current = variants(self.data, self.lock["revision"], "S1")
        for label, rows in base.items():
            with self.subTest(label=label):
                updated = current["future-" + label]
                self.assertTrue(classify(updated, current)["accepted"])
                self.assertFalse(classify(rows, current)["accepted"])
                self.assertFalse(classify(updated, base)["accepted"])
                self.assertEqual([d["before"]["file"] for d in delta(rows, updated)],
                                 ["thlua/server/LangServer.thlua"])

    def test_coverage_depends_on_both_matrix_inputs(self):
        with patch("bootstrap.scripts.inventory.read", return_value=self.policy):
            for source in ("S0", "S1"):
                for compiler in ("stable", "dev"):
                    with self.subTest(source=source, compiler=compiler):
                        policy = coverage_policy(self.lock, source, compiler)
                        for key in ("sources", "files"):
                            self.assertEqual("thlua/utils/LuaPromise.thlua" in policy[key], source == "S0")
                            self.assertEqual("thlua/utils/Future.thlua" in policy[key], source == "S1")
                            self.assertEqual("thlua/schedule/ScheduleTask.thlua" in policy[key], source == "S0")
                            self.assertEqual("thlua/schedule/TypeTask.thlua" in policy[key], source == "S1")
                            self.assertEqual("thlua/schedule/ManagedCoroutine.thlua" in policy[key], source == "S1")
                            self.assertNotIn("thlua/schedule/Task.thlua", policy[key])
                        self.assertEqual("thlua.utils.LuaPromise" in policy["modules"], compiler == "stable")
                        self.assertEqual("thlua.utils.Future" in policy["modules"], compiler == "dev")
                        self.assertEqual("thlua.schedule.ScheduleTask" in policy["modules"], compiler == "stable")
                        self.assertEqual("thlua.schedule.TypeTask" in policy["modules"], compiler == "dev")
                        self.assertEqual("thlua.schedule.ManagedCoroutine" in policy["modules"], compiler == "dev")
                        self.assertNotIn("thlua.schedule.Task", policy["modules"])
