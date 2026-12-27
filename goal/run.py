"""Run the internal type API tests with an existing thlua executable."""
import argparse
import os
from pathlib import Path
import sys
import unittest


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "test"))
    from internal.test_type_algebra import CASES, DEFAULT_BINARY, TypeAlgebraTests, method_name

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=os.environ.get("THLUA_TEST_BINARY", DEFAULT_BINARY))
    parser.add_argument("--filter", default="", help="substring of ID, script name or title")
    parser.add_argument("--list", action="store_true", help="print selected probes without running")
    parser.add_argument("--strict", action="store_true", help="compatibility flag, all probes are strict")
    args = parser.parse_args()
    selected = [case for case in CASES if args.filter.casefold() in " ".join(case.values()).casefold()]
    if not selected:
        parser.error("no probes matched")
    if args.list:
        for case in selected:
            print(f"{case['id']} guard: {case['script']}  {case['title']}")
        return 0
    if not args.binary.is_file():
        parser.error(f"executable missing: {args.binary}, run cargo build --locked first")
    os.environ["THLUA_TEST_BINARY"] = str(args.binary.resolve())
    suite = unittest.TestSuite(TypeAlgebraTests(method_name(case)) for case in selected)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    sys.exit(main())
