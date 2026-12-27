"""A small LSP client that preserves notifications between responses."""
import json
import queue
import subprocess
import threading
import time


def read_packet(stream):
    length = None
    while True:
        line = stream.readline()
        if not line:
            raise EOFError("server closed stdout")
        if line == b"\r\n":
            break
        field, value = line.split(b":", 1)
        if field.lower() == b"content-length":
            if length is not None:
                raise ValueError("duplicate Content-Length")
            length = int(value)
    if length is None or length < 0:
        raise ValueError("missing or invalid Content-Length")
    raw = stream.read(length)
    if len(raw) != length:
        raise EOFError("truncated JSON-RPC body")
    packet = json.loads(raw)
    if not isinstance(packet, dict) or packet.get("jsonrpc") != "2.0":
        raise ValueError(f"invalid JSON-RPC packet: {packet!r}")
    return packet


class Session:
    def __init__(self, case, globals_dir=None):
        args = [case.exe, "lsp", "--stdio"]
        if globals_dir is not None:
            args.extend(["--global", globals_dir])
        self.process = subprocess.Popen(
            args, cwd=case.cwd, env=case.env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.events = []
        self.incoming = queue.Queue()
        self.errors = bytearray()
        self.readers = [
            threading.Thread(target=self._receive, daemon=True),
            threading.Thread(target=self._drain_stderr, daemon=True),
        ]
        case.addCleanup(self.close)
        for thread in self.readers:
            thread.start()

    def _receive(self):
        try:
            while True:
                self.incoming.put(read_packet(self.process.stdout))
        except Exception as exc:
            self.incoming.put(exc)

    def _drain_stderr(self):
        while data := self.process.stderr.read1(4096):
            self.errors.extend(data)

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=5)
        for thread in self.readers:
            thread.join(timeout=5)
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            stream.close()

    def frame(self, body):
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        self.process.stdin.write(header + body)
        self.process.stdin.flush()

    def send(self, method, params=None, id=None):
        packet = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            packet["params"] = params
        if id is not None:
            packet["id"] = id
        self.frame(json.dumps(packet, ensure_ascii=False).encode("utf-8"))

    def wait(self, predicate, label="message"):
        end = time.monotonic() + 20
        while (remaining := end - time.monotonic()) > 0:
            try:
                packet = self.incoming.get(timeout=remaining)
            except queue.Empty:
                break
            if isinstance(packet, Exception):
                raise AssertionError(f"waiting for {label}: {self._context()}") from packet
            self.events.append(packet)
            if predicate(packet):
                return packet
        raise AssertionError(f"timeout waiting for {label}: {self._context()}")

    def _context(self):
        recent = [(p.get("method"), p.get("id")) for p in self.events[-8:]]
        return f"recent packets={recent}, stderr={self.errors.decode('utf-8', errors='replace')}"

    def request(self, id, method, params=None):
        self.send(method, params, id=id)
        return self.wait(lambda p: p.get("id") == id, f"{method} response {id!r}")
