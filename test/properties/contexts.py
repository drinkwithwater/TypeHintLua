"""Source observations for contracts affected by binding and flow context."""
from functools import lru_cache

from harness.catalog import TEST, diagnostics, load
from internal import test_type_algebra

from .host import check_source
from .replay import canonical


@lru_cache(maxsize=1)
def fixed():
    cases = {case["name"]: case for case in load()[0]}

    def fixture(name):
        case = cases["conformance/" + name]
        return {"case": name, "source": (TEST / case["source"]).read_text(encoding="utf-8"),
                "expected": diagnostics(case["diagnostics"])}

    return {
        "CTX-01": {"plan": "binding", "cases": [fixture("relationships/" + name) for name in (
            "write_permission", "write_type", "proper_subset", "interface_casts")]},
        "CTX-02": {"plan": "projection", "cases": [fixture("basic/branch_projections"),
                                                   fixture("functions/correlation")]},
        "CTX-03": {"plan": "readiness", "probe": "G10"},
    }


def evaluate(instance):
    if instance == fixed()["CTX-03"]:
        # Reuse the actual scheduler probe, including its isolation and cleanup.
        probe = next(p for p in test_type_algebra.CASES if p["id"] == "G10")
        test_type_algebra.TypeAlgebraTests().run_probe(probe)
        return 1, []
    failures = []
    for case in instance["cases"]:
        actual = check_source(case["source"])
        if case["expected"] != actual:
            failures.append({"id": case["case"], "expected": case["expected"], "actual": actual})
    return len(instance["cases"]), failures


def expected_count(instance):
    return 1 if instance["plan"] == "readiness" else len(instance["cases"])


def candidates(instance):
    if len(instance.get("cases", [])) > 1:
        for case in instance["cases"]:
            yield {"plan": instance["plan"], "cases": [case]}


def validate(code, instance):
    original = fixed()[code]
    # Only snapshots of registered inputs can reach the checker.
    if canonical(instance) not in {canonical(item) for item in (original, *candidates(original))}:
        raise ValueError(f"{code}: replay does not match the registered fixtures")
