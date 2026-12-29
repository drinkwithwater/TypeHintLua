"""Joint permissions for a closed family of homogeneous, numeric list views.

Keep the two questions independent: which reads are supported by a view,
and which allowed writes could invalidate the other view of *the same* root?
The concrete store observer executes even a forbidden write after erasure.
"""
from copy import deepcopy
from itertools import product
from math import lcm

from . import graphs
from .graph_cases import I, N, candidates, cycle, pair, sessions
from .graph_model import node, validate as validate_graph
from .host import run_lua
from .replay import canonical

SIDES = ("left", "right")


def read_break(source, target):
    """Return a shortest separating read in this deterministic chain grammar."""
    i, j, depth = source["root"], target["root"], 0
    seen = set()
    while (i, j) not in seen:
        seen.add((i, j))
        x, y = node(source, i), node(target, j)
        if x["value"] == N and y["value"] == I:
            return {"depth": depth, "key": "value", "arg": 1.5}
        if x["optional"] and not y["optional"]:
            return {"depth": depth, "key": "next", "arg": False}
        i, j, depth = x["next"], y["next"], depth + 1
    return None


def exposure(source, target):
    """No implicit recovery of writes, even if a current value is suitable."""
    if target["kind"] == "Struct" and source["kind"] != "Struct":
        return {"allowed": False, "reason": "missing-write"}
    bad = read_break(source, target)
    if bad:
        return {"allowed": False, "reason": "read", "at": bad}
    if target["kind"] == "Struct":
        bad = read_break(target, source)
        if bad:
            return {"allowed": False, "reason": "write", "at": bad}
    return {"allowed": True}


def trace(name, edges, key, arg, *, side="left", depth=0, right=1):
    return dict(name=name, roots=dict(left=1, right=right),
                cells=[dict(value=1, next=edge) for edge in edges],
                write=dict(side=side, depth=depth, key=key, arg=arg))


def ring(size, offset=0):
    return [*range(offset + 2, offset + size + 1), offset + 1]


def refutation(side, bad, period):
    # A direct replacement of the root's next works even if its previous
    # target was absent. The new suffix has fresh identities, no aliases.
    key, arg, depth = bad["key"], bad["arg"], bad["depth"]
    name = "conflict-" + side
    if not depth:
        return trace(name, ring(period), key, arg, side=side)
    result = trace(name, ring(period) + ring(period, period), "next", period + 1, side=side)
    result["cells"][period + depth - 1][key] = arg
    return result


def sample(key, left, right, *extra):
    result = pair(key, left, right)
    # A concrete table must not double as incompatible writable positions.
    # Keep separate cells for each position in the combined cycle.
    period = lcm(len(left["nodes"]), len(right["nodes"]))
    both = ring(period) + ring(period, period)
    traces = [trace("integer", ring(period), "value", 2),
              trace("same", both, "value", 1.5),
              trace("copy", both, "value", 1.5, right=period + 1), *extra]
    for side, other in (SIDES, SIDES[::-1]):
        bad = read_break(result[side], result[other])
        if result[side]["kind"] == "Struct" and bad:
            traces.append(refutation(side, bad, period))
    return dict(result, traces=traces)


def fixed():
    def writable(*values, optional=True):
        return cycle(*values, optional=optional, kind="Struct")

    views = {"Wi": writable(I), "Wn": writable(N), "Ri": cycle(I), "Rn": cycle(N)}
    records = [sample(a + "-" + b, views[a], views[b]) for a, b in product(views, repeat=2)]
    delete = trace("delete", [1], "next", False)
    replace = trace("replace", ring(3) + ring(3, 3), "next", 4)
    records.extend([
        sample("delete-conflict", writable(I), cycle(I, optional=False), delete),
        sample("delete-ok", writable(I), cycle(I), delete),
        sample("delete-forbidden", writable(I, optional=False), cycle(I), delete),
        sample("mutable-edge", writable(I), writable(I, optional=False), delete),
        sample("replace-conflict", writable(I, I, N), cycle(I), replace),
        sample("replace-ok", writable(I, I, N), cycle(N), replace),
        sample("read-cross", cycle(I), cycle(N, optional=False)),
        sample("child-identity", writable(N), cycle(I),
               trace("shared", [3, 3, 3, 4], "value", 1.5, depth=1, right=2),
               trace("separate", [3, 4, 3, 4], "value", 1.5, depth=1, right=2)),
    ])
    return {"GRAPH-09": {"plan": "permissions", "sessions": sessions("history"), "samples": records}}


