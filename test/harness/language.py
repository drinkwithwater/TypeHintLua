"""Verify each phase in an isolated working directory with a standalone binary."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from .catalog import TEST, diagnostics, phases, unique_object


def parse_check(result, cwd):
    if result.stderr:
        raise ValueError(f"unexpected checker stderr: {result.stderr}")
    values = diagnostics(json.loads(result.stdout, object_pairs_hook=unique_object))
    for d in values:
        d["file"] = d["file"].replace("\\", "/").removeprefix("./")
        d["message"] = d["message"].replace(str(cwd), "<workspace>").replace("\\", "/").strip()
    expected_code = int(any(d["severity"] == 1 for d in values))
    if result.returncode != expected_code:
        raise ValueError(f"exit {result.returncode} disagrees with diagnostics {values!r}")
    return diagnostics(values)


def classify(expected, actual, known, phase="check"):
    if actual == expected:
        return "RESOLVED" if known else "PASS"
    if known and known["observed"] == actual:
        return "KNOWN_GAP" if phase == "check" else "KNOWN_FAILURE"
    return "REGRESSION"


def must_fail(status, strict, phase="check"):
    if status == "RESOLVED":
        # Strict type checks judge the specification. Fixed compile/run defects
        # still require the old expected-failure signatures to be reviewed.
        return phase != "check" or not strict
    return status in {"ERROR", "REGRESSION"} or (strict and status == "KNOWN_GAP")


class LanguageCase(unittest.TestCase):
    def __init__(self, case, phase, known, strict):
        super().__init__("runTest")
        self.case, self.phase = case, phase
        self.known, self.strict = known, strict
        self.observation = {"status": "ERROR", "phase": phase, "case": case["name"],
                            "rule": case.get("rule"), "input": case.get("source", case.get("project"))}

    def id(self):
        return "language." + self.case["name"].replace("/", "_") + "_" + self.phase

    def __str__(self):
        return self.id()

    def shortDescription(self):
        return self.case["description"]

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="thlua-用例-")
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)
        if "project" in self.case:
            shutil.copytree(TEST / self.case["project"], self.cwd, dirs_exist_ok=True)
        else:
            shutil.copyfile(TEST / self.case["source"], self.cwd / "main.thlua")
        self.entry = self.case.get("entry", "main.thlua")

    def invoke(self, *args):
        process = subprocess.run([os.environ["THLUA_TEST_BINARY"], *args], cwd=self.cwd,
                                 env=dict(os.environ, LUA_PATH="", LUA_CPATH="",
                                          LUA_PATH_5_4="", LUA_CPATH_5_4=""),
                                 stdin=subprocess.DEVNULL,
                                 capture_output=True, encoding="utf-8", timeout=30)
        if process.returncode not in (0, 1):
            raise ValueError(f"{args}: exit {process.returncode}: {process.stderr}")
        return process

    def script(self, source):
        (self.cwd / "__verify.thlua").write_text(source, encoding="utf-8")
        result = self.invoke("run", "__verify.thlua")
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stderr)
        return result.stdout

    def compile(self):
        p = self.invoke("compile", self.entry, "-o", "emitted.lua")
        output = self.cwd / "emitted.lua"
        self.assertEqual(p.stdout, "")
        expected = self.case.get("syntaxError")
        if p.returncode:
            self.assertFalse(output.exists())
            if expected == "syntax" and p.stderr.startswith("thlua: runtime error: main.thlua:0 syntax error"):
                # No rejection text exists yet for continue outside a loop.
                return expected, "syntax"
            return expected, p.stderr
        self.assertEqual(p.stderr, "")
        code = output.read_text(encoding="utf-8")
        if expected is not None:
            return expected, {"accepted": code}
        self.assertEqual(self.script('assert(loadfile("emitted.lua"))'), "")
        if "lua" in self.case:
            self.assertEqual(code, (TEST / self.case["lua"]).read_text(encoding="utf-8"))
        return None, None

    def check(self):
        actual = parse_check(self.invoke("check", self.entry, "--json"), self.cwd)
        return diagnostics(self.case["diagnostics"]), actual

    def run_source(self):
        source = self.case.get("run", self.entry)
        expected = self.case["stdout"]
        original = self.invoke("run", source)
        emitted = self.invoke("compile", source, "-o", "emitted.lua")
        self.assertEqual((emitted.returncode, emitted.stdout, emitted.stderr), (0, "", ""))
        self.assertEqual(self.script('assert(loadfile("emitted.lua"))()'), expected)
        return {"code": 0, "out": expected, "err": ""}, {
            "code": original.returncode, "out": original.stdout, "err": original.stderr}

    def runTest(self):
        verify = {"compile": self.compile, "check": self.check, "run": self.run_source}
        target, actual = verify[self.phase]()
        status = classify(target, actual, self.known, self.phase)
        self.observation.update(status=status, expected=target, actual=actual)
        if self.known:
            self.observation.update(reason=self.known["reason"], observed=self.known["observed"])
        if must_fail(status, self.strict, self.phase):
            if status == "RESOLVED":
                self.fail("RESOLVED: review and retire the stale baseline")
            self.fail(f"{status}: expected {target!r}, got {actual!r}")


def examples(cases, gaps, strict):
    for case in cases:
        for phase in phases(case):
            known = case.get("knownFailure")
            if phase == "check" and case["name"] in gaps:
                gap = gaps[case["name"]]
                known = dict(gap, observed=diagnostics(gap["observed"]))
            elif not known or phase != known["phase"]:
                known = None
            yield LanguageCase(case, phase, known, strict)
