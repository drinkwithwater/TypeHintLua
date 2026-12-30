"""BOOT-01/02/05 to 07/13. All mutation is confined to disposable fixtures."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bootstrap.scripts import toolchain as tc
from bootstrap.scripts.common import CONFIG, ROOT, decode, invoke, read, sha
from bootstrap.scripts.inventory import coverage_policy, inventory


class ToolchainTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.source = self.path / "input"
        self.source.write_bytes(b"reviewed")
        self.lock = read(CONFIG / "toolchain.json")
        self.lock["artifacts"] = {tc.host(): {"file": tc.EXE, "sha256": sha(self.source)}}

    def test_frozen_manifest_has_full_revision(self):
        lock = read(CONFIG / "toolchain.json")
        with patch.object(tc, "EXE", "thlua.exe"):
            tc.validate(lock, "x86_64-pc-windows-msvc")

    def test_active_archive_identity_and_sources(self):
        lock = read(CONFIG / "toolchain.json")
        record = read(CONFIG / "manifests" / f"{lock['revision'][:8]}-windows-x64.json")
        self.assertEqual(record["revision"], lock["revision"])
        self.assertEqual(record["sourceSha256"], lock["sourceSha256"])
        self.assertEqual(record["sha256"], lock["artifacts"][record["target"]]["sha256"])
        root = tc.snapshot(lock, self.path / "clean")
        self.assertEqual(tc.build_hash(root), record["inputs"])
        self.assertEqual(sha(root / "Cargo.lock"), record["cargoLock"])
        self.assertFalse((root / "thlua.lua").exists())
        self.assertFalse((root / "target").exists())
        self.assertEqual([entry["successful"] for entry in record["suite"]], [True, False])

    def test_versions_platform_fields_and_hash(self):
        tc.validate(self.lock, tc.host())
        for key, value in (("schemaVersion", True), ("revision", "HEAD"), ("channel", "latest"),
                           ("version", "vNext"), ("bootstrapProtocol", 2), ("sourceSha256", "xxx")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                tc.validate(dict(self.lock, **{key: value}), tc.host())
        for key, value in (("file", "../bad"), ("sha256", "0")):
            bad = deepcopy(self.lock)
            bad["artifacts"][tc.host()][key] = value
            with self.assertRaises(ValueError):
                tc.validate(bad, tc.host())
        with self.assertRaises(ValueError):
            tc.validate(self.lock, "unknown")
        with self.assertRaises(ValueError):
            decode('{"version": "a","version": "b"}')

    def test_install_restore_and_corruption(self):
        with patch.object(tc, "OUT", self.path / "out"), patch.object(tc, "CACHE", self.path / "archive"), \
                patch.object(tc, "smoke") as smoke:
            archive, stage = tc.paths(self.lock)
            with self.assertRaises(ValueError):
                tc.install(self.lock)
            tc.install(self.lock, self.source)
            self.assertFalse(archive.samefile(stage))
            stage.unlink()
            self.assertEqual(tc.install(self.lock).read_bytes(), b"reviewed")
            stage.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                tc.install(self.lock)
            self.assertEqual(stage.read_bytes(), b"modified")
            self.assertEqual(archive.read_bytes(), b"reviewed")
            archive.write_bytes(b"also modified")
            with self.assertRaises(ValueError):
                tc.stable(self.lock)
            self.assertEqual(smoke.call_count, 2)

    def test_bad_import_never_reaches_execution(self):
        self.source.write_bytes(b"unexpected")
        with patch.object(tc, "CACHE", self.path), patch.object(tc, "smoke") as smoke:
            with self.assertRaises(ValueError):
                tc.install(self.lock, self.source)
            smoke.assert_not_called()

    def test_wrong_executable_version(self):
        p = subprocess.CompletedProcess([], 0, "thlua 2.0.0\n", "")
        with patch.object(tc, "invoke", return_value=p), self.assertRaisesRegex(ValueError, "version"):
            tc.smoke(self.source, "1.0.0")

    def test_development_alias_or_stale_source(self):
        dev = self.path / "dev"
        binary = dev / "release" / tc.EXE
        binary.parent.mkdir(parents=True)
        binary.hardlink_to(self.source)
        tc.write(dev / "release.json", {"sha256": sha(binary), "inputs": "stale"})
        with patch.object(tc, "DEV", dev):
            with self.assertRaisesRegex(ValueError, "aliased"):
                tc.development(self.source)
            binary.unlink()
            binary.write_bytes(b"reviewed")
            with self.assertRaisesRegex(ValueError, "stale"):
                tc.development(self.source)

    def test_wrong_snapshot_digest(self):
        with self.assertRaisesRegex(ValueError, "snapshot mismatch"):
            tc.snapshot(dict(self.lock, sourceSha256="1"*64), self.path / "seed")

    def test_aborted_build_or_missing_program_is_not_a_diagnostic(self):
        with self.assertRaises(OSError):
            invoke([self.path / "missing"])
        with self.assertRaises(ValueError):
            invoke([sys.executable, "-c", "raise SystemExit(2)"])
        with self.assertRaises(subprocess.TimeoutExpired):
            invoke([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.1)

    def test_inventory_roles_match_host(self):
        rows = inventory(ROOT)
        self.assertEqual(sorted(rows), coverage_policy(self.lock, "S1", "dev")["sources"])
        for name in ("thlua/server/stdio.thlua", "thlua/server/json.lua"):
            self.assertEqual(rows[name]["role"], "host-replaced")
        self.assertEqual(rows["thlua/code/ParseEnv.lua"]["role"], "seed")
        self.assertFalse(rows["thlua/code/ParseEnv.d.thlua"]["compile"])
        self.assertTrue(rows["throot.thlua"]["compile"])

    def test_lua_precedence_and_literal_dependency(self):
        (self.path / "thlua").mkdir()
        (self.path / "throot.thlua").write_text('require "thlua.x"')
        for suffix in ("lua", "thlua", "d.thlua"):
            (self.path / "thlua" / ("x." + suffix)).touch()
        rows = inventory(self.path)
        self.assertEqual(rows["throot.thlua"]["literalDependencies"], ["thlua.x"])
        self.assertEqual(rows["thlua/x.thlua"]["role"], "shadowed")
        self.assertEqual(sum(v["embedded"] for v in rows.values()), 1)
