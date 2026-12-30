"""INST-07. Finite recursive template instances and two bounded prefix controls."""
from . import graph_model, graph_signatures
from .graph_cases import I, N, S, candidates, cycle
from .host import run_lua
from .replay import canonical

LIMIT = 4


def fixed():
    def compare(key, kind, args, *expansion):
        return dict(id=key, kind=kind, args=args, expansion=list(expansion))

    return {"INST-07": {"plan": "recursive-instances", "samples": [
        compare("node", "node", [I], I),
        compare("node-wide", "node", [I], N),
        compare("flip-one", "flip", [I, I], I),
        compare("flip-two", "flip", [I, S], I, S),
        compare("flip-reversed", "flip", [S, I], S, I),
        compare("flip-conflict", "flip", [I, S], I),
        compare("cell", "cell", [I], I),
        compare("cell-wide", "cell", [I], N),
        compare("return", "ret", [I], N),
        compare("parameter", "param", [I], N),
        compare("mixed", "mixed", [I], N),
        compare("mixed-same", "mixed", [I], I),
        dict(id="immediate", kind="bad"),
        dict(id="wrapped", kind="identity", bound=LIMIT),
        dict(id="growing", kind="box", bound=LIMIT),
    ]}}


def validate(code, data):
    if (code != "INST-07" or not isinstance(data, dict)
            or set(data) != {"plan", "samples"} or data["plan"] != "recursive-instances"
            or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= len(fixed()[code]["samples"])):
        raise ValueError("invalid recursive instance plan")
    rows = data["samples"]
    if canonical(rows) != canonical([s for s in fixed()[code]["samples"] if s in rows]):
        raise ValueError("altered recursion, arguments, controls or budgets")


def orbit(sample):
    """Visit argument *tuples*. The second Flip parameter becomes the next payload."""
    key = tuple(sample["args"])
    seen, values = {}, []
    while key not in seen:
        seen[key] = len(values) + 1
        values.append(key[0])
        if sample["kind"] == "flip":
            key = key[::-1]
    return dict(shape="node" if sample["kind"] == "flip" else sample["kind"],
                values=values, back=seen[key])


def comparisons(sample):
    source = orbit(sample)
    shape = source["shape"]
    left, right = source["values"], sample["expansion"]
    if shape in ("node", "cell"):
        kind = "Struct" if shape == "cell" else "Interface"
        a, b = cycle(*left, kind=kind), cycle(*right, kind=kind)
        return dict(forward=graph_model.subtype(a, b), reverse=graph_model.subtype(b, a))
    pair = graph_signatures.pair(sample["id"], shape, graph_signatures.cycle(*left),
                                 graph_signatures.cycle(*right))
    proof = graph_signatures.analyze(pair)
    # The graph model uses rl for "right contains left".
    return dict(forward=proof["rl"], reverse=proof["lr"])


def expected(sample):
    kind = sample["kind"]
    if kind == "bad":
        return dict(outcome="recursive build type", callbacks=1, unpublished=True)
    if kind in ("identity", "box"):
        # Depths describe the payload. The trace separately pins the currently
        # observed wrapper strategy, not a language requirement to reach a limit.
        n = sample["bound"]
        return dict(depths=[0] * n if kind == "identity" else list(range(n)),
                    trace=dict(stop="limit", nodes=n, arguments=n, wrappers=n - 1,
                               callbacks=n, transforms=n - 1))

    graph = orbit(sample)
    manual = dict(shape=graph["shape"], values=sample["expansion"], back=1)
    result = {direction: row["holds"] for direction, row in comparisons(sample).items()}
    return dict(instance=graph, expansion=manual, **result, tagged=result.copy(),
                repeatQuery=result.copy(), reuse=dict(callbacks=len(graph["values"]), same=True))


def reference_report(data):
    return {"origin": "递归模板的有序实参、手写展开与受限前缀", "samples": len(data["samples"]),
            "stages": {s["id"]: expected(s) for s in data["samples"]},
            "proofs": {s["id"]: comparisons(s) for s in data["samples"] if "args" in s}}


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def implementation_checks(data):
    """Keep the original exact checks, but identify cache strategy drift separately."""
    return {s["id"] + "/" + stage for s in data["samples"] for stage in expected(s)
            if stage in ("reuse", "trace", "callbacks")}


def check_shape(value, model):
    if type(value) is not type(model):
        raise ValueError("invalid recursive instance observation")
    if isinstance(model, dict):
        if set(value) != set(model):
            raise ValueError("missing recursive instance stage")
        for field in model:
            check_shape(value[field], model[field])
    elif isinstance(model, list):
        if not 1 <= len(value) <= LIMIT:
            raise ValueError("invalid recursive instance path length")
        for item in value:
            check_shape(item, model[0])
    elif type(model) is int and not 0 <= value <= LIMIT:
        raise ValueError("recursive control outside observation limit")


def check_observation(row, target, sample):
    check_shape(row, target)
    if "depths" in target:
        trace = row["trace"]
        if (len(row["depths"]) != sample["bound"] or max(row["depths"]) >= LIMIT
                or trace["stop"] not in ("limit", "backedge")
                or trace["transforms"] >= LIMIT or trace["wrappers"] >= LIMIT
                or not min(trace["nodes"], trace["arguments"], trace["callbacks"])):
            raise ValueError("invalid or truncated growth observation")
    elif "outcome" in target:
        if not row["callbacks"] or row["outcome"] not in ("recursive build type", "returned"):
            raise ValueError("unconfirmed immediate cycle outcome")
    else:
        for path in (row["instance"], row["expansion"]):
            if (not 1 <= path["back"] <= len(path["values"])
                    or path["shape"] not in ("node", "cell", "param", "ret", "mixed")
                    or not set(path["values"]) <= graph_model.VALUES.keys()):
                raise ValueError("invalid recursive graph readback")


def evaluate(data):
    actual = run_lua("inst_recursive.lua", data, timeout=30)
    if not isinstance(actual, dict) or set(actual) != {s["id"] for s in data["samples"]}:
        raise ValueError("incomplete recursive instance observations")
    count, failures = 0, []
    for sample in data["samples"]:
        key = sample["id"]
        target, row = expected(sample), actual[key]
        check_observation(row, target, sample)
        for stage, want in target.items():
            if row[stage] != want:
                failures.append(dict(id=f"{key}/{stage}", expected=want, actual=row[stage]))
            count += 1
    return count, failures
