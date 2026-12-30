"""INST-15/17. Finite argument orbits, immediate dependencies and bounded prefixes."""
from collections import Counter
import re

from . import graph_model, graph_signatures
from .graph_cases import candidates as subsets, cycle
from .host import run_lua
from .replay import canonical

ATOMS = ("Integer", "Number", "String")
SHAPES = ("node", "cell", "param", "ret", "mixed")
PREFIXES = {"stable": [0] * 6, "grow": list(range(6)),
            "late": [0, 0, 0, 1, 2, 3], "plateau": [0, 1, 2, 2, 2, 2]}


def sample(key, kind, args, expansion, back=1, shape="node", manual=False, reverse=False):
    return dict(id=key, kind=kind, args=args, expansion=expansion, back=back,
                shape=shape, manualFirst=manual, reverse=reverse)


def fixed():
    i, n, s = ATOMS
    rows = [
        sample("two", "mutual", [i], [i, s]),
        sample("two-bad", "mutual", [i], [i, n]),
        sample("stem", "settle", [s], [s, i], 2),
        sample("stem-wrong-root", "settle", [s], [s, i]),
        sample("stem-wide", "settle", [s], [s, n], 2),
        sample("three", "rotate", [i, s, n], [i, s, n]),
        sample("third-position", "rotate", [i, s, n], [i, s, i]),
        sample("collapse", "rotate", [i, i, i], [i]),
        sample("twice", "rotate", [i, s, i, s], [i, s]),
        sample("different-period", "rotate", [i, s], [i, s, i, s]),
    ]
    for shape in SHAPES:
        rows.append(sample("negative-" + shape, "settle", [s], [s, n], 2, shape, True, True))
        rows.append(sample("positive-" + shape, "rotate", [i, s, n], [i, s, n],
                           shape=shape, manual=True))
    rows += [dict(id="pure-loop", kind="blocked", mixed=False),
             dict(id="mixed-loop", kind="blocked", mixed=True)]
    rows += [dict(id=k, kind="prefix", transform=k) for k in PREFIXES]
    return {"INST-15": dict(plan="instance-orbits", samples=rows)}


def orbit(s):
    """Follow declaration plus all arguments. Payload alone is not a state."""
    current, seen, values = ("A", *s["args"]), {}, []
    while current not in seen:
        seen[current] = len(values) + 1
        decl, *args = current
        values.append("String" if decl == "B" else args[0])
        if s["kind"] == "settle":
            current = ("A", "Integer")
        elif s["kind"] == "mutual":
            current = ("B" if decl == "A" else "A", *args)
        else:
            current = (decl, *args[1:], args[0])
    return dict(shape=s["shape"], values=values, back=seen[current])


def proof(s):
    left = orbit(s)
    right = dict(shape=s["shape"], values=s["expansion"], back=s["back"])
    kind = s["shape"]
    if kind in ("cell", "node"):
        def build(row):
            return cycle(*row["values"], optional=True, end=row["back"],
                         kind="Struct" if kind == "cell" else "Interface")
        a, b = build(left), build(right)
        forward, reverse = graph_model.subtype(a, b), graph_model.subtype(b, a)
    else:
        def build(row):
            return graph_signatures.cycle(*row["values"], end=row["back"])
        result = graph_signatures.analyze(graph_signatures.pair(s["id"], kind, build(left), build(right)))
        forward, reverse = result["rl"], result["lr"]
    return dict(instance=left, expansion=right, forward=forward, reverse=reverse)


