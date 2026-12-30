"""Run the copied binary away from checkout sources and user Lua modules."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
EXTENSION_GLOBALS = ROOT / "3rd/vscode-lsp/server/global"


def binary_path():
    default = ROOT / "target/debug" / ("thlua.exe" if os.name == "nt" else "thlua")
    return Path(os.environ.get("THLUA_TEST_BINARY", default)).resolve()


def is_stage0(binary=None):
    """Identify the pinned compiler by content, even in a copied test directory."""
    path = binary_path() if binary is None else Path(binary)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    lock = json.loads((ROOT / "bootstrap/toolchain.json").read_text(encoding="utf-8"))
    return any(artifact["sha256"] == digest for artifact in lock["artifacts"].values())


class IsolatedProcess(unittest.TestCase):
    def executable(self):
        return binary_path()

    def setUp(self):
        binary = self.executable()
        self.assertTrue(binary.is_file(), f"missing executable: {binary}")
        directory = tempfile.TemporaryDirectory(prefix="thlua-集成-")
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)
        self.exe = self.cwd / binary.name
        shutil.copy2(binary, self.exe)
        self.env = dict(os.environ, LUA_PATH="", LUA_CPATH="", LUA_PATH_5_4="", LUA_CPATH_5_4="")

    def write(self, relative, source):
        path = self.cwd / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8", newline="")
        return path

    def cli(self, *args, status=0):
        result = subprocess.run(
            [self.exe, *args], cwd=self.cwd, env=self.env, stdin=subprocess.DEVNULL,
            capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, status, f"{args!r}\n{result.stderr}\n{result.stdout}")
        return result

    def run_fixture(self, script, *args, status=0):
        shutil.copyfile(FIXTURES / script, self.cwd / script)
        return self.cli("run", script, *args, status=status)
