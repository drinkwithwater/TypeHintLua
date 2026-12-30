"""INST-01, 02, 10. Positional bindings and finite contexts, independent of Lua IDs."""
from collections import Counter
from itertools import product
import re

from .graph_cases import candidates as subsets
from .host import run_lua
from .replay import canonical

ATOMS = ("Integer", "Number", "String")
LAYERS = ("read", "write", "return", "parameter", "mixed", "capture", "tags", "node")
PLANS = {"INST-01": "template-input", "INST-02": "bindings", "INST-10": "generated-bindings"}


def binding(key, args, uses, layers=()):
    return dict(id=key, args=list(args), uses=list(uses), layers=list(layers))


def fixed():
    arguments = [dict(id=f"{kind}-{n}", kind=kind, args=list(ATOMS[:n]))
                 for kind in ("fixed", "tail") for n in range(4)]
    for kind in ("empty", "nil-first", "table", "nil-type", "multi", "literal", "exception"):
        arguments.append(dict(id=kind, kind=kind, args=["Integer"]))
    pairs = [binding(f"p{i}", args, [2, 1]) for i, args in enumerate(product(ATOMS, repeat=2))]
    pairs += [
        binding("repeat", ATOMS[:2], [1, 1]),
        binding("ignore", ATOMS[:2], ["String"]),
        binding("inner", ATOMS[::2], [2], ["capture"]),
        binding("nested", ATOMS, [3, 1, 2], ["read", "capture"]),
        binding("shadow", ATOMS, [2, 2], ["capture", "capture"]),
    ]
    return {"INST-01": dict(plan=PLANS["INST-01"], samples=arguments),
            "INST-02": dict(plan=PLANS["INST-02"], samples=pairs)}


def argument_result(sample):
    count, kind = len(sample["args"]), sample["kind"]
    if kind == "fixed":
        if count != 2:
            return {"error": "template args num not match"}
        return {"args": sample["args"], "result": sample["args"][1]}
    if kind == "tail":
        if count == 0:
            return {"error": "template args num not enough"}
        return {"args": sample["args"], "result": sample["args"][-1]}
    if kind in ("empty", "nil-first"):
        return {"error": "can't trans nil into type in hint space"}
    if kind in ("table", "exception"):
        return {"error": "to type failed" if kind == "table" else "callback rejected"}
    return {"result": {"multi": "Integer", "nil-type": "Nil", "literal": "seven"}[kind]}


def expand(sample, swap=False):
    """Bind slots by position. A nested binder captures the original first argument."""
    args = sample["args"][::-1] if swap else sample["args"]
    slots = [args[k-1] if type(k) is int else k for k in sample["uses"]]
    value = slots[0] if len(slots) == 1 else ["fields", *slots]
    for kind in sample["layers"]:
        value = [kind, value, args[0]] if kind == "capture" else [kind, value]
    return value


def generate(rng, count, depth, width):
    samples = []
    for i in range(count):
        # Cycle through all contexts even in the short daily batch.
        n = rng.randint(1, width)
        args = [rng.choice(ATOMS) for _ in range(n)]
        uses = [rng.randint(1, n) for _ in range(rng.randint(1, width))]
        if i % 4 == 1 and width > 1:
            args = rng.sample(ATOMS, 2)
            uses = [2, 2]
        elif i % 4 == 2:
            uses = [rng.choice(ATOMS)]
        elif i % 4 == 3 and width > 1:
            args = rng.sample(ATOMS, 2)
            uses = [1, 2]
        layers = [LAYERS[i % len(LAYERS)]]
        layers.extend(rng.choice(LAYERS) for _ in range(rng.randrange(depth)))
        samples.append(binding(f"s{i+1}", args, uses, layers))
    return dict(plan=PLANS["INST-10"], samples=samples)


