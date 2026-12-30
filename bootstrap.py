"""Manage a local bootstrap baseline. No command promotes or publishes an artifact."""
import argparse
from pathlib import Path
import subprocess
import sys

from bootstrap.scripts import toolchain as tc
from bootstrap.scripts.common import CONFIG, OUT, ROOT, git, read, require, sha, write
from bootstrap.scripts.compare import copy_current, finish, matrix, observe, report_folder
from bootstrap.scripts.inventory import coverage_policy, inventory
from bootstrap.scripts.suite import dual_suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("info", "inventory", "verify", "build-dev", "compare", "verify-all"):
        commands.add_parser(name)
    seed = commands.add_parser("build-seed", help="rebuild a detached source snapshot without Stage 0")
    seed.add_argument("--debug", action="store_true")
    install = commands.add_parser("install", help="restore from the verified local archive")
    install.add_argument("--from-file", type=Path, help="import an exact pinned binary")
    self_check = commands.add_parser("check-self")
    self_check.add_argument("--compiler", choices=("stable", "dev"), default="stable")
    self_check.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    command = args.command
    lock = read(CONFIG / "toolchain.json")
    if command == "inventory":
        rows = inventory(ROOT)
        write(OUT / "inventory.json", rows)
        policy = coverage_policy(lock, "S1", "dev")
        print(len(rows), "inputs", OUT / "inventory.json")
        if sorted(rows) != policy["sources"]:
            print("REVIEW", sorted(set(rows) ^ set(policy["sources"])))
            return 1
        return 0
    if command == "build-dev":
        print(tc.build(ROOT, tc.DEV))
        return 0
    if command == "build-seed":
        folder = report_folder()
        profile = "debug" if args.debug else "release"
        root = tc.snapshot(lock, folder / "seed")
        binary = tc.build(root, folder / "build", profile, revision=lock["revision"])
        print(binary, sha(binary))
        return 0
    tc.validate(lock, tc.host())
    if command == "info":
        archive, stage = tc.paths(lock)
        for role, path in (("Archive", archive), ("Stage 0", stage), ("Dev", tc.DEV / "release" / tc.EXE)):
            print(role, path, sha(path) if path.is_file() else "not installed")
        print("Pinned", lock["version"], lock["revision"], tc.host())
        return 0
    if command == "install":
        print(tc.install(lock, args.from_file))
        return 0
    if command == "verify":
        print(tc.stable(lock), "OK")
        return 0
    folder = report_folder()
    result = dict(accepted=False, command=command, revision=git("rev-parse", "HEAD"),
                  pinned=lock["revision"], platform=tc.host())
    write(folder / "environment.json", dict(result, toolchain=lock, python=sys.version))
    try:
        if command == "check-self":
            stable = tc.stable(lock)
            binary = stable if args.compiler == "stable" else tc.development(stable)
            row = observe(binary, copy_current(folder / "S1"), lock, folder / args.compiler,
                          source="S1", compiler=args.compiler, strict=args.strict, compile_all=False)
            write(folder / args.compiler / "result.json", row)
            result.update(accepted=row["accepted"], cells={args.compiler: row}, strict=args.strict)
            print(row["check"]["status"], row["check"]["observation"], len(row["check"]["diagnostics"]))
        else:
            result.update(matrix(folder, lock))
            if command == "verify-all":
                stable = tc.stable(lock)
                suite = dual_suite(folder, stable, tc.development(stable))
                result["suite"] = suite["counts"]
                result["accepted"] &= suite["accepted"]
                require(sha(tc.stable(lock)) == result["cells"]["D1"].get("sha256")
                        and sha(tc.development(stable)) == result["cells"]["D4"].get("sha256"),
                        "toolchain changed during tests")
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as err:
        result.update(error=str(err), accepted=False)
        print(err, file=sys.stderr)
    return finish(folder, result)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print(f"bootstrap: {error}", file=sys.stderr)
        sys.exit(2)
