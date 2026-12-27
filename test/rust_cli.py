"""Compatibility entry point: python test/rust_cli.py [path/to/thlua.exe]."""
from pathlib import Path
import sys
import unittest

from integration import test_cli, test_lsp
from integration.process import binary_path
from integration.stdio import Session


BINARY = binary_path()


class Standalone(test_cli.CliTests, test_lsp.LspTests):
    """Keep the original test names and helper used by local LSP probes."""
    def executable(self):
        return BINARY

    def lsp(self, global_directory=None):
        session = Session(self, global_directory)
        return session.process, session.send, session.wait


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        BINARY = Path(sys.argv.pop(1)).resolve()
    unittest.main()
