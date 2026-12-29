"""Directed inclusion for a finite family of recursive, single-signature interfaces."""
from itertools import product
import re

from .graph_model import VALUES
from .host import run_lua
from .replay import canonical

SHAPES = ("ret", "param", "mixed", "double")
REVERSE = {"lr": "rl", "rl": "lr"}
POSITIONS = {
    "ret": (("ret",),),
    "param": (("param",),),
    "mixed": (("param",), ("ret",)),
    "double": (("param", "param"),),
}


def cycle(*values, end=1):
    return {"root": 1, "nodes": [{"value": value, "edge": i + 1 if i < len(values) else end}
                                 for i, value in enumerate(values, 1)]}


def pair(key, shape, left, right):
    return {"id": key, "shape": shape, "left": left, "right": right}


def sessions():
    return [{"create": list(order), "first": first, "query": list(directions) * 2}
            for order in (("left", "right"), ("right", "left"))
            for first in ("fn", "record")
            for directions in (("lr", "rl"), ("rl", "lr"))]


def fixed():
    i, n = "Integer", "Number"
    samples = [pair(shape, shape, cycle(i), cycle(n)) for shape in SHAPES]
    samples.extend([
        pair("odd-equal", "param", cycle(i), cycle(i, i)),
        pair("mixed-equal", "mixed", cycle(i, i), cycle(i)),
        pair("alternating", "param", cycle(i, n), cycle(n, i)),
        pair("shared-result", "ret", cycle(i, i, end=2), cycle(n, i, end=2)),
        pair("deep", "ret", cycle(i), cycle(*([i] * 11 + [n]))),
        pair("deep-negative", "param", cycle(i), cycle(*([i] * 11 + [n]), end=12)),
    ])
    return {"GRAPH-08": {"plan": "signatures", "sessions": sessions(), "samples": samples}}


def validate_sample(sample, limit=16):
    if (not isinstance(sample, dict) or set(sample) != {"id", "shape", "left", "right"}
            or not isinstance(sample["id"], str) or not re.fullmatch("[a-zA-Z0-9_-]{1,64}", sample["id"])
            or sample["shape"] not in SHAPES):
        raise ValueError("invalid signature sample")
    for graph in (sample["left"], sample["right"]):
        if (not isinstance(graph, dict) or set(graph) != {"root", "nodes"}
                or not isinstance(graph["nodes"], list) or not 1 <= len(graph["nodes"]) <= limit):
            raise ValueError("invalid signature graph size")
        nodes = graph["nodes"]
        if type(graph["root"]) is not int or not 1 <= graph["root"] <= len(nodes):
            raise ValueError("invalid signature root")
        for node in nodes:
            if (not isinstance(node, dict) or set(node) != {"value", "edge"}
                    or not isinstance(node["value"], str) or node["value"] not in VALUES
                    or type(node["edge"]) is not int or not 1 <= node["edge"] <= len(nodes)):
                raise ValueError("invalid signature back edge or payload")
        seen, key = set(), graph["root"]
        while key not in seen:
            seen.add(key)
            key = nodes[key - 1]["edge"]
        if len(seen) != len(nodes):
            raise ValueError("unreachable signature node")


def validate(code, data):
    if (code != "GRAPH-08" or not isinstance(data, dict)
            or set(data) != {"plan", "samples", "sessions"} or data["plan"] != "signatures"
            or data["sessions"] != sessions() or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= len(fixed()[code]["samples"])):
        raise ValueError("invalid signature history or batch")
    for sample in data["samples"]:
        validate_sample(sample)
    rows = data["samples"]
    if canonical(rows) != canonical([s for s in fixed()[code]["samples"] if s in rows]):
        raise ValueError("changed or repeated fixed signature sample")


