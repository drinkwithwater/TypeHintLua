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
}


class CoverageTests(unittest.TestCase):
    def test_specification_and_examples_agree(self):
        documented, tested = {}, collections.defaultdict(set)
        for chapter, prefix in CHAPTERS.items():
            text = (ROOT / "docs/type-spec" / (chapter + ".md")).read_text(encoding="utf-8")
            rules = re.findall(r"^### ([A-Z]+-\d{2}) ", text, re.MULTILINE)
            self.assertTrue(rules, chapter)
            for rule in rules:
                self.assertNotIn(rule, documented)
                self.assertEqual(rule.split("-")[0], prefix)
                documented[rule] = "conformance/" + chapter[3:] + "/"
        for case in load()[0]:
            if "rule" in case:
                rule = case["rule"]
                self.assertTrue(case["name"].startswith(documented[rule]), case["name"])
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
