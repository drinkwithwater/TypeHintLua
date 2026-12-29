"""Data-only, versioned replay records and failure-preserving reductions."""
import hashlib
import json
from pathlib import Path
import re

from harness.catalog import ROOT, read_json

DIRECTORY = ROOT / "target/test-results/properties"


def canonical(data):
    # In particular, JSON true and 1 must not compare equal.
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def save(record, folder=DIRECTORY):
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(canonical(record).encode()).hexdigest()[:20]
    path = folder / f"{record['property']}-{digest}.json"
    if not path.exists():
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    return path


def load_record(path, registry):
    record = read_json(Path(path))
    if (not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1
            or not isinstance(record.get("property"), str) or record["property"] not in registry
            or not isinstance(record.get("instance"), dict) or not record["instance"]):
        raise ValueError("expected a version 1 property replay with a registered ID and concrete input")
    canonical(record)
    code = record["property"]
    if "parent" in record or "assertion" in record:
        if (not isinstance(record.get("parent"), str)
                or not re.fullmatch(re.escape(code) + r"-[0-9a-f]{20}\.json", record["parent"])
                or not isinstance(record.get("assertion"), str) or not record["assertion"].strip()):
            raise ValueError("invalid counterexample parent or assertion")
    generation = record.get("generation")
    if generation is not None:
        if (not isinstance(generation, dict)
                or generation.keys() != {"version", "count", "seed", "width", "depth"}
                or not all(type(v) is int for v in generation.values())
                or generation["version"] != 1 or not 1 <= generation["count"] <= 120
                or not 1 <= generation["width"] <= 4 or not 1 <= generation["depth"] <= 4):
            raise ValueError("invalid generator metadata")
    if "result" in record:
        result = record["result"]
        if not isinstance(result, dict):
            raise ValueError("invalid recorded property result")
        if set(result) == {"error"}:
            if not isinstance(result["error"], str):
                raise ValueError("invalid recorded error")
        else:
            if (set(result) - {"checks", "planned", "failures", "blocked"}
                    or type(result.get("checks")) is not int or type(result.get("planned")) is not int
                    or not 0 < result["checks"] <= result["planned"]):
                raise ValueError("invalid recorded comparison counts")
            validate_failures(result.get("failures"))
            blocked = result["checks"] < result["planned"]
            if (blocked != ("blocked" in result) or blocked and (
                    code not in {"FIN-01", "TUP-01", "TUP-02", "TUP-03", "TUP-04", "TUP-06"}
                    or not result["failures"]
                    or not isinstance(result["blocked"], str) or not result["blocked"].strip())):
                raise ValueError("inconsistent recorded comparison counts")
            if blocked and code.startswith("TUP-"):
                from . import tuples
                tuples.validate(code, record["instance"])
                if (tuples.expected_count(record["instance"]) != result["planned"]
                        or not tuples.can_block(record["instance"], result["checks"], result["failures"])):
                    raise ValueError("unjustified missing tuple observations")
            if code.startswith("GRAPH-"):
                from .suite import adapter_for
                adapter = adapter_for(code)
                adapter.validate(code, record["instance"])
                if adapter.expected_count(record["instance"]) != result["planned"]:
                    raise ValueError("recorded count does not match the graph queries")
            check_failure_count(code, result["checks"], result["failures"])
    # Only the property ID and data drive the replay. Never load a command,
    # module, binary, expected failure or allowance from the record.
    return record


def validate_failures(failures):
    if not isinstance(failures, list):
        raise ValueError("expected a list of failures")
    ids = set()
    for item in failures:
        if (not isinstance(item, dict) or item.keys() != {"id", "actual", "expected"}
                or not isinstance(item["id"], str) or not item["id"].strip()
                or item["id"] in ids or canonical(item["expected"]) == canonical(item["actual"])):
            raise ValueError(f"invalid or duplicate assertion: {item}")
        ids.add(item["id"])


