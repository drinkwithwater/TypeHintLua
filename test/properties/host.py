"""Run trusted probe scripts and isolated type checks. Replay files contain data only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from harness.catalog import ROOT, TEST, unique_object
from harness.language import parse_check

HERE = Path(__file__).resolve().parent
DEFAULT_BINARY = ROOT / "target" / "debug" / ("thlua.exe" if os.name == "nt" else "thlua")


def binary():
    return Path(os.environ.get("THLUA_TEST_BINARY", DEFAULT_BINARY)).resolve()


def invoke(cwd, *args, timeout):
    return subprocess.run(
        [str(binary()), *args], cwd=cwd, stdin=subprocess.DEVNULL, timeout=timeout,
        capture_output=True, encoding="utf-8",
        env=dict(os.environ, LUA_PATH="", LUA_CPATH="", LUA_PATH_5_4="", LUA_CPATH_5_4=""),
    )


def run_lua(script, data, timeout=60):
    if script not in ("finite.lua", "structures.lua", "tuples.lua", "graphs.lua", "graph_state.lua",
                      "graph_signatures.lua", "graph_permissions.lua", "graph_recovery.lua",
                      "graph_combined.lua", "inst_calls.lua", "inst_recursive.lua", "inst_state.lua",
                      "inst_templates.lua", "inst_relations.lua", "inst_reuse.lua",
                      "inst_universal.lua", "inst_recovery.lua", "space_names.lua", "space_eval.lua",
                      "space_publication.lua", "space_schedule.lua"):
        raise ValueError(f"unknown property adapter: {script}")
    with tempfile.TemporaryDirectory(prefix="thlua-prop-") as temp:
        cwd = Path(temp)
        for source in [ROOT / "goal/support.lua", TEST / "internal/support.lua", HERE / script]:
            dest = cwd / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        (cwd / "input.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False),
                                        encoding="utf-8")
        result = invoke(cwd, "run", "test/properties/" + script, timeout=timeout)
        if result.returncode or result.stderr:
            raise RuntimeError(f"{script} exited {result.returncode}: {result.stderr} {result.stdout[:500]}")
        return json.loads(result.stdout, object_pairs_hook=unique_object)


def check_source(source):
    with tempfile.TemporaryDirectory(prefix="thlua-source-") as temp:
        cwd = Path(temp)
        (cwd / "main.thlua").write_text(source, encoding="utf-8")
        return parse_check(invoke(cwd, "check", "main.thlua", "--json", timeout=30), cwd)
