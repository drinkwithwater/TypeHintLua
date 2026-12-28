"""Closed graph inputs, topology transformations and bounded reductions."""
from copy import deepcopy
from functools import lru_cache
from itertools import product
import re

from harness.catalog import TEST, diagnostics, load
from . import graph_model as model
from .replay import canonical

I, N, S = "Integer", "Number", "String"
WRAPPERS = ("record", "param", "ret", "dots", "tagged")
PLANS = dict(zip((f"GRAPH-{i:02d}" for i in range(1, 8)),
                 ("dependencies", "finite", "common", "contracts", "state", "history", "generated")))
# Only names whose definitions must be ready immediately are edges here.
DECLARATIONS = {
    "forward_alias": {"Alias": ["Link"], "Link": []},
    "shared_child": {"Root": [], "Child": []},
    "self_link": {"Link": []},
    "mutual_link": {"Head": [], "Tail": []},
    "alias_loop": {"A": ["B"], "B": ["A"]},
    "union_loop": {"Bad": ["Bad"]},
    "mixed_loop": {"A": [], "B": ["A", "C"], "C": ["B"]},
}


def cycle(*values, optional=True, end=1, kind="Interface"):
    nodes = [{"value": v, "optional": optional, "next": i + 1 if i < len(values) else end}
             for i, v in enumerate(values, 1)]
    return {"kind": kind, "root": 1, "nodes": nodes}


def pair(key, a, b, wrap="record", union=False):
    return dict(id=key, left=a, right=b, wrap=wrap, union=union)


def sessions(plan):
    if plan not in ("history", "generated"):
        return [{"create": ["left", "right"], "query": ["lr", "rl"], "first": "include"}]
    return [{"create": list(order), "query": list(directions) * 2, "first": operation}
            for order in (("left", "right"), ("right", "left"))
            for directions in (("lr", "rl"), ("rl", "lr"))
            for operation in ("include", "overlap")]


def finite_family():
    # In first-visit order, a two-node graph starts with 1 -> 2 and can
    # continue with 2 -> 1 or 2 -> 2. These are all reachable topologies.
    atoms = tuple(product((I, S), (False, True)))
    family = []
    for size in (1, 2):
        for fields in product(atoms, repeat=size):
            for end in range(1, size + 1):
                graph = cycle(*(value for value, _ in fields), end=end)
                for item, (_, optional) in zip(graph["nodes"], fields, strict=True):
                    item["optional"] = optional
                family.append({"id": f"g{len(family)+1}", "graph": graph})
    return family


def forked(shared, conflict=False):
    record = cycle(I, I, *([] if shared else [S if conflict else I]), end=2)
    record["nodes"][0]["fork"] = 2 if shared else 3
    record["nodes"][1]["next"] = 2
    return record


@lru_cache(maxsize=1)
def declarations():
    cases = {c["name"].split("/")[-1]: c for c in load()[0]
             if c["name"].startswith("conformance/recursive/")}
    return [{"id": name, "deps": edges,
             "source": (TEST / cases[name]["source"]).read_text(encoding="utf-8"),
             "expected": diagnostics(cases[name]["diagnostics"])}
            for name, edges in DECLARATIONS.items()]


def fixed():
    narrow, wide = cycle(I), cycle(N)
    cell = cycle(I, kind="Struct")
    cases = {
        "GRAPH-01": {"plan": "dependencies", "samples": declarations()},
        "GRAPH-02": {"plan": "finite", "family": finite_family()},
        "GRAPH-03": {"plan": "common", "samples": [
            pair("short", narrow, cycle(I, S), union=True),
            pair("required", cycle(I, optional=False), cycle(I, S, optional=False), union=True),
            pair("self", cycle(I, optional=False), cycle(N, optional=False), union=True),
            pair("split", forked(True), forked(False), union=True),
            pair("sibling", forked(True), forked(False, True), union=True),
            pair("width", forked(True), narrow, union=True),
            pair("opposing", cycle(I, N, optional=False), cycle(N, I, optional=False), union=True),
            pair("nil-exit", cycle(I, optional=False), cycle(I, S), union=True),
        ]},
        "GRAPH-04": {"plan": "contracts", "samples": [
            pair("invariant", cell, cycle(N, kind="Struct")),
            pair("writable-cycle", cell, cycle(I, I, kind="Struct")),
            pair("read-view", cell, wide),
            pair("contravariance", narrow, wide, "param"),
            pair("covariance", narrow, wide, "ret"),
            pair("delayed-conflict", narrow, cycle(I, S), "ret"),
            pair("repeat", narrow, wide, "dots"),
            pair("correlation", cycle(I, N), cycle(I, I), "tagged"),
        ]},
        "GRAPH-05": {"plan": "state", "steps": ["path", "publication", "failure"]},
        "GRAPH-06": {"plan": "history", "samples": [
            pair("period", narrow, cycle(I, I)),
            pair("coprime", cycle(I, I), cycle(I, I, I)),
            pair("strict", cycle(I, I), cycle(N, I, N)),
            pair("shared", forked(True), forked(False)),
            pair("branch", forked(False, True), forked(True)),
            pair("deep", narrow, cycle(*([I] * 19 + [S]))),
            pair("mandatory", cycle(I, optional=False), cycle(*([I] * 19 + [S]), optional=False)),
        ]},
    }
    for case in cases.values():
        if case["plan"] not in ("dependencies", "state"):
            case["sessions"] = sessions(case["plan"])
    return cases


