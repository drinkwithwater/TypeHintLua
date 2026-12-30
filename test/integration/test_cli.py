"""CLI, host bridge and compatibility behavior of a standalone distribution."""
import json

from .process import IsolatedProcess, is_stage0


class CliTests(IsolatedProcess):
    def test_compile_and_run_with_args(self):
        self.write("hello.thlua", "const value:Integer = 42\nprint(value, arg[0], arg[1])\n")
        compiled = self.cli("thc", "hello.thlua", "-o", "hello.lua")
        self.assertEqual(compiled.stdout, "")
        self.assertEqual((self.cwd / "hello.lua").read_text(encoding="utf-8"),
                         "local value = 42\nprint(value, arg[0], arg[1])\n")
        for script in ("hello.thlua", "hello.lua"):
            with self.subTest(script=script):
                self.assertEqual(self.cli("run", script, "世界").stdout, f"42\t{script}\t世界\n")

    def test_compile_stdout_and_syntax_error_preserves_output(self):
        self.write("ok.thlua", "const value:Integer = 42\n")
        self.assertEqual(self.cli("compile", "ok.thlua").stdout, "local value = 42\n")
        self.write("broken.thlua", "local =\n")
        previous = self.write("keep.lua", "keep\r\n")
        error = self.cli("compile", "broken.thlua", "-o", "keep.lua", status=1)
        self.assertEqual(error.stdout, "")
        self.assertIn("broken.thlua:0 syntax error : expect a 'Name'", error.stderr)
        self.assertEqual(previous.read_bytes(), b"keep\r\n")

    def test_bad_arguments_and_io_status(self):
        source = self.write("same.thlua", "const value = 1")
        for args, reason in (
            (("unknown",), "unknown command"),
            (("compile",), "expected compile"),
            (("lsp", "--socket"), "unexpected lsp argument"),
            (("check", "--project"), "--project needs a directory"),
            (("check", "same.thlua", "--project", "."), "choose a file or --project"),
            (("compile", "same.thlua", "-o", "same.thlua"), "output must differ from input"),
            (("compile", "same.thlua", "-o", "./same.thlua"), "output must differ from input"),
            (("compile", "missing.thlua"), "thlua:"),
        ):
            with self.subTest(args=args):
                error = self.cli(*args, status=2)
                self.assertEqual(error.stdout, "")
                self.assertIn(reason, error.stderr)
        self.assertEqual(source.read_bytes(), b"const value = 1")

    def test_check_and_project_use_embedded_globals(self):
        self.write("app/good.thlua", 'const value:Integer = 42\nprint(value)\n')
        self.write("app/throot.thlua", 'require "good"\n')
        project = self.cli("check", "--project", "app", "--json")
        self.assertEqual(json.loads(project.stdout), [])
        self.write("bad.thlua", 'local value:Integer = "wrong"\n')
        bad = self.cli("the", "bad.thlua", "--json", status=1)
        self.assertEqual(json.loads(bad.stdout), [{
            "file": "bad.thlua", "line": 1, "column": 7,
            "severity": 1, "message": "type not match ",
        }])

    def test_json_and_async_host_contract(self):
        result = self.run_fixture("host.lua")
        self.assertEqual(result.stdout, "json ok\nasync ok\nclock ok\n")

    def test_boot_and_playground(self):
        self.write("bad.thlua", 'local x:Integer = "bad"\n')
        result = self.run_fixture("entry_points.lua")
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "[ERROR]\tbad.thlua:1,7\ttype not match ")
        self.assertRegex(lines[1], r"^\d+(?:\.\d+)?(?:e[-+]?\d+)?$")
        self.assertEqual(lines[-1], "playground ok")
        # The pinned boot script reads the obsolete _hashToTypeSet after printing.
        old = is_stage0(self.exe)
        if old:
            self.assertEqual(lines[2], "ERROR:\tforget error\tLuaError:embedded/thlua/boot.lua:30: "
                             "bad argument #1 to 'for iterator' (table expected, got nil)")
            self.assertEqual(lines[3], "stack traceback:")
            self.assertTrue(all(line.startswith("\t") for line in lines[4:-1]))
        else:
            self.assertEqual(lines[2:-1], [])
        self.observation = dict(status="PASS", expected={"bootError": None},
                                actual={"bootError": lines[2] if len(lines) > 3 else None})

    def test_legacy_testcase_reports_failures(self):
        good, bad = "local value:Integer=3", 'local value:Integer="wrong"'
        for name, source, reason in (
            ("valid", good, None),
            ("expected", bad + " --E", None),
            ("unmarked", bad, "type not match"),
            ("missing", good + " --E", "line 1: expected diagnostic missing"),
            ("comment", good + " --Example of an ordinary comment", None),
            ("explained", bad + " --E: incompatible assignment", None),
            ("wrong severity", bad + " --W", "type not match"),
            ("info", "(@print(Integer)) --I", None),
        ):
            with self.subTest(scenario=name):
                result = self.run_fixture("markers.lua", source + "\n", status=int(bool(reason)))
                if reason:
                    self.assertIn("compatibility test", result.stderr)
                    self.assertIn(reason, result.stderr)
                    self.assertEqual(result.stdout, "")
                else:
                    self.assertEqual(result.stdout, "ok\n")
