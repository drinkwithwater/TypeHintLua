"""Run the canonical test driver without touching its normal reports."""
from collections import Counter
import shutil
import sys
import subprocess

from .common import CONFIG, ENV, ROOT, clean_output, digest, invoke, read, require, write


def suite_input(dest):
    dest.mkdir(parents=True)
    for name in ("test", "goal", "docs/type-spec", "3rd/vscode-lsp/server/global"):
        shutil.copytree(ROOT / name, dest / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(ROOT / "test.py", dest / "test.py")


def validate_report(data, code, binary, ids, strict):
    mode = "spec-strict" if strict else "regression"
    rows = data["results"]
    actual = [r["id"] for r in rows]
    require(data["mode"] == mode and data["binary"] == str(binary)
            and data["filter"] == "" and ids and len(set(ids)) == len(ids)
            and actual == ids, "wrong compiler, mode, missing or repeated test")
    counts = Counter(r["status"] for r in rows)
    require(counts == data["counts"] and code in (0, 1)
            and data["successful"] is (code == 0), "inconsistent suite report")
    if not strict:
        expected = {"PASS", "KNOWN_GAP", "KNOWN_FAILURE", "KNOWN_LSP"}
        require((code == 0) == (set(counts) <= expected), "regression exit disagrees with observations")
    return {r["id"]: r for r in rows}


def run_suite(folder, binary, strict=False):
    folder.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, "test.py", "--binary", str(binary)]
    listing = clean_output(invoke([*args, "--list"], folder)).splitlines()
    ids = listing[:-1]
    require(listing and listing[-1] == f"{len(ids)} tests", "invalid suite inventory")
    mode = "spec-strict" if strict else "regression"
    if strict:
        args.append("--spec-strict")
    with (folder / (mode + ".log")).open("wb") as log:
        p = subprocess.run(args, cwd=folder, env=ENV, stdin=subprocess.DEVNULL, stdout=log,
                           stderr=subprocess.STDOUT, timeout=2400)
    data = read(folder / "target/test-results" / (mode + ".json"))
    return validate_report(data, p.returncode, binary, ids, strict)


def classify(old, new):
    if "ERROR" in (old["status"], new["status"]) or "SKIPPED" in (old["status"], new["status"]):
        return "probe-or-runner-error" if old["id"].startswith(("property.", "internal.")) else "error"
    if digest(old.get("expected")) != digest(new.get("expected")):
        return "different-targets"
    if "actual" in old and "expected" in old:
        left, right = digest(old["actual"]), digest(new["actual"])
        target = digest(old["expected"])
    elif "property" in old:
        left, right = digest(old["failures"]), digest(new["failures"])
        target = digest([])
        if left == right and any(old.get(k) != new.get(k) for k in ("planned", "checks", "blocked", "generation")):
            return "changed-coverage"
    else:
        left, right, target = old["status"], new["status"], "PASS"
    if left == right:
        return "unchanged-pass" if left == target else "unchanged-gap"
    if right == target:
        return "resolved"
    return "regression" if left == target else "changed-gap"


def compare_suites(old, new, policy):
    require(old and old.keys() == new.keys(), "unmatched test IDs")
    dev_only = policy["devOnly"]
    require(isinstance(dev_only, dict) and all(k in old and isinstance(reason, str) and reason.strip()
                                               for k, reason in dev_only.items()), "invalid version scope")
    totals, changes = Counter(), {}
    ok = True
    for name, current in new.items():
        previous = old[name]
        category = classify(previous, current)
        if name in dev_only and category not in ("probe-or-runner-error", "error"):
            category = "dev-only"
        totals[category] += 1
        if category != "unchanged-pass":
            changes[name] = dict(category=category, stable=previous["status"], dev=current["status"],
                                 reason=dev_only.get(name) or current.get("reason"))
        # Dev must satisfy the canonical regression suite even for new features.
        allowed = {"PASS", "KNOWN_GAP", "KNOWN_FAILURE", "KNOWN_LSP"}
        ok &= current["status"] in allowed and (category == "dev-only" or
              (category in ("unchanged-pass", "unchanged-gap") and previous["status"] in allowed))
    return dict(accepted=ok, counts=dict(totals), reviewed=changes)


def dual_suite(report, stable, dev):
    rows = []
    # Freeze the harness, fixtures and public targets before either run starts.
    template = report / "suite-input"
    suite_input(template)
    for label, binary in (("stable", stable), ("dev", dev)):
        folder = report / ("suite-" + label)
        shutil.copytree(template, folder)
        print(f"Running {label} regression suite in {folder}", flush=True)
        rows.append(run_suite(folder, binary))
    result = compare_suites(*rows, read(CONFIG / "baselines/compatibility.json"))
    write(report / "suite-diff.json", result)
    return result
