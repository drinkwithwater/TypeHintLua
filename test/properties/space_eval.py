"""SPACE-07..13. Publication, name dependencies, demand and module histories."""
import re

from .graph_cases import candidates as subsets
from .host import run_lua
from .replay import canonical


SCENARIOS = {
    "SPACE-07": ("publication",),
    "SPACE-08": ("recursive", "loop"),
    "SPACE-09": ("template",),
    "SPACE-10": ("effects",),
    "SPACE-11": ("release", "failure"),
    "SPACE-12": ("modules",),
}
GENERATED = "SPACE-13"
# Failed waiters have a fixed, exact reproduction. The positive release path
# covers the same number of gates and listeners under generation.
KINDS = tuple(k for group in SCENARIOS.values() for k in group if k != "failure")
STEPS = {"publication": ("members", "relay"), "recursive": ("node", "node"),
         "loop": ("alias", "alias"), "template": ("request", "alias"),
         "effects": ("build", "build"), "release": ("gate", "relay"),
         "modules": ("import", "alias")}


def fixed():
    result = {}
    for code, kinds in SCENARIOS.items():
        rows = []
        for kind in kinds:
            for depth, width, reverse in ((1, 1, False), (3, 2, False), (3, 2, True)):
                if kind == "loop":
                    width = 1  # no payload fields
                key = f"{kind}-{depth}" + ("-reverse" if reverse else "")
                rows.append(dict(id=key, kind=kind, depth=depth, width=width, reverse=reverse))
        result[code] = dict(plan=code, samples=rows)
    return result


def generate(rng, count, depth, width):
    rows = []
    for i in range(count):
        kind = KINDS[i % len(KINDS)]
        start, extra = STEPS[kind]
        steps = [start] + [extra] * (rng.randint(1, depth) - 1)
        rows.append(dict(id=f"s{i+1}", kind=kind, steps=steps,
                         width=1 if kind == "loop" else rng.randint(1, width),
                         reverse=bool(rng.randrange(2))))
    return dict(plan=GENERATED, samples=rows)


def check_bounds(s, depth, width):
    if (not isinstance(s, dict) or s.keys() != {"id", "kind", "steps", "width", "reverse"}
            or not isinstance(s["id"], str) or not re.fullmatch(r"s[1-9][0-9]{0,2}", s["id"])
            or s["kind"] not in KINDS or type(s["reverse"]) is not bool
            or not isinstance(s["steps"], list) or not 1 <= len(s["steps"]) <= depth
            or type(s["width"]) is not int or not 1 <= s["width"] <= width
            or s["kind"] == "loop" and s["width"] != 1):
        raise ValueError("invalid Hint Space evaluation history")
    start, extra = STEPS[s["kind"]]
    if s["steps"] != [start] + [extra] * (len(s["steps"]) - 1):
        raise ValueError("invalid Hint Space forwarding path")


def validate(code, data):
    if (not isinstance(data, dict) or data.keys() != {"plan", "samples"} or data["plan"] != code
            or not isinstance(data["samples"], list) or not 1 <= len(data["samples"]) <= 120):
        raise ValueError("invalid evaluation batch")
    rows = data["samples"]
    if code == GENERATED:
        previous = 0
        for row in rows:
            check_bounds(row, 4, 4)
            current = int(row["id"][1:])
            if not previous < current <= 120:
                raise ValueError("invalid generated sample ordering")
            previous = current
    elif code in SCENARIOS:
        original = fixed()[code]["samples"]
        if canonical(rows) != canonical([s for s in original if s in rows]):
            raise ValueError("altered fixed evaluation history")
    else:
        raise ValueError("unknown evaluation plan")


def candidates(data):
    if len(data["samples"]) > 1:
        yield from subsets(data)
    elif data["plan"] == GENERATED:
        s, = data["samples"]
        # Preserve all edges of recursive graphs and the actual number of
        # arguments, requests or readers. Only remove transparent forwarders.
        if s["kind"] in ("publication", "template", "release", "modules"):
            for depth in range(1, len(s["steps"])):
                yield dict(data, samples=[dict(s, steps=s["steps"][:depth])])