def candidates(data):
    rows = data["samples"]
    if len(rows) > 1:
        for part in (rows[:len(rows)//2], rows[len(rows)//2:]):
            yield {**data, "samples": part}
        for i in range(len(rows)):
            yield {**data, "samples": rows[:i] + rows[i+1:]}


def analyze(sample):
    """Greatest closed set of *ordered* record obligations, in both directions."""
    left, right = sample["left"], sample["right"]
    paths = POSITIONS[sample["shape"]]
    active = set(product(range(len(left["nodes"])), range(len(right["nodes"])), REVERSE))
    total, rounds, conflicts = len(active), 0, {}

    def violation(key, signature_only=False):
        i, j, direction = key
        a, b = left["nodes"][i], right["nodes"][j]
        # lr reads "left contains right", so the source is on the right.
        target, source = (a, b) if direction == "lr" else (b, a)
        if not signature_only and not VALUES[source["value"]] <= VALUES[target["value"]]:
            return [direction, "value"]
        for path in paths:
            child_dir = direction
            trace = [direction, "apply"]
            for position in path:
                if position == "param":
                    child_dir = REVERSE[child_dir]
                trace.extend((position, child_dir))
            child = (a["edge"] - 1, b["edge"] - 1, child_dir)
            if child not in active:
                return trace[:-1] + conflicts[child]
        return []

    while active:
        removed = {k: reason for k in active if (reason := violation(k))}
        if not removed:
            break
        conflicts.update(removed)
        active.difference_update(removed)
        rounds += 1
    result = {"pairs": total, "remaining": len(active), "rounds": rounds}
    for direction in REVERSE:
        root = left["root"] - 1, right["root"] - 1, direction
        fn_path = violation(root, signature_only=True)
        result[direction] = {"holds": root in active, "path": conflicts.get(root, []),
                             "fn": not fn_path, "fnPath": fn_path}
    return result


def reference_report(data):
    proofs = {s["id"]: analyze(s) for s in data["samples"]}
    return {"origin": "递归接口与签名的有向包含和交叠", "samples": len(proofs),
            "sessions": len(data["sessions"]), "proofs": proofs,
            "candidatePairs": sum(p["pairs"] for p in proofs.values()),
            "maxRounds": max(p["rounds"] for p in proofs.values())}


def inclusion_count(data):
    return len(data["samples"]) * sum(1 + len(plan["query"]) for plan in data["sessions"])


def expected_count(data):
    return inclusion_count(data) + len(data["samples"])


def evaluate_inclusions(data):
    """Generated graphs may lack a common function witness. Check only inclusion."""
    return _evaluate(data, False)


def evaluate(data):
    return _evaluate(data, True)


def construction(sample, plan, witness):
    control = {"cold": "unpublished", "same": False}
    if witness:
        returns = sample["shape"] in ("mixed", "ret")
        control["witness"] = {"value": "integer", "count": int(returns), "self": returns}
        if sample["id"] == "mixed":
            order = ["param", "ret"] if plan["first"] == "fn" else ["ret", "param"]
            control["siblings"] = dict(order=order, param=False, ret=True, root=False, unpublished=True)
    return control


def _evaluate(data, witness):
    proofs = {s["id"]: analyze(s) for s in data["samples"]}
    if witness and any(node["value"] not in ("Integer", "Number")
                       for s in data["samples"] for side in ("left", "right") for node in s[side]["nodes"]):
        raise ValueError("common table witness unavailable")
    rows = run_lua("graph_signatures.lua", {"samples": data["samples"], "sessions": data["sessions"],
                                             "witness": witness})
    if not isinstance(rows, list) or len(proofs) != len(data["samples"]):
        raise ValueError("bad signature sessions")
    failures, count = [], 0

    def check(key, expected, actual):
        nonlocal count
        count += 1
        if canonical(expected) != canonical(actual):
            failures.append({"id": key, "expected": expected, "actual": actual})

    # One bit per query, preserving session order, repeated directions and
    # first-entry controls even when every query has the same failure.
    overlaps = {key: {"fn": "", "record": "", "published": ""} for key in proofs}
    for i, (plan, batch) in enumerate(zip(data["sessions"], rows, strict=True)):
        if not isinstance(batch, dict) or set(batch) != set(proofs):
            raise ValueError("missing signature sample")
        for sample in data["samples"]:
            key = sample["id"]
            row = batch[key]
            controls = construction(sample, plan, witness)
            if (not isinstance(row, dict) or set(row) != {"left", "right", "queries"} | controls.keys()
                    or type(row["same"]) is not bool or not isinstance(row["queries"], list)
                    or row["cold"] not in ("=", "<", ">", "~", "&", "unpublished")):
                raise ValueError("missing signature construction")
            for side in ("left", "right"):
                expected = dict(sample[side], shape=sample["shape"])
                if canonical(expected) != canonical(row[side]):
                    raise ValueError("signature readback changed")
            for name in controls.keys() & {"witness", "siblings"}:
                if (not isinstance(row[name], dict) or row[name].keys() != controls[name].keys()
                        or any(type(row[name][k]) is not type(v) for k, v in controls[name].items())):
                    raise ValueError(f"invalid signature {name} control")
            check(f"{key}/{i}/construct", controls, {k: row[k] for k in controls})
            for j, (d, q) in enumerate(zip(plan["query"], row["queries"], strict=True)):
                fields = {"direction", "first", "isolated", "record", "fn"}
                if witness:
                    fields.update(("fnOverlap", "recordOverlap", "published"))
                if (not isinstance(q, dict) or set(q) != fields or q["direction"] != d
                        or q["first"] != plan["first"]
                        or any(type(q[k]) is not bool for k in fields - {"direction", "first", "published"})):
                    raise ValueError("missing or reordered signature query")
                proof = proofs[key][d]
                check(f"{key}/{i}/{j}/{d}", [proof["holds"], proof["holds"], proof["fn"]],
                      [q["isolated"], q["record"], q["fn"]])
                if witness:
                    if q["published"] not in ("=", "<", ">", "~", "&", "unpublished"):
                        raise ValueError("invalid published relation")
                    overlaps[key]["fn"] += str(int(q["fnOverlap"]))
                    overlaps[key]["record"] += str(int(q["recordOverlap"]))
                    overlaps[key]["published"] += "?" if q["published"] == "unpublished" else q["published"]
    if witness:
        for key, proof in proofs.items():
            publication = {(True, True): "=", (False, True): "<", (True, False): ">", (False, False): "&"}
            expected = "".join(publication[proof[d]["holds"], proof[REVERSE[d]]["holds"]]
                               for plan in data["sessions"] for d in plan["query"])
            ones = "1" * len(expected)
            check(key + "/overlap", {"fn": ones, "record": ones, "published": expected}, overlaps[key])
    return count, failures