def generate(rng, count, depth, width):
    """Depth budgets distinct nodes. Width budgets extra required fork edges."""
    samples = []
    for i in range(1, count + 1):
        size = rng.randint(1, 2 ** depth)
        left = cycle(*(rng.choice((I, N, S)) for _ in range(size)), end=rng.randint(1, size))
        for item in left["nodes"]:
            item["optional"] = bool(rng.getrandbits(1))
        for item in rng.sample(left["nodes"], rng.randint(0, min(width, size))):
            item["fork"] = rng.randint(1, size)
        right = deepcopy(left)
        change = i % 4
        if change == 0:
            item = right["nodes"][-1]
            item["value"] = S if item["value"] != S else I
        elif change == 2:
            for item in right["nodes"]:
                if item["value"] == I:
                    item["value"] = N
            right["nodes"][0]["optional"] = True
        elif change == 3:
            right["nodes"][-1]["next"] = rng.randint(1, size)
            right["nodes"][-1]["optional"] ^= True
        order = list(range(1, size+1))
        rng.shuffle(order)
        if size > 1 and order[0] == 1:
            order.reverse()
        right = model.renumber(right, order)
        samples.append(pair(f"s{i}", left, right, rng.choice(WRAPPERS), union=True))
    return {"plan": "generated", "samples": samples, "sessions": sessions("generated")}


def check_bounds(sample, depth, width):
    for key in ("left", "right"):
        model.validate(sample[key], 2 ** depth, width)


def validate(code, data):
    if not isinstance(data, dict) or data.get("plan") != PLANS[code]:
        raise ValueError(f"{code}: wrong graph plan")
    if data["plan"] not in ("dependencies", "state") and data.get("sessions") != sessions(data["plan"]):
        raise ValueError("incomplete graph query history")
    if code != "GRAPH-07":
        original = fixed()[code]
        key = next(k for k in original if k not in ("plan", "sessions"))
        rows = data.get(key)
        if (set(data) != set(original) or not isinstance(rows, list) or not rows
                or canonical(rows) != canonical([r for r in original[key] if r in rows])):
            raise ValueError(f"{code}: changed or incomplete fixed graph controls")
        return
    samples = data.get("samples")
    if (set(data) != {"plan", "samples", "sessions"} or not isinstance(samples, list)
            or not 1 <= len(samples) <= 120):
        raise ValueError("missing or oversized graph batch")
    ids = []
    for sample in samples:
        if (not isinstance(sample, dict) or set(sample) != {"id", "left", "right", "wrap", "union"}
                or not isinstance(sample["id"], str) or not re.fullmatch(r"s[1-9][0-9]{0,2}", sample["id"])
                or sample["union"] is not True or sample["wrap"] not in WRAPPERS):
            raise ValueError("invalid graph sample")
        check_bounds(sample, 4, 4)
        if any(sample[k]["kind"] != "Interface" for k in ("left", "right")):
            raise ValueError("generated graphs are read-only")
        ids.append(int(sample["id"][1:]))
    if ids != sorted(set(ids)) or max(ids) > 120:
        raise ValueError("repeated or invalid graph sample ID")


def simple_graphs(graph):
    for i, item in enumerate(graph["nodes"], 1):
        if "fork" in item:
            candidate = deepcopy(graph)
            del model.node(candidate, i)["fork"]
            yield model.renumber(candidate, sorted(model.reachable(candidate)))
        if item["value"] == I:
            candidate = deepcopy(graph)
            model.node(candidate, i)["value"] = N
            yield candidate
        # Redirect incoming edges rather than leaving dangling references.
        if i != graph["root"] and item["next"] != i:
            candidate = deepcopy(graph)
            for row in candidate["nodes"]:
                for key in model.EDGES:
                    if row.get(key) == i:
                        row[key] = item["next"]
            yield model.renumber(candidate, sorted(model.reachable(candidate)))


def candidates(data):
    key = next(k for k in data if k not in ("plan", "sessions"))
    items = data[key]
    if len(items) > 1:
        for half in (items[:len(items)//2], items[len(items)//2:]):
            yield {**data, key: half}
        for i in range(len(items)):
            yield {**data, key: items[:i] + items[i+1:]}
    elif data["plan"] == "generated":
        sample = items[0]
        for side in ("left", "right"):
            for graph in simple_graphs(sample[side]):
                changed = {**sample, side: graph}
                if model.fingerprint(changed) == model.fingerprint(sample):
                    yield {**data, "samples": [changed]}
