"""Cross-check the public spec, the registered fixtures and the migration ledger."""
import collections
import re
import unittest

from .catalog import CASES, ROOT, TEST, load, phases, read_json

CHAPTERS = {
    "01-basic": "BASIC",
    "02-relationships": "REL",
    "03-algebra": "ALG",
    "04-objects": "OBJ",
    "05-functions": "FN",
    "06-recursive": "REC",
    "07-generics": "GEN",
    "hint-space/README": "HS",
}


class CoverageTests(unittest.TestCase):
    def test_specification_and_examples_agree(self):
        documented, tested = {}, collections.defaultdict(set)
        for chapter, prefix in CHAPTERS.items():
            text = (ROOT / "docs/type-spec" / (chapter + ".md")).read_text(encoding="utf-8")
            rules = re.findall(r"^### ([A-Z]+-\d{2}) ", text, re.MULTILINE)
            self.assertTrue(rules, chapter)
            if prefix == "HS":
                self.assertEqual(rules, [f"HS-{n:02}" for n in range(1, 11)])
                # A single input cannot exercise a version transition.
                from properties.suite import registry
                self.assertEqual({k for k, item in registry()[0].items() if "HS-10" in item["rules"]},
                                 {"SPACE-14", "SPACE-15", "SPACE-17"})
                rules.remove("HS-10")
            for rule in rules:
                self.assertNotIn(rule, documented)
                self.assertEqual(rule.split("-")[0], prefix)
                folder = "hint_space" if prefix == "HS" else chapter[3:]
                documented[rule] = "conformance/" + folder + "/"
        for case in load()[0]:
            if "rule" in case:
                rule = case["rule"]
                self.assertTrue(case["name"].startswith(documented[rule]), case["name"])
                if rule == "HS-09" and "project" in case:
                    self.assertEqual(case["project"], "cases/projects/hs_" + case["name"].split("/")[-1])
                    self.assertEqual(case["entry"], "main.thlua")
                else:
                    self.assertEqual(case["source"], "cases/" + case["name"] + ".thlua")
                tested[rule].add(bool(case["diagnostics"]))
        self.assertEqual(set(tested), set(documented))
        for rule, outcomes in tested.items():
            self.assertEqual(outcomes, {False, True}, rule)

    def test_migrated_phases_and_diagnostic_counts(self):
        original = read_json(TEST / "migration.json")
        current = collections.defaultdict(list)
        for case in load()[0]:
            if "origin" in case:
                current[case["origin"]].append(case)
        self.assertEqual(set(original), set(current))
        self.assertEqual(len(original), 150)
        self.assertEqual(sum(len(row["phases"]) for row in original.values()), 291)
        for name, old in original.items():
            with self.subTest(origin=name, source=old["path"]):
                for case in current[name]:
                    self.assertLessEqual(set(old["phases"]), set(phases(case)))
                if "severities" in old:
                    actual = sorted(d["severity"] for c in current[name] for d in c["diagnostics"])
                    self.assertEqual(actual, old["severities"])

    def test_encoding_boundaries_are_still_present(self):
        syntax = CASES / "syntax"
        self.assertTrue((syntax / "utf8_bom.thlua").read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertTrue((syntax / "shebang.thlua").read_bytes().startswith(b"#!"))
        crlf = (syntax / "crlf.thlua").read_bytes()
        self.assertIn(b"\r\n", crlf)
        self.assertNotIn(b"\n", crlf.replace(b"\r\n", b""))