def expected(s):
    """Finite contract, independent of task count, type IDs and clock order."""
    depth = len(s["steps"]) if "steps" in s else s["depth"]
    kind, width, reverse = (s[k] for k in ("kind", "width", "reverse"))
    first, second = ("String", "Integer") if reverse else ("Integer", "String")
    if kind == "publication":
        # Integer is included in Number, so the interface with the Number field
        # survives normalization; both original members are available earlier.
        return dict(list=dict(count=2, left=True, right=True),
                    middle=dict(members=True, final=False, resolved=False, target=False),
                    after=dict(members=True, final=True, resolved=True, target=True),
                    started=width, arrived=width, early=0, completed=width, correct=width)
    if kind == "recursive":
        nodes = [dict(values=[("Integer", "String")[(i+j) % 2] for j in range(width)],
                      count=2, nils=1) for i in range(depth)]
        return dict(errors=[], published=True, nodes=nodes, closed=True)
    if kind == "loop":
        # The final definition waits for its successor in the alias ring.
        # Report that successor's assignment in the concrete source order.
        order = list(range(1, depth+1))
        if reverse:
            order.reverse()
        line = 2 + order.index(order[-1] % depth + 1)
        error = dict(file="[test]", line=line, column=1, severity=1, message="recursive build type")
        return dict(errors=[error], published=False)
    if kind == "template":
        captured = "Number" if reverse else "Nil"
        fields = [first, second, captured]
        return dict(errors=[], before=0, calls=2, forward=fields,
                    direct=[fields.copy() for _ in range(width)], swapped=[second, first, captured])
    if kind == "effects":
        return dict(errors=[], before=depth, builds=depth, keys=depth, unused=0,
                    calls=1, answers=[first] * width)
    if kind in ("failure", "release"):
        fail = kind == "failure"
        return dict(production="failed" if fail else "ready", started=width, atGate=width,
                    failed=width if fail else 0, answered=0 if fail else width,
                    published=not fail, result="none" if fail else first, finished=width,
                    prior="Number" if reverse else "none", independent="Number")
    if kind == "modules":
        answers = [("String", "Integer")[i % 2] for i in range(width)]
        return dict(errors=[], loads=1, shared=width, answers=answers)
    raise ValueError("unknown scenario")


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def validate_trace(data, trace):
    if not isinstance(trace, dict) or trace.keys() != {s["id"] for s in data["samples"]}:
        raise ValueError("missing evaluation trace")
    for row in trace.values():
        if (not isinstance(row, dict) or row.keys() != {"tasks", "waiting"}
                or any(type(v) is not int for v in row.values())
                or row["tasks"] <= 0 or not 0 <= row["waiting"] <= row["tasks"]):
            raise ValueError("invalid task counts")


def check_shape(want, got):
    if type(want) is not type(got):
        raise ValueError("invalid evaluation fact type")
    if isinstance(want, dict):
        if want.keys() != got.keys():
            raise ValueError("missing evaluation facts")
        for key, value in want.items():
            check_shape(value, got[key])
    if isinstance(want, list):
        if len(want) != len(got):
            raise ValueError("incomplete evaluation sequence")
        for a, b in zip(want, got):
            check_shape(a, b)


def evaluate(data):
    count, failures, traces = 0, [], {}
    for i in range(0, len(data["samples"]), 20):
        part = data["samples"][i:i+20]
        obs = run_lua("space_eval.lua", dict(data, samples=part), timeout=45)
        if not isinstance(obs, dict) or obs.keys() != {s["id"] for s in part}:
            raise ValueError("missing evaluation observations")
        for s in part:
            key = s["id"]
            row = obs[key]
            if (not isinstance(row, dict) or row.keys() != {"facts", "trace"}
                    or not isinstance(row["facts"], dict)):
                raise ValueError("incomplete evaluation observation")
            traces[key] = row["trace"]
            targets = expected(s)
            facts = row["facts"]
            if facts.keys() != targets.keys():
                raise ValueError("incomplete evaluation history")
            for stage, want in targets.items():
                actual = facts[stage]
                if stage == "errors":
                    if not isinstance(actual, list):
                        raise ValueError("missing diagnostics")
                    for error in actual:
                        check_shape(dict(file="", line=0, column=0, severity=0, message=""), error)
                else:
                    check_shape(want, actual)
                if actual != want:
                    failures.append(dict(id=f"{key}/{stage}", expected=want, actual=actual))
                count += 1
    return count, failures, traces
