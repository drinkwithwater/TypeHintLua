"""Data-only, versioned replay records and failure-preserving reductions."""
import hashlib
import json
from pathlib import Path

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
            # Diagnostics outside the selected lines are stored separately so a
            # failing source with extra errors can still be replayed in full.
            outside = record["property"] == "SRC-01" and any(
                f["id"] == "outside-assertions" for f in result["failures"])
            if (not result["failures"] and result["checks"] != result["planned"]
                    or len(result["failures"]) > result["checks"] + int(outside)):
                raise ValueError("inconsistent recorded comparison counts")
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


def observe(code, adapter, instance):
    adapter.validate(code, instance)
    count, failures = adapter.evaluate(instance)
    validate_failures(failures)
    planned = adapter.expected_count(instance)
    if (type(count) is not int or type(planned) is not int or not 0 < count <= planned
            or (not failures and count != planned)):
        raise ValueError(f"{code}: executed {count!r} checks, expected {planned!r}")
    result = {"checks": count, "planned": planned, "failures": failures}
    if count < planned:
        result["blocked"] = "Dependent laws cannot be evaluated after a failed premise."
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
    for failure in original["failures"]:
        if attempts >= budget:
            break
        target = signature(code, failure)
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
                if any(signature(code, f) == target for f in trial["failures"]):
                    current, observed = candidate, trial
                    break
            else:
                break
        if attempts >= budget:
            reason = "budget-exhausted"
        if current != instance and canonical(observe(code, adapter, current)) != canonical(observed):
            raise ValueError(f"reduced failure {failure['id']} did not reproduce in a fresh run")
        results.append({"assertion": failure["id"], "attempts": attempts - start, "stop": reason,
                        "instance": current, "result": observed})
    return {"attempts": attempts, "reductions": results,
            "unprocessed": len(original["failures"]) - len(results)}
