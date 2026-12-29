"""Resolve Stage 0 by identity. An install never rewrites a pinned binary."""
from pathlib import Path
import platform
import re
import shutil
import sys
import tempfile
import zipfile

from .common import (CONFIG, EXE, OUT, ROOT, clean_output, digest, git, hashes, invoke, read,
                     require, sha, source_hash, write)

INPUTS = ("Cargo.toml", "Cargo.lock", ".cargo", "rust", "thlua", "throot.thlua", "lib",
          "3rd/lpeg", "3rd/lua54-headers")
CACHE = ROOT / ".bootstrap-cache"
DEV = OUT / "dev"
HEX = r"[0-9a-f]{64}"


def host():
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(),
                                                        platform.machine().lower())
    suffix = {"win32": "pc-windows-msvc", "darwin": "apple-darwin", "linux": "unknown-linux-gnu"}
    require(sys.platform in suffix, f"unsupported host: {sys.platform}")
    return f"{arch}-{suffix[sys.platform]}"


def validate(lock, target):
    require(isinstance(lock, dict) and set(lock) == {
        "schemaVersion", "compiler", "channel", "version", "revision", "bootstrapProtocol",
        "sourceSha256", "artifacts"}, "invalid toolchain fields")
    require(lock["compiler"] == "thlua" and lock["channel"] == "internal"
            and all(type(lock[k]) is int and lock[k] == 1 for k in ("schemaVersion", "bootstrapProtocol"))
            and re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.-]+)?", lock["version"])
            and re.fullmatch(r"[0-9a-f]{40}", lock["revision"])
            and re.fullmatch(HEX, lock["sourceSha256"]), "unsupported toolchain descriptor")
    require(isinstance(lock["artifacts"], dict) and target in lock["artifacts"],
            f"no pinned artifact for {target}")
    artifact = lock["artifacts"][target]
    require(isinstance(artifact, dict) and set(artifact) == {"file", "sha256"}
            and artifact["file"] == EXE and re.fullmatch(HEX, artifact["sha256"]),
            "invalid artifact name or digest")
    return artifact


def lockfile():
    lock = read(CONFIG / "toolchain.json")
    validate(lock, host())
    return lock


def paths(lock):
    key = Path(host(), validate(lock, host())["sha256"], EXE)
    return CACHE / key, OUT / "stage0" / key


def verify_file(path, expected):
    require(path.is_file() and not path.is_symlink() and sha(path) == expected,
            f"missing or incorrect immutable binary {path}")


def smoke(binary, version=None):
    with tempfile.TemporaryDirectory(prefix="thlua-smoke-") as work:
        root = Path(work)
        actual = clean_output(invoke([binary, "--version"], root, timeout=10)).strip()
        require(actual.startswith("thlua ") and (version is None or actual == f"thlua {version}"),
                f"unexpected version: {actual}")
        (root / "throot.thlua").write_text("const x:Integer = 6\nprint(x * 7)\n", encoding="utf-8")
        clean_output(invoke([binary, "compile", "throot.thlua", "-o", "out.lua"], root))
        require(clean_output(invoke([binary, "run", "out.lua"], root)) == "42\n", "run failed")
        require(clean_output(invoke([binary, "check", "--project", ".", "--json"], root)).strip()
                == "[]", "valid smoke program rejected")
        (root / "bad.thlua").write_text('const x:Integer = "bad"\n', encoding="utf-8")
        from .diagnostics import parse_check
        bad = parse_check(invoke([binary, "check", "bad.thlua", "--json"], root, codes=(1,)))
        require(any(row["file"] == "bad.thlua" and row["severity"] == 1 for row in bad),
                "negative smoke program produced no error")
        return actual


def pin(source, target, expected):
    verify_file(source, expected)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        # Exclusive creation avoids replacing another run's frozen artifact.
        with source.open("rb") as src, target.open("xb") as out:
            shutil.copyfileobj(src, out)
        target.chmod(0o755)
    verify_file(target, expected)


def install(lock, source=None):
    archive, stage = paths(lock)
    expected = validate(lock, host())["sha256"]
    if source is not None:
        pin(source, archive, expected)
    pin(archive, stage, expected)
    return stable(lock)


def stable(lock):
    archive, stage = paths(lock)
    for path in (archive, stage):
        verify_file(path, validate(lock, host())["sha256"])
    require(not stage.samefile(archive), "Stage 0 must be a separate copy")
    smoke(stage, lock["version"])
    return stage


def snapshot(lock, dest):
    """Read just the committed inputs. No checkout or changes to the Git index."""
    dest.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as work:
        archive = Path(work) / "sources.zip"
        invoke(["git", "-c", "core.autocrlf=false", "archive", "--format=zip",
                f"--output={archive}", lock["revision"], *INPUTS])
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                require((dest / name).resolve().is_relative_to(dest.resolve()), "invalid archive path")
            z.extractall(dest)
    require(source_hash(dest) == lock["sourceSha256"], "stable source snapshot mismatch")
    return dest


def build_hash(root):
    names = []
    for item in INPUTS:
        path = root / item
        names.extend(p.relative_to(root).as_posix() for p in
                     (path.rglob("*") if path.is_dir() else [path]) if not p.is_dir())
    return digest(hashes(root, names))


def build(root, target, profile="release", *, revision=None):
    flags = ["--locked", "--target-dir", target]
    if profile == "release":
        flags.append("--release")
    before = build_hash(root)
    for action in ("test", "build"):
        p = invoke(["cargo", action, *flags], root, timeout=1200)
        (target / f"{profile}-{action}.log").write_text(p.stdout + p.stderr, encoding="utf-8")
    require(build_hash(root) == before, "source changed during build")
    binary = target / profile / EXE
    version = smoke(binary)
    write(target / f"{profile}.json", dict(revision=revision or git("rev-parse", "HEAD"),
                                         inputs=before, sha256=sha(binary), version=version,
                                         rustc=invoke(["rustc", "-Vv"]).stdout.strip(),
                                         cargo=invoke(["cargo", "-V"]).stdout.strip(),
                                         cargoLock=sha(root / "Cargo.lock"), target=host()))
    return binary


def development(stage):
    binary = DEV / "release" / EXE
    record = read(DEV / "release.json")
    require(binary.is_file() and not binary.is_symlink() and not binary.samefile(stage),
            "missing Dev or aliased Stage 0")
    require(sha(binary) == record["sha256"] and record["inputs"] == build_hash(ROOT)
            and record["target"] == host(), "stale Dev compiler, run build-dev")
    smoke(binary)
    return binary
