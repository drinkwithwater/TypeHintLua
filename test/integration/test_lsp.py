"""Real stdio sessions and a deterministic interleaving of versioned edits."""
import json

from .process import EXTENSION_GLOBALS, IsolatedProcess, is_stage0
from .stdio import Session


def diagnostic(message, start, end):
    return {
        "message": message, "severity": 1,
        "range": {"start": {"line": 0, "character": start},
                  "end": {"line": 0, "character": end}},
    }


def logged(packet, event):
    return (packet.get("method") == "window/logMessage"
            and packet["params"]["message"].endswith(" " + event))


class LspTests(IsolatedProcess):
    def initialize(self, session, id=0):
        params = {"rootUri": self.cwd.as_uri(), "rootPath": None, "capabilities": {}}
        response = session.request(id, "initialize", params)
        capabilities = response["result"]["capabilities"]
        self.assertIs(capabilities["hoverProvider"], True)
        self.assertEqual(capabilities["textDocumentSync"]["change"], 1)
        session.send("initialized", {})

    def shutdown(self, session):
        self.assertEqual(session.request("stop", "shutdown"),
                         {"jsonrpc": "2.0", "id": "stop", "result": None})
        self.assertIsNone(session.process.poll())
        self.assertEqual(session.request("late", "textDocument/hover", {})["error"]["code"], -32600)
        session.send("exit")
        self.assertEqual(session.process.wait(timeout=5), 0)

    def check_revision(self, session, uri, version, text, expected):
        """Only the diagnostics between this run's start and finish are final."""
        offset = len(session.events)
        doc = {"uri": uri, "version": version}
        if version == 1:
            session.send("textDocument/didOpen", {
                "textDocument": dict(doc, languageId="thlua", text=text),
            })
        else:
            session.send("textDocument/didChange", {
                "textDocument": doc, "contentChanges": [{"text": text}],
            })
        session.wait(lambda p: logged(p, f"rerun start {version}"), f"start {version}")
        started = len(session.events)
        session.wait(lambda p: logged(p, f"rerun finish {version}"), f"finish {version}")

        def publications(packets):
            return [p["params"] for p in packets
                    if p.get("method") == "textDocument/publishDiagnostics"]

        interim = publications(session.events[offset:started])
        self.assertEqual(interim, [] if version == 1 else [dict(doc, diagnostics=[])])
        final = publications(session.events[started:])
        self.assertEqual([d for d in final if d["uri"] == uri], [dict(doc, diagnostics=expected)])
        return {d["uri"] for d in final}

    def exercise_edits(self, globals_dir=None):
        session = Session(self, globals_dir)
        self.initialize(session)
        uri = self.write("编辑.thlua", "").as_uri()
        uris = self.check_revision(session, uri, 1, 'local value:Integer = "中文"\nprint(value)\n',
                                   [diagnostic("type not match ", 6, 20)])
        if globals_dir is None:
            self.assertIn("thlua://global/basic.d.thlua", uris)
        else:
            self.assertTrue(any(u.startswith("file:") and u.endswith("/global/basic.d.thlua")
                                for u in uris), uris)
        self.check_revision(session, uri, 2, "local value:Integer = 42\nprint(value)\n", [])
        params = {"textDocument": {"uri": uri}, "position": {"line": 1, "character": 8}}
        hover = session.request("hover", "textDocument/hover", params)["result"]
        self.assertEqual(hover["contents"], {"kind": "plaintext", "value": "Integer"})
        definition = session.request("def", "textDocument/definition", params)["result"]
        self.assertEqual(len(definition), 1)
        self.assertEqual(definition[0]["uri"], uri)
        self.assertEqual(definition[0]["range"]["start"], {"line": 0, "character": 6})
        params["position"] = {"line": 10, "character": 0}
        for action in ("hover", "completion"):
            reply = session.request(f"empty-{action}", f"textDocument/{action}", params)
            self.assertIsNone(reply["result"])
        self.check_revision(session, uri, 3,
                            'local value:Struct{x=Integer,y=String}={x=1,y="s"}\nprint(value.x)\n', [])
        params["position"] = {"line": 1, "character": 12}
        fields = session.request("fields", "textDocument/completion", params)["result"]
        self.assertCountEqual(fields, [{"label": "x", "kind": 5}, {"label": "y", "kind": 5}])
        self.assertEqual(session.request("missing", "unknown/method", {})["error"]["code"], -32601)
        self.shutdown(session)

    def test_lsp_diagnostics_changes_shutdown_and_exit(self):
        self.exercise_edits()

    def test_hint_space_versions(self):
        """HS-10. Changing a type alias must affect an unchanged consumer."""
        session = Session(self)
        self.initialize(session)
        uri = self.write("aliases.thlua", "").as_uri()
        revisions = [
            ("Kind", "Integer", "1"), ("Kind", "String", "1"),
            ("Label", "String", '"new"'), ("Kind", "Integer", "1"),
        ]
        for version, (key, typ, value) in enumerate(revisions, 1):
            line = f"local focus:{key} = {value}"
            source = f"(@let.{key} = {typ})\n{line}\nprint(focus)\n"
            bad = version == 2
            self.write("fresh.thlua", source)
            fresh = self.cli("check", "fresh.thlua", "--json", status=int(bad))
            expected = [dict(file="fresh.thlua", line=2, column=7,
                             message="type not match ", severity=1)] if bad else []
            self.assertEqual(json.loads(fresh.stdout), expected)
            for d in expected:
                d["range"] = {side: {"line": d["line"]-1, "character": col}
                              for side, col in (("start", d["column"]-1), ("end", line.index("=")))}
                for name in ("file", "line", "column"):
                    del d[name]
            self.check_revision(session, uri, version, source, expected)
            if not bad:
                params = {"textDocument": {"uri": uri}, "position": {"line": 2, "character": 8}}
                for n in range(2):
                    reply = session.request(f"hint-{version}-{n}", "textDocument/hover", params)
                    self.assertEqual(reply["result"]["contents"]["value"], typ)
        self.shutdown(session)

    def test_lsp_with_extension_globals(self):
        self.exercise_edits(EXTENSION_GLOBALS)

    def test_recheck_cancellation_and_shutdown(self):
        self.write("doc.thlua", "")
        result = self.run_fixture("recheck.lua", EXTENSION_GLOBALS)
        self.assertEqual(result.stderr, "")
        actual = json.loads(result.stdout)
        expected = dict(versions=[1, 2, 3, 4, 4, 5, 6, 6], finishes=[1, 4, 6], closed=True)
        # Stage 0 finishes the fifth check inline and cancels via a queued close.
        previous = dict(versions=[1, 2, 3, 4, 4, 5, 5, 6, 6], finishes=[1, 4, 5, 6], closed=False)
        self.assertEqual(actual, previous if is_stage0(self.exe) else expected)
        self.observation = dict(status="PASS", expected=expected, actual=actual)

    def test_shutdown_during_recheck(self):
        session = Session(self)
        self.initialize(session)
        uri = self.write("waiting.thlua", "").as_uri()
        cleanup = self.write("cleanup.txt", "")
        # An unsignalled Future holds the checker at a controlled suspension
        # point. Each cleanup must run before the shutdown reply, not on exit.
        source = r'''(@do
            if lua.package.preload["thlua.utils.Future"] then
                local pending = lua.require("thlua.utils.Future").new()
                lua.print("WAITING-VERSION")
                local ok, reason = lua.pcall(pending.wait, pending)
                local file = lua.assert(lua.io.open("cleanup.txt", "a"))
                file:write("VERSION ", lua.tostring(reason), "\n")
                file:close()
                if not ok then lua.error(reason) end
            else
                lua.print("LEGACY-VERSION")
            end
        end)
        '''
        old = is_stage0(self.exe)
        for version in (1, 2):
            text = source.replace("VERSION", str(version))
            doc = dict(uri=uri, version=version)
            if version == 1:
                session.send("textDocument/didOpen", {
                    "textDocument": dict(doc, languageId="thlua", text=text),
                })
            else:
                session.send("textDocument/didChange", {
                    "textDocument": doc, "contentChanges": [{"text": text}],
                })
            marker = ("LEGACY-" if old else "WAITING-") + str(version)
            session.wait(lambda packet: logged(packet, marker), marker)
        self.assertEqual(session.request("stop", "shutdown"),
                         {"jsonrpc": "2.0", "id": "stop", "result": None})
        expected = ["1 interrupt by cancelSchedule()", "2 interrupt by cancelSchedule()"]
        actual = cleanup.read_text(encoding="utf-8").splitlines()
        self.assertEqual(actual, [] if old else expected)
        self.observation = dict(status="PASS", expected=expected, actual=actual)
        if not old:
            self.assertFalse(any(logged(packet, f"rerun finish {v}")
                                 for packet in session.events for v in (1, 2)))
            published = [p["params"] for p in session.events
                         if p.get("method") == "textDocument/publishDiagnostics"]
            self.assertEqual(published, [dict(uri=uri, version=2, diagnostics=[])])
        session.send("exit")
        self.assertEqual(session.process.wait(timeout=5), 0)

    def test_lsp_exit_without_shutdown_fails(self):
        session = Session(self)
        session.send("exit")
        self.assertEqual(session.process.wait(timeout=5), 1)

    def test_lsp_parse_error_recovers_and_uninitialized_request(self):
        session = Session(self)
        for body, code in ((b"{", -32700), (b"null", -32600)):
            with self.subTest(body=body):
                session.frame(body)
                error = session.wait(lambda p: "error" in p, "JSON-RPC error")
                self.assertIsNone(error["id"])
                self.assertEqual(error["error"]["code"], code)
        self.assertEqual(session.request(1, "textDocument/hover", {})["error"]["code"], -32002)
        self.initialize(session, 2)
        self.assertEqual(session.request(3, "initialize", {})["error"]["code"], -32600)
        self.assertEqual(session.request(4, "textDocument/hover", [])["error"]["code"], -32602)
        self.shutdown(session)

    def test_lsp_stale_diagnostics_after_syntax_error(self):
        """Known defect: v2 diagnostics are republished tagged v3. Review on any change."""
        self.write("doc.thlua", "")
        result = self.run_fixture("version_race.lua", EXTENSION_GLOBALS)
        syntax = diagnostic("syntax error : expect a 'Name'", 0, 100)
        stale = diagnostic("type not match ", 6, 16)
        actual = json.loads(result.stdout)
        self.assertEqual(actual, [
            {"version": 1, "diagnostics": []}, "rerun finish 1",
            {"version": 2, "diagnostics": []}, "checking second",
            {"version": 3, "diagnostics": [syntax]},
            {"version": 3, "diagnostics": [stale, syntax]}, "rerun finish 2",
            {"version": 4, "diagnostics": []},
            {"version": 4, "diagnostics": []}, "rerun finish 3",
        ], "Review the known stale-diagnostic baseline when version isolation changes")
        self.observation = {
            "status": "KNOWN_LSP",
            "reason": "第二版的类型错误随第三版的语法错误再次发布，版本号变成了 3。",
            "actual": actual,
        }
