"""Observe an immutable source pair and preserve all four independent runs."""
from datetime import datetime, timezone
import shutil
import subprocess

from .common import (CONFIG, OUT, ROOT, git, read, require, sha, source_hash, source_names, write)
from .diagnostics import check, delta
from .inventory import audit, compile_modules, coverage, inventory
from .toolchain import build_hash, development, snapshot, stable


def report_folder():
    token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    folder = OUT / "reports" / git("rev-parse", "HEAD") / token
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def copy_current(dest):
    before = source_hash(ROOT)
    for name in source_names(ROOT):
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    require(before == source_hash(dest) == source_hash(ROOT), "source changed during snapshot")
    return dest


def observe(binary, root, lock, folder, strict=False, compile_all=True):
    folder.mkdir(parents=True, exist_ok=False)
    rows = inventory(root)
    identity = dict(binary=str(binary), sha256=sha(binary), sources=source_hash(root))
    write(folder / "input.json", identity)
    policy = read(CONFIG / "baselines/compatibility.json")
    require(policy["schemaVersion"] == 1 and policy["revision"] == lock["revision"],
            "stale coverage policy")
    result = dict(**identity, accepted=False)
    if compile_all:
        emitted = compile_modules(binary, root, rows, folder / "generated")
        write(folder / "compile.json", emitted)
        result["compile"] = emitted
    diagnostics = check(binary, root, lock, strict)
    write(folder / "self-check.json", diagnostics)
    result["check"] = diagnostics
    observations = coverage(binary, root)
    write(folder / "observed.json", observations)
    result["coverage"] = audit(rows, observations, policy)
    if result["coverage"]["drift"]:
        result["coverage"]["kind"] = "DIFF-06"
    write(folder / "inventory.json", rows)
    require(sha(binary) == identity["sha256"] and source_hash(root) == identity["sources"],
            "input changed while checking")
    result["accepted"] = (diagnostics["accepted"] and not result["coverage"]["drift"]
                          and not result.get("compile", {}).get("failures"))
    return result


def differences(left, right):
    return {k: dict(before=left.get(k), after=right.get(k)) for k in sorted(left.keys() | right.keys())
            if left.get(k) != right.get(k)}


def compare_cells(cells):
    require(set(cells) == {"D1", "D2", "D3", "D4"}, "incomplete matrix")
    compiled, diagnostics = {}, {}
    for a, b in [("D1", "D3"), ("D2", "D4"), ("D1", "D2"), ("D3", "D4")]:
        if "error" in cells[a] or "error" in cells[b]:
            continue
        key = a + "-" + b
        left, right = cells[a], cells[b]
        c0, c1 = left["check"], right["check"]
        diagnostics[key] = dict(changes=delta(c0["diagnostics"], c1["diagnostics"]),
                                observations=[c0["observation"], c1["observation"]])
        compiled[key] = differences(left["compile"]["records"], right["compile"]["records"])
    # Across different source versions compilation changes are expected. On identical
    # input, changed Lua needs review, even when its current smoke tests still pass.
    accepted = (all(c["accepted"] for c in cells.values())
                and not compiled["D1-D3"] and not compiled["D2-D4"])
    return dict(accepted=accepted, compiled=compiled, diagnostics=diagnostics)


def matrix(folder, lock):
    baseline = stable(lock)
    before = build_hash(ROOT)
    sources = [snapshot(lock, folder / "S0"), copy_current(folder / "S1")]
    cells = {}
    for index, compiler in enumerate(("stable", "dev")):
        for source, root in enumerate(sources):
            key = "D" + str(1 + 2 * index + source)
            print(f"{key}: {compiler} x S{source}", flush=True)
            try:
                binary = baseline if not index else development(baseline)
                row = observe(binary, root, lock, folder / key)
            except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as exc:
                row = dict(accepted=False, error=str(exc), kind="DIFF-07")
            cells[key] = row
            write(folder / key / "result.json", row)
    result = compare_cells(cells)
    write(folder / "compile-diff.json", result.pop("compiled"))
    write(folder / "diagnostic-diff.json", result.pop("diagnostics"))
    result["cells"] = {k: {f: v for f, v in row.items() if f != "compile"} for k, row in cells.items()}
    for label, row in cells.items():
        if "compile" in row:
            result["cells"][label]["compileFailures"] = row["compile"]["failures"]
    require(before == build_hash(ROOT), "build inputs changed during matrix")
    return result


def finish(folder, result):
    write(folder / "summary.json", result)
    lines = ["# Bootstrap verification", "", "PASS" if result["accepted"] else "REVIEW", ""]
    if result.get("error"):
        lines.append(result["error"])
    for key, cell in result.get("cells", {}).items():
        if "error" in cell:
            lines.append(f"- {key} {cell['error']}")
            continue
        d = cell["check"]
        lines.append(f"- [{key}]({key}/result.json) {d['status']} ({d['observation']}), "
                     f"{len(d['diagnostics'])} diagnostics, coverage changes {len(cell['coverage']['drift'])}, "
                     f"compilation failures {len(cell.get('compileFailures', []))}")
    if "suite" in result:
        lines.extend(["", " / ".join(f"{k} {v}" for k, v in result["suite"].items())])
    for name in ("compile-diff", "diagnostic-diff", "suite-diff"):
        if (folder / (name + ".json")).is_file():
            lines.append(f"- [{name}]({name}.json)")
    (folder / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[2], folder / "summary.md")
    return int(not result["accepted"])
