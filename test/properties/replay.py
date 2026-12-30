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
    if (not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] not in (1, 2)
            or not isinstance(record.get("property"), str) or record["property"] not in registry
            or not isinstance(record.get("instance"), dict) or not record["instance"]):
        raise ValueError("expected a version 1 or 2 property replay with a registered ID and concrete input")
    canonical(record)
    code = record["property"]
    if "parent" in record or "assertion" in record:
        if (not isinstance(record.get("parent"), str)
                or not re.fullmatch(re.escape(code) + r"-[0-9a-f]{20}\.json", record["parent"])
                or not isinstance(record.get("assertion"), str) or not record["assertion"].strip()):
            raise ValueError("invalid counterexample parent or assertion")
    generation = record.get("generation")
    if code == "SPACE-06" and generation is None:
        from .space_names import is_reviewed
        if not is_reviewed(record["instance"]):
            raise ValueError("missing name generator metadata")
    if code in {"INST-10", "INST-17", "SPACE-13", "SPACE-15"} and generation is None:
        raise ValueError("missing instance generator metadata")
    if generation is not None:
        if (not isinstance(generation, dict)
                or generation.keys() != {"version", "count", "seed", "width", "depth"}
                or not all(type(v) is int for v in generation.values())
                or generation["version"] != 1 or not 1 <= generation["count"] <= 120
                or not 1 <= generation["width"] <= 4 or not 1 <= generation["depth"] <= 4):
            raise ValueError("invalid generator metadata")
    # Version 2 always includes a checked, descriptive trace. Version 1
    # records from before the review have no such evidence.
    if record["version"] == 2:
        from .suite import adapter_for
        adapter = adapter_for(code)
        if (not hasattr(adapter, "validate_trace") or not isinstance(record.get("result"), dict)
                or not isinstance(record["result"].get("trace"), dict)):
            raise ValueError("missing or unsupported instance trace")
        adapter.validate(code, record["instance"])
        adapter.validate_trace(record["instance"], record["result"]["trace"])
    if "result" in record:
        result = record["result"]
        if not isinstance(result, dict):
            raise ValueError("invalid recorded property result")
        if set(result) == {"error"}:
            if not isinstance(result["error"], str):
                raise ValueError("invalid recorded error")
        else:
            allowed = {"checks", "planned", "failures", "blocked"}
            if record["version"] == 2:
                allowed.add("trace")
            if (set(result) - allowed
                    or type(result.get("checks")) is not int or type(result.get("planned")) is not int
                    or not 0 < result["checks"] <= result["planned"]):
                raise ValueError("invalid recorded comparison counts")
            validate_failures(result.get("failures"))
            blocked = result["checks"] < result["planned"]
            if (blocked != ("blocked" in result) or blocked and (
                    code not in {"FIN-01", "TUP-01", "TUP-02", "TUP-03", "TUP-04", "TUP-06", "INST-06"}
                    or not result["failures"]
                    or not isinstance(result["blocked"], str) or not result["blocked"].strip())):
                raise ValueError("inconsistent recorded comparison counts")
            if blocked and code.startswith("TUP-"):
                from . import tuples
                tuples.validate(code, record["instance"])
                if (tuples.expected_count(record["instance"]) != result["planned"]
                        or not tuples.can_block(record["instance"], result["checks"], result["failures"])):
                    raise ValueError("unjustified missing tuple observations")
            if code.startswith(("GRAPH-", "INST-", "SPACE-")):
                from .suite import adapter_for
                adapter = adapter_for(code)
                # Only these two traced groups ever produced v1 comparisons.
                if (record["version"] == 1 and hasattr(adapter, "validate_trace")
                        and code not in {"INST-08", "INST-09"}):
                    raise ValueError(f"{code}: recorded comparisons require a version 2 trace")
                adapter.validate(code, record["instance"])
                if adapter.expected_count(record["instance"]) != result["planned"]:
                    kind = "graph" if code.startswith("GRAPH-") else "instance"
                    raise ValueError(f"recorded count does not match the {kind} queries")
                if code == "INST-06" and (
                        not adapter.valid_count(record["instance"], result["checks"], result["failures"])
                        or blocked and result["blocked"] != "Tuple construction failed. Dependent queries were not run."):
                    raise ValueError("unjustified missing instance observations")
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


def comparisons(result):
    """Trace values describe a run. They cannot authorize or erase a failure."""
    return {key: value for key, value in result.items() if key != "trace"}


def observe(code, adapter, instance):
    adapter.validate(code, instance)
    observation = adapter.evaluate(instance)
    if hasattr(adapter, "validate_trace"):
        count, failures, trace = observation
        if not isinstance(trace, dict):
            raise ValueError("missing instance trace")
        adapter.validate_trace(instance, trace)
    else:
        count, failures = observation
    validate_failures(failures)
    planned = adapter.expected_count(instance)
    if code == "INST-06" and not adapter.valid_count(instance, count, failures):
        raise ValueError("inconsistent instance query count")
    if (type(count) is not int or type(planned) is not int or not 0 < count <= planned
            or count < planned and not (hasattr(adapter, "can_block")
                                        and adapter.can_block(instance, count, failures))):
        raise ValueError(f"{code}: executed {count!r} checks, expected {planned!r}")
    check_failure_count(code, count, failures)
    result = {"checks": count, "planned": planned, "failures": failures}
    if hasattr(adapter, "validate_trace"):
        result["trace"] = trace
    if count < planned:
        result["blocked"] = ("Tuple construction failed. Dependent queries were not run."
                             if code.startswith("TUP-") or code == "INST-06" else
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
        if code.startswith("SPACE-") or code in {
                    "TUP-03", "TUP-04", "TUP-06", "GRAPH-03", "GRAPH-04", "GRAPH-06", "GRAPH-07",
                    "GRAPH-08", "GRAPH-09", "GRAPH-10", "GRAPH-11", "GRAPH-12",
                    "INST-02", "INST-04", "INST-05", "INST-06", "INST-07", "INST-08",
                    "INST-09", "INST-10", "INST-11", "INST-12", "INST-13", "INST-14",
                    "INST-15", "INST-16", "INST-17"}:
            # A warm-only failure must not shrink to a failure in both runs.
            key = key.split("/", 1)[0]
        units.setdefault(key, []).append(signature(code, failure))
    return units


def shrink(code, adapter, instance, original, budget):
    """Greedy, bounded shrinking. A paired observation is one indivisible assertion."""
    if budget <= 0 or not original["failures"]:
        raise ValueError("shrinking requires a failure and a positive budget")
    repeated = observe(code, adapter, instance)
    if canonical(comparisons(repeated)) != canonical(comparisons(original)):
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
        if current != instance:
            fresh = observe(code, adapter, current)
            if canonical(comparisons(fresh)) != canonical(comparisons(observed)):
                raise ValueError(f"reduced failure {assertion} did not reproduce in a fresh run")
        results.append({"assertion": assertion, "attempts": attempts - start, "stop": reason,
                        "instance": current, "result": observed})
    return {"attempts": attempts, "reductions": results,
            "unprocessed": len(units) - len(results)}
