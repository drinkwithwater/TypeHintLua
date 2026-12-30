"""HS-02/03. Finite lexical environments, ordered edits and proxy observations."""
import re

from .host import run_lua
from .replay import canonical

GENERATED = "SPACE-06"
OPS = ("local", "lookup", "bare", "reserve", "put", "close")


def scenario(name, depth, width, text):
    # Stable event numbers survive reduction, even when their prefix is removed.
    events = [[i, word[:-2], int(word[-2]), int(word[-1])]
              for i, word in enumerate(text.split(), 1)]
    return dict(id=name, kind="lexical", depth=depth, width=width, events=events)


def fixed():
    groups = [
        [scenario("identity", 1, 2, "local11 bare11 lookup11 reserve11 reserve11 reserve12 local11"),
         scenario("isolated", 2, 2, "reserve21 reserve11 reserve12 local21 reserve21")],
        [scenario("pending", 1, 1, "reserve11 local11 bare11 lookup11 put11 bare11 reserve11"),
         scenario("outer", 2, 1, "reserve21 put11 bare21 lookup21 put21 bare21"),
         dict(id="completion", kind="completion")],
        [scenario("parentFirst", 2, 1, "put11 bare21 reserve21 bare21 put21 bare21 bare11"),
         scenario("childFirst", 2, 1, "put21 put11 bare11 bare21 reserve21"),
         scenario("nearest", 3, 1, "put11 put21 lookup31 bare31 put31 lookup31 bare11")],
        [scenario("single", 1, 1, "put11 put11 reserve11 bare11"),
         scenario("closed", 1, 3, "reserve11 put12 close11 reserve11 reserve12 reserve13 put11 put13"),
         dict(id="alias", kind="alias")],
        [dict(id=kind, kind=kind) for kind in ("nestedRead", "nestedWrite", "shared", "easy")],
    ]
    return {f"SPACE-{n:02}": dict(samples=rows) for n, rows in enumerate(groups, 1)}


def reviewed():
    """H4 counterexamples as explicit fixtures. Fresh searches never share their IDs."""
    return dict(samples=[
        scenario("case1", 3, 1, "bare21 bare11 put11 lookup21 lookup21 bare31 reserve31 bare21 put31 lookup31"),
        scenario("case2", 3, 2, "close22 reserve11 close22 close11 bare12 close22 reserve12 reserve12 "
                 "close22 bare21 close21 bare12 reserve12 bare22 put11 lookup32"),
        scenario("case3", 2, 1, "bare11 reserve21 lookup11 bare21 reserve21 bare11 put21 lookup11"),
        scenario("case4", 1, 2, "bare12 put11 close11 close11 reserve12 bare11 put11 lookup11"),
        scenario("case5", 2, 2, "put11 put12 close11 close11 close21 close12 put22 put11 reserve12 bare11 put21 lookup12"),
        scenario("case6", 2, 2, "bare22 lookup22 put21 reserve11 lookup21 reserve21 close22 put21 reserve22 bare21 put11 lookup22"),
        scenario("case7", 1, 2, "reserve11 close12 reserve12 close12 reserve11 bare11 put11 lookup12"),
        scenario("case8", 3, 2, "put22 bare22 bare11 lookup12 bare21 lookup31 local22 put32 "
                 "local31 put32 lookup22 reserve12 reserve11 bare32 put22 lookup12"),
        scenario("case9", 1, 2, "put12 local11 close12 bare11 reserve12 bare12 put12 lookup11"),
        scenario("case10", 1, 2, "local12 close12 bare11 bare11 reserve11 bare11 put12 lookup11"),
        scenario("case11", 1, 1, "local11 lookup11 reserve11 bare11 put11 lookup11"),
        scenario("case12", 3, 1, "close21 put21 bare21 reserve31 local11 local31 reserve31 bare11 put21 lookup31"),
    ])


def generate(rng, count, depth, width):
    rows = []
    for index in range(1, count+1):
        levels, keys = rng.randint(1, depth), rng.randint(1, width)
        # Vary owner, key, and order. Check the same proxy before/after a
        # possibly rejected definition and under different intervening reads.
        events = []
        for op in [*rng.choices(OPS, k=2*levels*keys), "reserve", "bare", "put", "lookup"]:
            events.append([len(events)+1, op, rng.randint(1, levels), rng.randint(1, keys)])
        rows.append(dict(id=f"s{index}", kind="lexical", depth=levels, width=keys, events=events))
    return dict(samples=rows)


def check_bounds(s, depth, width):
    if s["depth"] > depth or s["width"] > width:
        raise ValueError("namespace sample exceeds declared scope or key limit")


def bounded(v, maximum):
    return type(v) is int and 1 <= v <= maximum