def validate(code, data):
    reference = fixed()["GRAPH-09"]
    if (code != "GRAPH-09" or not isinstance(data, dict) or set(data) != set(reference)
            or not isinstance(data["samples"], list) or not 0 < len(data["samples"]) <= len(reference["samples"])):
        raise ValueError("invalid permission controls")
    reference["samples"] = [s for s in reference["samples"] if s in data["samples"]]
    if canonical(data) != canonical(reference):
        raise ValueError("changed permission pair, history or alias topology")


def violation(view, cells, root):
    """Recheck actual table contents following next, ignoring write authority."""
    index, path, seen = view["root"], [], set()
    while (index, root) not in seen:
        seen.add((index, root))
        row, cell = node(view, index), cells[root - 1]
        if row["value"] == I and type(cell["value"]) is not int:
            return path + ["value"]
        if not cell["next"]:
            return None if row["optional"] else path + ["next"]
        index, root = row["next"], cell["next"]
        path.append("next")
    return None


def simulate(sample, spec):
    cells, roots, op = deepcopy(spec["cells"]), spec["roots"], spec["write"]
    saved = [cells[roots[side] - 1]["next"] for side in SIDES]

    def snapshot():
        return dict(cells=deepcopy(cells), equal=roots["left"] == roots["right"], saved=saved,
                    sameChild=cells[roots["left"] - 1]["next"] == cells[roots["right"] - 1]["next"])

    if any(violation(sample[s], cells, roots[s]) for s in SIDES):
        raise ValueError("initial table does not meet both readings")
    before = snapshot()
    side = op["side"]
    view = sample[side]
    receiver, index = roots[side], view["root"]
    for _ in range(op["depth"]):
        receiver, index = cells[receiver - 1]["next"], node(view, index)["next"]
        if not receiver:
            raise ValueError("missing write receiver")
    row = node(view, index)
    if op["key"] == "value":
        fits = row["value"] == N or type(op["arg"]) is int
    elif not op["arg"]:
        fits = row["optional"]
    else:
        # Replacement values in this fixture are fresh, private tables.
        suffix = dict(view, root=row["next"])
        fits = violation(suffix, cells, op["arg"]) is None
    reason = "readonly" if view["kind"] != "Struct" else "allowed" if fits else "field"
    permitted = reason == "allowed"
    cells[receiver - 1][op["key"]] = op["arg"]
    broken = {s: violation(sample[s], cells, roots[s]) for s in SIDES}
    if permitted and broken[side]:
        raise ValueError("fixture breaks the writer's own contract")
    return (dict(before=before, receiver=receiver, after=snapshot()),
            dict(writer=side, permitted=permitted, reason=reason, broken=broken, equal=before["equal"]))


def analyze(sample):
    for side in SIDES:
        graph = sample[side]
        validate_graph(graph)
        if any(x["value"] not in (I, N) or "fork" in x for x in graph["nodes"]):
            raise ValueError("outside numeric next-only permission model")
    left, right = sample["left"], sample["right"]
    lr, rl = exposure(right, left), exposure(left, right)
    histories = {t["name"]: simulate(sample, t)[1] for t in sample["traces"]}
    # Compatibility is derived independently of either exposure judgment.
    # The initial common ring has value 1 throughout. Every conflicting writer
    # can violate the opposite read guarantee regardless of the old next.
    conflicts = {}
    for side, other in (SIDES, SIDES[::-1]):
        if sample[side]["kind"] != "Struct":
            continue
        bad = read_break(sample[side], sample[other])
        if bad:
            proof = histories["conflict-" + side]
            path = ["next"] * bad["depth"] + [bad["key"]]
            if not proof["equal"] or not proof["permitted"] or proof["broken"][other] != path:
                raise ValueError("missing separating write")
            conflicts[side] = path
    a, b = lr["allowed"], rl["allowed"]
    if conflicts and (a or b):
        raise ValueError("safe exposure cannot conflict with its source")
    relation = "~" if conflicts else "=" if a and b else ">" if a else "<" if b else "&"
    return dict(lr=lr, rl=rl, relation=relation, joint=not conflicts, conflicts=conflicts,
                readWitness=sample["traces"][0]["cells"], histories=histories)


