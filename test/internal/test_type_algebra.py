"""Register the same isolated type API probes for unittest and goal/run.py."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from harness.catalog import ROOT, inside, read_json

HERE = Path(__file__).resolve().parent
PROBES = HERE / "probes"
DEFAULT_BINARY = ROOT / "target" / "debug" / ("thlua.exe" if os.name == "nt" else "thlua")


def load_probes(directory=HERE):
    """Validate all registrations before applying a filter or creating tests."""
    scripts = directory / "probes"
    cases = read_json(directory / "cases.json")
    seen = set()
    if not isinstance(cases, list):
        raise ValueError("expected a list of type probes")
    for case in cases:
        if (not isinstance(case, dict) or case.keys() != {"id", "script", "title"}
                or not all(isinstance(s, str) and s.strip() for s in case.values())):
            raise ValueError(f"invalid probe registration {case!r}")
        code, name = case["id"], case["script"]
        match = re.fullmatch(r"([0-9]{2})_[a-z0-9_]+\.lua", name)
        if not match or code != "G" + match[1] or code == "G00" or code in seen:
            raise ValueError(f"duplicate or mismatched type probe {code!r} / {name!r}")
        seen.add(code)
        source = inside(scripts, name).read_text(encoding="utf-8")
        calls = re.findall(r'''^\s*H\.probe\(\s*["'](G[0-9]{2})["']\s*,''', source, re.MULTILINE)
        if calls != [code]:
            raise ValueError(f"{name} must declare exactly one H.probe for {code}")
    missing = {f"G{i:02}" for i in range(1, 22)} - seen
    extras = {p.relative_to(scripts).as_posix() for p in scripts.rglob("*.lua")} - {
        c["script"] for c in cases
    }
    if missing or extras:
        raise ValueError(f"missing type probes {sorted(missing)}, unregistered scripts {sorted(extras)}")
    return sorted(cases, key=lambda c: c["id"])


class TypeAlgebraTests(unittest.TestCase):
    def run_probe(self, case):
        script = (PROBES / case["script"]).relative_to(ROOT)
        self.observation = {"status": "ERROR", "probe": case["id"], "input": script.as_posix()}
        binary = Path(os.environ.get("THLUA_TEST_BINARY", DEFAULT_BINARY)).resolve()
        with tempfile.TemporaryDirectory(prefix="thlua-类型-") as tmp:
            cwd = Path(tmp)
            for source in (ROOT / "goal/support.lua", HERE / "support.lua", ROOT / script):
                target = cwd / source.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            result = subprocess.run(
                [str(binary), "run", script.as_posix()],
                cwd=cwd, capture_output=True, encoding="utf-8", timeout=25,
                env=dict(os.environ, LUA_PATH="", LUA_CPATH="", LUA_PATH_5_4="", LUA_CPATH_5_4=""),
            )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, f"PASS {case['id']}\n")
        self.observation["status"] = "PASS"


def method_name(case):
    return "test_" + case["id"].lower()


def make_probe(case):
    def check(self):
        self.run_probe(case)
    check.__doc__ = f"{case['id']} {case['title']}"
    return check


CASES = load_probes()
for case in CASES:
    setattr(TypeAlgebraTests, method_name(case), make_probe(case))
