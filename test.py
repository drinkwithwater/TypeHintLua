"""Build and run the repository's Rust, language, CLI, and LSP tests."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "test"))
    from harness.runner import run
    from properties.suite import add_options, configure

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, help="test an existing executable without rebuilding")
    parser.add_argument("--no-build", action="store_true", help="skip Cargo build/unit tests")
    parser.add_argument("--release", action="store_true", help="build/test the release profile")
    parser.add_argument("--filter", default="", help="substring of a test ID, old case name or specification rule")
    parser.add_argument("--spec-strict", action="store_true", help="fail on known type specification gaps")
    parser.add_argument("--list", action="store_true", help="list Python tests without building/running")
    add_options(parser)
    args = parser.parse_args()
    configure(args, parser)
    binary = (args.binary.resolve() if args.binary else root / "target" /
              ("release" if args.release else "debug") / ("thlua.exe" if os.name == "nt" else "thlua"))
    if not (args.no_build or args.binary or args.list):
        profile = ["--release"] if args.release else []
        for command in (["cargo", "test", "--locked", *profile], ["cargo", "build", "--locked", *profile]):
            subprocess.run(command, cwd=root, check=True)
    os.environ["THLUA_TEST_BINARY"] = str(binary)
    return run(args, parser)


if __name__ == "__main__":
    sys.exit(main())