def check_failure_count(code, count, failures):
    # Diagnostics outside the selected lines are extra evidence, separate
    # from the number of individual source assignments under test.
    outside = code == "SRC-01" and any(f["id"] == "outside-assertions" for f in failures)
    if len(failures) > count + int(outside):
        raise ValueError(f"{code}: more failed comparisons than executed checks")


def observe(code, adapter, instance):
    adapter.validate(code, instance)
    count, failures = adapter.evaluate(instance)
    validate_failures(failures)
    planned = adapter.expected_count(instance)
    if (type(count) is not int or type(planned) is not int or not 0 < count <= planned
            or count < planned and not (hasattr(adapter, "can_block")
                                        and adapter.can_block(instance, count, failures))):
        raise ValueError(f"{code}: executed {count!r} checks, expected {planned!r}")
    check_failure_count(code, count, failures)
    result = {"checks": count, "planned": planned, "failures": failures}
    if count < planned:
        result["blocked"] = ("Tuple construction failed. Dependent queries were not run."
                             if code.startswith("TUP-") else
                             "Dependent laws cannot be evaluated after a failed premise.")
    return result


def signature(code, failure):
    if code == "SRC-01" and failure["id"] in ("number", "string"):
        # Removing a preceding assignment moves the source line. All other
        # coordinates and the full diagnostics are compared and saved.
        failure = {"id": failure["id"], **{
            key: [{k: v for k, v in d.items() if k != "line"} for d in failure[key]]
            for key in ("expected", "actual")
        }}
    return canonical(failure)


def reduction_units(code, failures):
    """Keep every failed direction, operation and session of a correlated sample."""
    units = {}
    for failure in failures:
        key = failure["id"]
        if code in {"TUP-03", "TUP-04", "TUP-06", "GRAPH-03", "GRAPH-04", "GRAPH-06", "GRAPH-07",
                    "GRAPH-08", "GRAPH-09", "GRAPH-10", "GRAPH-11", "GRAPH-12"}:
            # A warm-only failure must not shrink to a failure in both runs.
            key = key.split("/", 1)[0]
        units.setdefault(key, []).append(signature(code, failure))
    return units


def shrink(code, adapter, instance, original, budget):
    """Greedy, bounded shrinking. A paired observation is one indivisible assertion."""
    if budget <= 0 or not original["failures"]:
        raise ValueError("shrinking requires a failure and a positive budget")
    repeated = observe(code, adapter, instance)
    if canonical(repeated) != canonical(original):
        raise ValueError("original failure did not reproduce in a fresh run")
    cache = {canonical(instance): original}
    results = []
    attempts = 0
    # Work on separate copies of the original so siblings cannot consume a
    # prerequisite. A single budget bounds the whole batch, not each assertion.
    units = reduction_units(code, original["failures"])
    for assertion, target in units.items():
        if attempts >= budget:
            break
        current, observed = instance, original
        start = attempts
        reason = "no-smaller-candidate"
        while attempts < budget:
            for candidate in adapter.candidates(current):
                key = canonical(candidate)
                if len(key) >= len(canonical(current)):
                    continue
                if key not in cache:
                    if attempts >= budget:
                        break
                    attempts += 1
                    cache[key] = observe(code, adapter, candidate)
                trial = cache[key]
                if any(f["id"] == "outside-assertions" for f in trial["failures"]):
                    continue
                if reduction_units(code, trial["failures"]).get(assertion) == target:
                    current, observed = candidate, trial
                    break
            else:
                break
        if attempts >= budget:
            reason = "budget-exhausted"
        if current != instance and canonical(observe(code, adapter, current)) != canonical(observed):
            raise ValueError(f"reduced failure {assertion} did not reproduce in a fresh run")
        results.append({"assertion": assertion, "attempts": attempts - start, "stop": reason,
                        "instance": current, "result": observed})
    return {"attempts": attempts, "reductions": results,
            "unprocessed": len(units) - len(results)}