def generate(rng, count, depth, width):
    limit = min(width, depth)
    rows = []
    for k in range(count):
        kind = ("rotate", "mutual", "settle")[k % 3] if limit > 1 else "rotate"
        n = rng.randint(1, limit) if kind == "rotate" else 1
        args = [rng.choice(ATOMS) for _ in range(n)]
        row = sample(f"s{k+1}", kind, args, [], shape=SHAPES[k % len(SHAPES)],
                     manual=bool((k // 2) % 2), reverse=bool(k % 2))
        # Include exact expansions and witnessed conflicts even at width one.
        a = orbit(row)
        row.update(expansion=a["values"].copy(), back=a["back"])
        if (k // 4 + k) % 2:
            j = rng.randrange(len(row["expansion"]))
            old = row["expansion"][j]
            row["expansion"][j] = rng.choice([v for v in ATOMS if v != old])
        rows.append(row)
    return dict(plan="generated-instance-orbits", samples=rows)


def check_bounds(s, depth, width):
    limit = min(depth, width)
    if (not isinstance(s, dict) or s.keys() != {"id", "kind", "args", "expansion", "back",
                                                "shape", "manualFirst", "reverse"}
            or not isinstance(s["id"], str) or not re.fullmatch(r"s[1-9][0-9]{0,2}", s["id"])
            or s["kind"] not in ("rotate", "settle", "mutual") or s["shape"] not in SHAPES
            or any(type(s[k]) is not bool for k in ("manualFirst", "reverse"))
            or any(not isinstance(s[k], list) or not 1 <= len(s[k]) <= limit
                   or any(x not in ATOMS for x in s[k]) for k in ("args", "expansion"))
            or type(s["back"]) is not int or not 1 <= s["back"] <= len(s["expansion"])
            or s["kind"] != "rotate" and len(s["args"]) != 1
            or len(orbit(s)["values"]) > limit):
        raise ValueError("invalid instance graph or generation bounds")


def validate(code, data):
    if (not isinstance(data, dict) or data.keys() != {"plan", "samples"}
            or not isinstance(data["samples"], list) or not 1 <= len(data["samples"]) <= 120):
        raise ValueError("invalid instance graph batch")
    rows = data["samples"]
    if code == "INST-15":
        reference = fixed()[code]
        reference["samples"] = [s for s in reference["samples"] if s in rows]
        if canonical(data) != canonical(reference):
            raise ValueError("altered instance history or growth budget")
    elif code == "INST-17" and data["plan"] == "generated-instance-orbits":
        prev = 0
        for s in rows:
            check_bounds(s, 4, 4)
            if not prev < int(s["id"][1:]) <= 120:
                raise ValueError("invalid instance graph order")
            prev = int(s["id"][1:])
    else:
        raise ValueError("unknown instance graph plan")


def candidates(data):
    if len(data["samples"]) > 1:
        yield from subsets(data)
    elif data["plan"] == "generated-instance-orbits":
        s, = data["samples"]
        # Remove redundant full rotations only. The argument orbit, expansion,
        # first conflict, call order, permissions and signature shape must survive.
        if s["kind"] == "rotate":
            for n in range(1, len(s["args"])):
                child = dict(s, args=s["args"][:n])
                if orbit(child) == orbit(s):
                    yield dict(data, samples=[child])


def expected(s):
    if s["kind"] == "prefix":
        path = PREFIXES[s["transform"]]
        return dict(short=path[:3], long=path, common=True)
    if s["kind"] == "blocked":
        return dict(outcome="recursive build type", unpublished=True)
    p = proof(s)
    query = {key: p[key]["holds"] for key in ("forward", "reverse")}
    return dict(instance=p["instance"], expansion=p["expansion"], repeated=p["instance"],
                first=query, tagged=query, warm=query)


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def reference_report(data):
    rows = data["samples"]
    proofs = {s["id"]: proof(s) for s in rows if "shape" in s}
    return dict(origin="有序实参轨迹、非根回边与双向结构义务", samples=len(rows), proofs=proofs,
                nonRoot=sum(p["instance"]["back"] != 1 for p in proofs.values()),
                shapes=dict(Counter(s["shape"] for s in rows if "shape" in s)),
                histories=dict(Counter(f"{s['manualFirst']}/{s['reverse']}" for s in rows if "shape" in s)),
                conflicts=sum(not p[d]["holds"] for p in proofs.values() for d in ("forward", "reverse")),
                prefixes={s["id"]: expected(s) for s in rows if s["kind"] == "prefix"})


def validate_trace(data, trace):
    if not isinstance(trace, dict) or trace.keys() != {s["id"] for s in data["samples"]}:
        raise ValueError("missing orbit trace")
    for sample in data["samples"]:
        item = trace[sample["id"]]
        bounds = {"callbacks": 8, "same": None}
        if sample["kind"] == "prefix":
            bounds = {"short": 3, "long": 6}
        elif sample["kind"] == "blocked":
            bounds = {"callbacks": 4}
        if not isinstance(item, dict) or item.keys() != bounds.keys():
            raise ValueError("wrong orbit trace fields")
        for key, bound in bounds.items():
            if (type(item[key]) is not bool if bound is None else
                    type(item[key]) is not int or not 1 <= item[key] <= bound):
                raise ValueError("invalid orbit trace value")


def same_sequence(a, b):
    """Compare every reachable pair. A different period may denote the same type."""
    if a["shape"] != b["shape"]:
        return False
    i, j, seen = 1, 1, set()
    while (i, j) not in seen:
        seen.add((i, j))
        if a["values"][i-1] != b["values"][j-1]:
            return False
        i = i+1 if i < len(a["values"]) else a["back"]
        j = j+1 if j < len(b["values"]) else b["back"]
    return True


def check_stage(key, actual, want):
    if key in ("instance", "expansion", "repeated"):
        if (not isinstance(actual, dict) or actual.keys() != want.keys()
                or actual["shape"] not in SHAPES or type(actual["back"]) is not int
                or not isinstance(actual["values"], list)
                or not 1 <= actual["back"] <= len(actual["values"]) <= 4
                or any(x not in ATOMS for x in actual["values"])):
            raise ValueError("invalid orbit readback")
        return same_sequence(actual, want)
    if key in ("short", "long"):
        if (not isinstance(actual, list) or len(actual) != len(want)
                or any(type(n) is not int or not 0 <= n < len(want) for n in actual)):
            raise ValueError("incomplete prefix")
    elif isinstance(want, dict):
        if (not isinstance(actual, dict) or actual.keys() != want.keys()
                or any(type(v) is not bool for v in actual.values())):
            raise ValueError("incomplete relation pair")
    elif type(actual) is not type(want):
        raise ValueError("invalid outcome")
    return actual == want


def evaluate(data):
    # A fresh manager per sample makes these batches independent. Keep the
    # process budget fixed even for the largest generated run on a debug build.
    rows = {}
    for start in range(0, len(data["samples"]), 30):
        part = data["samples"][start:start+30]
        result = run_lua("inst_recursive.lua", dict(data, samples=part), timeout=30)
        if not isinstance(result, dict) or result.keys() != {s["id"] for s in part}:
            raise ValueError("missing orbit observation")
        rows.update(result)
    failures, count, traces = [], 0, {}
    for s in data["samples"]:
        key = s["id"]
        row = rows[key]
        if not isinstance(row, dict) or row.keys() != {"facts", "trace"} or not isinstance(row["facts"], dict):
            raise ValueError("missing orbit observation")
        got, traces[key] = row["facts"], row["trace"]
        target = expected(s)
        if s["kind"] == "prefix":
            if got.keys() != {"short", "long"}:
                raise ValueError("incomplete prefix observation")
            got = dict(got, common=got["short"] == got["long"][:3])
        if got.keys() != target.keys():
            raise ValueError("missing orbit stage")
        for stage, want in target.items():
            if not check_stage(stage, got[stage], want):
                failures.append(dict(id=f"{key}/{stage}", expected=want, actual=got[stage]))
            count += 1
    return count, failures, traces