def reference_report(data):
    proofs = {s["id"]: analyze(s) for s in data["samples"]}
    return dict(origin="递归记录关系与普通 Lua 表的写前写后快照", samples=len(proofs),
                sessions=len(data["sessions"]), proofs=proofs)


def expected_count(data):
    return sum(len(s["traces"]) + sum(1 + len(p["query"]) for p in data["sessions"])
               for s in data["samples"])


def check_store(item, size):
    def reference(x):
        return type(x) is int and 1 <= x <= size

    if (not isinstance(item, dict) or set(item) != {"before", "receiver", "after"}
            or not reference(item["receiver"])):
        raise ValueError("incomplete write observation")
    for part in (item["before"], item["after"]):
        if (not isinstance(part, dict) or set(part) != {"cells", "equal", "saved", "sameChild"}
                or type(part["equal"]) is not bool or type(part["sameChild"]) is not bool
                or not isinstance(part["cells"], list) or len(part["cells"]) != size
                or not isinstance(part["saved"], list) or len(part["saved"]) != 2
                or not all(reference(ref) for ref in part["saved"])):
            raise ValueError("incomplete alias snapshot")
        for cell in part["cells"]:
            if (not isinstance(cell, dict) or set(cell) != {"value", "next"}
                    or type(cell["value"]) not in (int, float)
                    or cell["next"] is not False and not reference(cell["next"])):
                raise ValueError("invalid observed table")


def evaluate(data):
    count, failures = 0, []

    def check(name, expected, actual):
        nonlocal count
        count += 1
        if canonical(expected) != canonical(actual):
            failures.append(dict(id=name, expected=expected, actual=actual))

    expected = {s["id"]: analyze(s) for s in data["samples"]}
    stores = run_lua("graph_permissions.lua", data)
    if not isinstance(stores, dict) or set(stores) != set(expected):
        raise ValueError("missing permission sample")
    for s in data["samples"]:
        key = s["id"]
        actual = stores[key]
        if not isinstance(actual, dict) or set(actual) != {t["name"] for t in s["traces"]}:
            raise ValueError("missing alias observation")
        for t in s["traces"]:
            item = actual[t["name"]]
            check_store(item, len(t["cells"]))
            check(f"{key}/store/{t['name']}", simulate(s, t)[0], item)
    results = run_lua("graphs.lua", data)
    if not isinstance(results, list):
        raise ValueError("missing permission sessions")
    for i, (plan, batch) in enumerate(zip(data["sessions"], results, strict=True)):
        if not isinstance(batch, dict) or set(batch) != set(expected):
            raise ValueError("missing permission relation")
        for s in data["samples"]:
            key = s["id"]
            row = batch[key]
            if (not isinstance(row, dict) or set(row) != {"left", "right", "cold", "same", "first", "queries"}
                    or any(canonical(row[side]) != canonical(s[side]) for side in SIDES)
                    or row["first"] != plan["first"] or type(row["same"]) is not bool
                    or row["cold"] not in (*graphs.REVERSE, "absent") or not isinstance(row["queries"], list)):
                raise ValueError("changed permission graph or query history")
            check(f"{key}/{i}/construct", [False, "absent"], [row["same"], row["cold"]])
            for j, (direction, query) in enumerate(zip(plan["query"], row["queries"], strict=True)):
                want = graphs.expected_query(s, expected[key]["relation"], direction)
                check(f"{key}/{i}/{j}/{direction}", want, graphs.check_query(query, want))
    return count, failures
