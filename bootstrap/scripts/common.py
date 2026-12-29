"""I/O shared by the bootstrap CLI and its independent tests."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "bootstrap"
OUT = ROOT / "target" / "bootstrap"
EXE = "thlua.exe" if os.name == "nt" else "thlua"
ENV = dict(os.environ, LUA_PATH="", LUA_CPATH="", LUA_PATH_5_4="", LUA_CPATH_5_4="",
           PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate JSON key")
    return obj


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique)


def read(path):
    return decode(path.read_text(encoding="utf-8"))


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def invoke(cmd, cwd=ROOT, *, codes=(0,), timeout=180):
    start = time.monotonic()
    p = subprocess.run(cmd, cwd=cwd, env=ENV, timeout=timeout, stdin=subprocess.DEVNULL,
                       capture_output=True, encoding="utf-8")
    require(p.returncode in codes, f"{cmd}: exit {p.returncode}\n{p.stderr[-1600:]}\n{p.stdout[-500:]}")
    p.seconds = round(time.monotonic() - start, 4)
    return p


def clean_output(process):
    require(not process.stderr, f"unexpected stderr: {process.stderr[:800]}")
    return process.stdout


def git(*args):
    return invoke(["git", *args]).stdout.strip()


def source_names(root):
    names = ["throot.thlua"]
    for folder in ("thlua", "lib"):
        for path in (root / folder).rglob("*"):
            if path.is_file() and path.suffix in (".lua", ".thlua"):
                require(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),
                        f"invalid source path: {path}")
                names.append(path.relative_to(root).as_posix())
    return sorted(names)


def hashes(root, names):
    return {name: sha(root / name) for name in names}


def source_hash(root):
    return digest(hashes(root, source_names(root)))