def validate(code, data):
    if (not isinstance(data, dict) or set(data) != {"samples"}
            or not isinstance(data["samples"], list) or not 1 <= len(data["samples"]) <= 120):
        raise ValueError("invalid name sample batch")
    if code != GENERATED:
        allowed = fixed().get(code)
        if allowed:
            subset = [s for s in allowed["samples"] if s in data["samples"]]
            if canonical(subset) == canonical(data["samples"]):
                return
        raise ValueError("unknown or modified name scenario")
    if is_reviewed(data):
        return
    last = 0
    for s in data["samples"]:
        if (not isinstance(s, dict) or set(s) != {"id", "kind", "depth", "width", "events"}
                or s["kind"] != "lexical" or not isinstance(s["id"], str)
                or not re.fullmatch("s[1-9][0-9]{0,2}", s["id"])
                or not last < int(s["id"][1:]) <= 120
                or not bounded(s["depth"], 4) or not bounded(s["width"], 4)
                or not isinstance(s["events"], list) or not s["events"]):
            raise ValueError("invalid generated name scenario")
        last = int(s["id"][1:])
        previous = 0
        for event in s["events"]:
            if (not isinstance(event, list) or len(event) != 4
                    or not bounded(event[0], 2*s["depth"]*s["width"]+4)
                    or event[0] <= previous or event[1] not in OPS
                    or not bounded(event[2], s["depth"]) or not bounded(event[3], s["width"])):
                raise ValueError("invalid name event")
            previous = event[0]


def is_reviewed(data):
    rows = data.get("samples")
    if not isinstance(rows, list) or not rows or len(rows) > 12:
        return False
    allowed = [s for s in reviewed()["samples"] if s in rows]
    return canonical(allowed) == canonical(rows)


def candidates(data):
    samples = data["samples"]
    if len(samples) > 1:
        for s in samples:
            yield dict(samples=[s])
    elif re.fullmatch(r"s[1-9][0-9]*", samples[0]["id"]):
        s = samples[0]
        if len(s["events"]) > 1:
            for i in range(len(s["events"])):
                yield dict(samples=[dict(s, events=s["events"][:i] + s["events"][i+1:])])


def lexical(s):
    """Slots and visible declarations are separate sets. No checker objects."""
    slots, definitions, closed = set(), set(), set()
    for n, op, level, key in s["events"]:
        here = level, key
        if op == "close":
            closed.add(level)
            result = "ok"
        elif op == "local":
            result = str(level) if here in slots else "missing"
        elif op in ("lookup", "bare"):
            result = next((str(i) for i in range(level, 0, -1)
                           if (i, key) in definitions), "missing")
        elif level in closed and (op == "put" or here not in slots):
            result = "closed"
        elif op == "reserve":
            slots.add(here)
            result = str(level)
        elif here in definitions:
            result = "duplicate"
        else:
            slots.add(here)
            definitions.add(here)
            result = "ok"
        yield f"e{n}", dict(result=result, stable=True, pure=True,
                            slot="defined" if here in definitions else "reserved" if here in slots else "none",
                            rhs=int(op == "put"), key=int(op in ("reserve", "put")))


def expected(s):
    if s["kind"] == "lexical":
        return dict(lexical(s))
    if s["kind"] == "completion":
        return dict(omitReservation=True, inheritedClass=True, localTemplate=True, readOnly=True)
    if s["kind"].startswith("nested"):
        return dict(access="namespace", implicit=False, define="ok", member="Integer")
    if s["kind"] == "shared":
        return dict(distinctNames=True, sameSpace=True, isolated=True, afterClose=True,
                    member="Integer", sameMember=True)
    if s["kind"] == "easy":
        return dict(byKey="String", call="String", noSlot=True)
    return dict(visible=True, distinctNames=True, sameComponent=True, value="Integer")


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def reference_report(data):
    rows = data["samples"]
    return dict(origin="作用域层级、预留集合、已定义集合与关闭顺序",
                events=sum(len(s.get("events", [])) for s in rows),
                cases=[s["id"] for s in rows])


def validate_trace(data, trace):
    if not isinstance(trace, dict) or set(trace) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing namespace sample")
    for s in data["samples"]:
        row, model = trace[s["id"]], expected(s)
        if not isinstance(row, dict) or set(row) != set(model):
            raise ValueError("missing namespace observation")
        for stage, want in model.items():
            actual = row[stage]
            if type(actual) is not type(want):
                raise ValueError("malformed namespace result")
            if isinstance(want, dict):
                if (set(actual) != set(want)
                        or any(type(actual[k]) is not type(v) for k, v in want.items())
                        or actual["slot"] not in ("defined", "reserved", "none")
                        or actual["result"] not in ("1", "2", "3", "4", "ok", "duplicate",
                                                    "missing", "closed", "parent", "foreign")
                        or actual["key"] < 0 or actual["rhs"] < 0):
                    raise ValueError("malformed namespace event")
            elif isinstance(want, str) and actual not in ("namespace", "ok", "duplicate", "Integer", "String"):
                raise ValueError("unrecognized namespace observation")


def evaluate(data):
    trace = run_lua("space_names.lua", data)
    validate_trace(data, trace)
    failures = []
    for s in data["samples"]:
        for stage, want in expected(s).items():
            actual = trace[s["id"]][stage]
            if canonical(want) != canonical(actual):
                failures.append(dict(id=s["id"] + "/" + stage, expected=want, actual=actual))
    return expected_count(data), failures, trace
