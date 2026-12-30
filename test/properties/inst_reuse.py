"""INST-11 and INST-12. Extensional substitution and limits on result reuse."""
from itertools import product

from .host import run_lua
from .replay import canonical

I, N, S = "Integer", "Number", "String"
CONTEXTS = ("read", "write", "input", "return", "mixed", "tags")


def fixed():
    substitutions = []
    for context, (name, items) in product(CONTEXTS, (
            ("equal", [I]), ("wider", [N]), ("other", [S]),
            ("unroll", [I, I]), ("deep", [I, S]))):
        substitutions.append(dict(id=context+"-"+name, kind="substitution",
                                  context=context, recursive=len(items) == 2,
                                  left=[I], right=items.copy()))
    sessions = [dict(id="nested-"+mode, kind="nested", mode=mode)
                for mode in ("identity", "table", "effect")]
    sessions.extend(dict(id="capture-"+mode, kind="capture", mode=mode)
                    for mode in ("stable", "during", "afterRead", "after"))
    for kind, (name, types) in product(("delayed", "sealed"), (
            ("same", [I]), ("equal", [I, I]), ("distinct", [I, S]))):
        sessions.append(dict(id=kind+"-"+name, kind=kind, values=types))
    return {"INST-11": dict(plan="equivalent-arguments", samples=substitutions),
            "INST-12": dict(plan="reuse-boundaries", samples=sessions)}


def validate(code, data):
    allowed = fixed().get(code)
    if (not allowed or not isinstance(data, dict) or set(allowed) != set(data)
            or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= len(allowed["samples"])):
        raise ValueError("invalid reuse session")
    allowed["samples"] = [s for s in allowed["samples"] if s in data["samples"]]
    if canonical(allowed) != canonical(data):
        raise ValueError("altered argument, context or reuse order")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def includes(left, right):
    """Compare every state in the synchronized product of two readonly cycles."""
    witnesses = {I: {1}, N: {1, 1.5}, S: {"s"}}
    for i in range(len(left) * len(right)):
        if not witnesses[right[i % len(right)]] <= witnesses[left[i % len(left)]]:
            return False
    return True


def payload(items, recursive):
    if not recursive:
        return items[0]
    return "cycle/" + "/".join(items[:1] if len(set(items)) == 1 else items)


def substitution(s):
    context, left, right = s["context"], s["left"], s["right"]
    a, b = payload(left, s["recursive"]), payload(right, s["recursive"])

    def shape(arg):
        parts = [context, arg]
        if context == "mixed":
            parts.append(arg)
        elif context == "tags":
            parts.append(S)
        return "/".join(parts)

    forward, reverse = includes(left, right), includes(right, left)
    lr, rl = forward, reverse
    if context == "input":
        lr, rl = rl, lr
    elif context in ("write", "mixed"):
        lr = rl = forward and reverse
    return dict(arguments=[a, b], inputs=[forward, reverse],
                first=shape(a), second=shape(b), direct=shape(b), lr=lr, rl=rl,
                expansion=[True, True], repeatShape=shape(a), repeatQuery=[lr, rl])


def expected(s):
    kind = s["kind"]
    if kind == "substitution":
        return substitution(s)
    if kind == "nested":
        result = I if s["mode"] == "effect" else True
        return dict(sameShape=True, step1=result, step2=result, step3=result)
    if kind == "capture":
        return dict.fromkeys(("first", "sameKey", "newKey", "newTemplate", "old"),
                             I if s["mode"] == "stable" else True)
    first, second = s["values"][0], s["values"][-1]
    if kind == "delayed":
        return dict(unpublished=True, pair=[first, second], firstFn=[first, first],
                    secondFn=[second, second], direct=[first, first], repeatFn=[first, first],
                    repeatType=first)
    owners = ["a", "b", "a", "a"]
    values = [first, second, second, first]
    return dict(diagnostics=[], results=[first, second, first], owners=owners, payloads=values,
                fn=sorted({f"{t}/{t}" for t in s["values"]}),
                method=sorted({f"{r}/{r}/{t}/{t}" for r, t in zip(owners, values, strict=True)}))


def trace_shape(kind):
    if kind == "substitution":
        return dict(sameResult=bool, sameAfter=bool, callbacks=int)
    if kind == "nested":
        return dict(step1=str, step2=str, step3=str, effect1=int, effect2=int, effect3=int, calls=int)
    if kind == "capture":
        return dict(firstRead=str, first=str, sameKey=str, newKey=str, newTemplate=str, old=str, calls=int)
    if kind == "delayed":
        return dict(sameRequest=bool, sameFn=bool, templateCalls=int, functionCalls=int)
    return dict(sameWrapper=bool, fn=int, method=int)


def validate_trace(data, trace):
    if not isinstance(trace, dict) or set(trace) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing reuse trace")
    for sample in data["samples"]:
        shape = trace_shape(sample["kind"])
        row = trace[sample["id"]]
        if not isinstance(row, dict) or set(row) != set(shape):
            raise ValueError("missing reuse trace field")
        for key, kind in shape.items():
            value = row[key]
            if (type(value) is not kind or kind is int and value < 0
                    or kind is str and value not in (I, S, N)):
                raise ValueError("invalid reuse trace value")


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def reference_report(data):
    rows = data["samples"]
    if data["plan"] == "equivalent-arguments":
        facts = {s["id"]: substitution(s) for s in rows}
        return dict(origin="只读载荷的同步展开与六种外层位置", samples=len(rows),
                    equivalentInputs=sum(all(v["inputs"]) for v in facts.values()),
                    directional={k: [v["lr"], v["rl"]] for k, v in facts.items()})
    return dict(origin="各次显式应用的签名、结果和接收者。身份与回调次数另记",
                samples=len(rows), stages={s["id"]: expected(s) for s in rows})


def evaluate(data):
    rows = run_lua("inst_reuse.lua", data)
    if not isinstance(rows, dict) or set(rows) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing reuse sample")
    count, failures, traces = 0, [], {}
    for sample in data["samples"]:
        key = sample["id"]
        row, facts = rows[key], expected(sample)
        if (not isinstance(row, dict) or set(row) != {"trace", "facts"}
                or not isinstance(row["facts"], dict) or set(row["facts"]) != set(facts)):
            raise ValueError("missing reuse stage")
        traces[key] = row["trace"]
        for stage, want in facts.items():
            actual = row["facts"][stage]
            if type(actual) is not type(want) or isinstance(want, list) and (
                    stage not in {"diagnostics", "fn", "method"} and len(actual) != len(want)
                    or want and any(type(item) is not type(want[0]) for item in actual)):
                raise ValueError("invalid reuse observation")
            count += 1
            if canonical(actual) != canonical(want):
                failures.append(dict(id=key+"/"+stage, expected=want, actual=actual))
    validate_trace(data, traces)
    return count, failures, traces
