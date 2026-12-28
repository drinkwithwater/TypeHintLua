"""Recursive type properties. Keep graph proofs independent from checker queries."""
from itertools import product

from . import graph_model as model
from .graph_cases import candidates, check_bounds, fixed, generate, pair, validate
from .host import check_source, run_lua
from .replay import canonical

STATE = {
    "path": {"back": True, "reverse": False, "separate": False, "active": "absent",
             "root": False, "sibling": False, "symmetric": True, "afterInclude": False,
             "afterOverlap": False, "afterCache": "absent", "final": False, "relation": "~"},
    "publication": {"before": "absent", "guard": False, "pending": "pending", "wait": "exact",
                    "published": ">", "reverse": "<", "ready": "exact"},
    "failure": {"before": "absent", "error": "recursive build type", "firstOrphan": False,
                "directOrphan": False, "reverseOrphan": False, "directFinished": True,
                "reverseFinished": True, "unpublished": True, "finalUnpublished": True,
                "delayedReady": False, "unrelated": True, "published": "="},
}
REVERSE = {"=": "=", "~": "~", "&": "&", "<": ">", ">": "<"}


def request(data):
    if data["plan"] == "finite":
        samples = [pair(a["id"] + "-" + b["id"], a["graph"], b["graph"], union=True)
                   for a, b in product(data["family"], repeat=2)]
    else:
        samples = data["samples"]
    return {"sessions": data["sessions"], "samples": samples}


def expected_count(data):
    if data["plan"] == "state":
        return len(data["steps"])
    if data["plan"] == "dependencies":
        return len(data["samples"])
    req = request(data)
    # Each direction is a single related observation of inclusion, cache,
    # intersection and (where requested) function variance.
    return sum(1 + len(plan["query"]) + int(s["union"])
               for s in req["samples"] for plan in req["sessions"])


def reference_report(data):
    plan = data["plan"]
    if plan == "state":
        return {"origin": "路径、调度事件与任务状态", "samples": len(data["steps"])}
    if plan == "dependencies":
        return {"origin": "声明诊断", "samples": len(data["samples"]),
                "instantCycles": [s["id"] for s in data["samples"] if model.instant_cycle(s["deps"])]}
    req = request(data)
    report = {"origin": "递归图回读与关系查询", "samples": len(req["samples"]),
              "sessions": len(req["sessions"]), "candidatePairs": 0, "maxRounds": 0}
    if plan == "finite":
        report["finiteGraphs"] = model.laws(data["family"])
    else:
        report["proofs"] = {}
    for sample in req["samples"]:
        result = model.analyze(sample)
        report["candidatePairs"] += result["lr"]["pairs"] + result["rl"]["pairs"]
        report["maxRounds"] = max(report["maxRounds"], result["lr"]["rounds"], result["rl"]["rounds"])
        if "proofs" in report:
            report["proofs"][sample["id"]] = result
    return report


def expected_query(sample, relation, direction):
    rel = relation if direction == "lr" else REVERSE[relation]
    kind = {"~": "empty", "&": "overlap"}.get(rel, "exact")
    payload = {"~": "Never", "&": "false", "=": "equivalent", ">": "right", "<": "left"}[relation]
    expected = dict(direction=direction, include=rel in ("=", ">"), cache=rel,
                    overlap=relation != "~", kind=kind, payload=payload)
    if sample["wrap"] != "record":
        expected["fn"] = rel in ("=", "<" if sample["wrap"] == "param" else ">")
    return expected


def check_query(actual, expected):
    if (not isinstance(actual, dict) or actual.keys() != expected.keys()
            or actual["direction"] != expected["direction"]
            or actual["cache"] not in (*REVERSE, "absent")
            or actual["kind"] not in ("empty", "overlap", "exact")
            or actual["payload"] not in ("left", "right", "Never", "false")
            or not all(type(actual[key]) is bool for key in ("include", "overlap", "fn") if key in actual)):
        raise ValueError("incomplete or reordered graph query")
    if expected["payload"] == "equivalent" and actual["payload"] in ("left", "right"):
        return dict(actual, payload="equivalent")
    return actual


def union_members(relation, actual):
    if actual not in (["left"], ["right"], ["left", "right"]):
        raise ValueError("missing or invalid graph union representatives")
    if relation == "=" and len(actual) == 1:
        actual = ["equivalent"]
    expected = {"=": ["equivalent"], ">": ["left"], "<": ["right"]}.get(relation, ["left", "right"])
    return expected, actual


def evaluate(data):
    count, failures = 0, []

    def check(name, expected, actual):
        nonlocal count
        count += 1
        if expected != actual:
            failures.append({"id": name, "expected": expected, "actual": actual})

    if data["plan"] == "dependencies":
        for sample in data["samples"]:
            cyclic = model.instant_cycle(sample["deps"])
            if cyclic != bool(sample["expected"]):
                raise ValueError("declaration model and language target disagree")
            check(sample["id"], sample["expected"], check_source(sample["source"]))
        return count, failures

    if data["plan"] == "state":
        observed = run_lua("graph_state.lua", data)
        if not isinstance(observed, dict) or set(observed) != set(data["steps"]):
            raise ValueError("missing recursive state controls")
        for step in data["steps"]:
            actual = observed[step]
            # The registry may discard a failed task or retain its error.
            # The semantic requirement is termination without a stale answer.
            expected = STATE[step]
            if step == "failure":
                if actual.get("afterFailure") not in ("absent", "pending"):
                    raise ValueError("cyclic construction unexpectedly published a relation")
                if actual["afterFailure"] == "absent" or actual["directFinished"] and actual["reverseFinished"]:
                    actual = {k: v for k, v in actual.items() if k != "afterFailure"}
            if (actual.keys() - {"afterFailure"} != expected.keys()
                    or any(type(actual[k]) is not type(v) for k, v in expected.items())):
                raise ValueError(f"{step}: malformed state observation")
            check(step, expected, actual)
        return count, failures

    req = request(data)
    answers = {s["id"]: model.analyze(s) for s in req["samples"]}
    sessions = run_lua("graphs.lua", req)
    if not isinstance(sessions, list) or len(answers) != len(req["samples"]):
        raise ValueError("bad sessions or duplicate graph ID")
    for i, (plan, results) in enumerate(zip(req["sessions"], sessions, strict=True)):
        if not isinstance(results, dict) or set(results) != set(answers):
            raise ValueError("missing or unexpected graph sample")
        for sample in req["samples"]:
            key = sample["id"]
            result = results[key]
            fields = {"left", "right", "cold", "same", "first", "queries"}
            if sample["union"]:
                fields.add("union")
            if (not isinstance(result, dict) or set(result) != fields or type(result["same"]) is not bool
                    or result["cold"] not in (*REVERSE, "absent")
                    or result["first"] != plan["first"] or not isinstance(result["queries"], list)):
                raise ValueError(f"{key}: missing graph observations")
            for side in ("left", "right"):
                model.validate(result[side])
                if canonical(result[side]) != canonical(sample[side]):
                    raise ValueError(f"{key}: graph readback changed on {side}")
            check(f"{key}/{i}/construct", [False, "absent"], [result["same"], result["cold"]])
            relation = answers[key]["relation"]
            for j, (direction, q) in enumerate(zip(plan["query"], result["queries"], strict=True)):
                expected = expected_query(sample, relation, direction)
                check(f"{key}/{i}/{j}/{direction}", expected, check_query(q, expected))
            if sample["union"]:
                check(f"{key}/{i}/union", *union_members(relation, result["union"]))
    return count, failures