def check_bounds(s, depth, width):
    if (not isinstance(s, dict) or set(s) != {"id", "args", "uses", "layers"}
            or not isinstance(s["id"], str) or not re.fullmatch(r"s[1-9][0-9]{0,2}", s["id"])
            or any(not isinstance(s[k], list) for k in ("args", "uses", "layers"))
            or not 1 <= len(s["layers"]) <= depth or not 1 <= len(s["args"]) <= width
            or not 1 <= len(s["uses"]) <= width or any(t not in ATOMS for t in s["args"])
            or any(k not in LAYERS for k in s["layers"])
            or any(t not in ATOMS and not (type(t) is int and 1 <= t <= len(s["args"])) for t in s["uses"])):
        raise ValueError("invalid binding or generation bounds")


def validate(code, data):
    if (code not in PLANS or not isinstance(data, dict) or set(data) != {"plan", "samples"}
            or data["plan"] != PLANS[code] or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= 120):
        raise ValueError("invalid instantiation batch")
    if code == "INST-10":
        previous = 0
        for sample in data["samples"]:
            check_bounds(sample, 4, 4)
            current = int(sample["id"][1:])
            if not previous < current <= 120:
                raise ValueError("invalid binding order")
            previous = current
    else:
        fixed_rows = fixed()[code]["samples"]
        if canonical(data["samples"]) != canonical([s for s in fixed_rows if s in data["samples"]]):
            raise ValueError("altered template controls")


def candidates(data):
    if len(data["samples"]) > 1:
        yield from subsets(data)
    elif data["plan"] == PLANS["INST-10"]:
        sample, = data["samples"]
        # Keep the binder, use sites, wrapper path and equality pattern.
        # Renaming all occurrences of one atom preserves all these premises.
        for name in ATOMS:
            if name not in sample["args"]:
                continue
            for new in ATOMS:
                if len(new) >= len(name) or new in sample["args"] + sample["uses"]:
                    continue
                if name not in sample["uses"]:
                    args = [new if a == name else a for a in sample["args"]]
                    yield dict(data, samples=[dict(sample, args=args)])


def expected(data, s):
    if data["plan"] == PLANS["INST-01"]:
        return {"input": argument_result(s)}
    shape = expand(s)
    return dict(instance=shape, manual=shape, permuted=shape, swapped=expand(s, True),
                again=shape, forward=True, reverse=True)


def expected_count(data):
    return len(data["samples"]) * (1 if data["plan"] == PLANS["INST-01"] else 7)


def reference_report(data):
    result = dict(origin="按位置绑定的模板回读及独立手写展开", samples=len(data["samples"]))
    if data["plan"] == PLANS["INST-01"]:
        return dict(result, outcomes={s["id"]: argument_result(s) for s in data["samples"]})
    return dict(result, contexts=dict(Counter(k for s in data["samples"] for k in s["layers"])),
                distinguishable=sum(expand(s) != expand(s, True) for s in data["samples"]),
                repeated=sum(len(set(s["uses"])) < len(s["uses"]) for s in data["samples"]),
                bindings={s["id"]: expand(s) for s in data["samples"]})


def evaluate(data):
    actual = run_lua("inst_templates.lua", data)
    if not isinstance(actual, dict) or set(actual) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing template observation")
    count, failures = 0, []
    for s in data["samples"]:
        key = s["id"]
        stages, want = actual[key], expected(data, s)
        if not isinstance(stages, dict) or set(stages) != set(want):
            raise ValueError("missing template stage")
        for name, value in want.items():
            got = stages[name]
            if name == "input":
                if (not isinstance(got, dict) or set(got) not in ({"error"}, {"result"}, {"args", "result"})
                        or not isinstance(got.get("result", got.get("error")), str)
                        or "result" in got and ("args" in got) != (s["kind"] in ("fixed", "tail"))
                        or "args" in got and (not isinstance(got["args"], list)
                                              or any(arg not in ATOMS for arg in got["args"]))):
                    raise ValueError("invalid argument observation")
            elif type(got) is not type(value):
                raise ValueError("invalid binding observation")
            if canonical(value) != canonical(got):
                failures.append(dict(id=f"{key}/{name}", expected=value, actual=got))
            count += 1
    return count, failures
