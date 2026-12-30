"""Explicit function applications and receiver binding in checked source."""
from itertools import product

from harness.catalog import diagnostics
from .host import check_source, run_lua
from .replay import canonical

I, S = "Integer", "String"
LITERALS = {I: "7", S: '"word"'}


def fixed():
    def swap(key, *, types=(I, S), values=(I, S), results=(S, I), dots=False):
        return dict(id=key, form="swap", types=list(types), values=list(values),
                    results=list(results), dots=dots)

    def body(key, *types):
        # In mixed runs a String target on both lines gives an independent
        # assignment diagnostic on the valid Integer instance only.
        results = list(types) if len(types) == 1 else [S, S]
        return dict(id=key, form="constant", types=list(types), results=results)

    functions = [
        swap("ordinary"), swap("reverse", types=(S, I), values=(S, I), results=(I, S)),
        swap("short", types=(I,)), swap("long", types=(I, S, I)),
        swap("value1", values=(S, S)), swap("value2", values=(I, I)),
        swap("result1", results=(I, I)), swap("result2", results=(S, S)),
        swap("dots-short", types=(I,), dots=True), swap("dots-empty", dots=True),
        swap("dots-extra", types=(I, S, I), dots=True),
        body("only-integer", I), body("only-string", S),
        body("valid-first", I, S), body("invalid-first", S, I),
    ]
    methods = []
    for receivers, types, first in product(("ab", "ba"), ((I, S), (S, I)), ("colon", "dot")):
        key = receivers + "-" + types[0].lower() + "-" + first
        order = list(product(receivers, types))
        calls = [dict(receiver=a, arg=t, syntax=first) for a, t in order]
        other = "dot" if first == "colon" else "colon"
        calls += [dict(receiver=a, arg=t, syntax=other) for a, t in reversed(order)]
        methods.append(dict(id=key, calls=calls))
    return {"INST-03": dict(plan="functions", samples=functions),
            "INST-04": dict(plan="methods", samples=methods)}


def validate(code, data):
    expected = fixed().get(code)
    if (not expected or not isinstance(data, dict) or set(data) != set(expected)
            or data["plan"] != expected["plan"] or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= len(expected["samples"])):
        raise ValueError("invalid function application or method batch")
    rows = data["samples"]
    if canonical(rows) != canonical([r for r in expected["samples"] if r in rows]):
        raise ValueError("unknown or altered generic invocation")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def program(sample):
    """Emit only this closed grammar. Replay never supplies a program."""
    if sample["form"] == "constant":
        calls = [f"const x{i}:{dest} = fixed@<{ty}>()" for i, (ty, dest) in
                 enumerate(zip(sample["types"], sample["results"], strict=True))]
        return "const function fixed@<T>():Ret(T)\n\treturn 1\nend\n" + "\n".join(calls) + "\n"
    left, right = sample["results"]
    values = ", ".join(LITERALS[t] for t in sample["values"])
    types = ", ".join(sample["types"])
    tail = ", ..." if sample["dots"] else ""
    return (f"const function swap@<A, B{tail}>(x:A, y:B):Ret(B, A)\n\treturn y, x\nend\n"
            f"const x:{left}, y:{right} = swap@<{types}>({values})\n")


def expected_diagnostics(sample):
    def error(line, column, message="type not match"):
        return dict(file="main.thlua", line=line, column=column, severity=1, message=message)

    types = sample["types"]
    if sample["form"] == "constant":
        # The literal 1 fits the Integer body alone. Independently, a String
        # assignment accepts only the String signature, even in a mixed run.
        errors = [error(2, 2, "return match failed")] if S in types else []
        uses = zip(types, sample["results"], strict=True)
        return errors + [error(i, 7) for i, (ty, dest) in enumerate(uses, 4) if ty != dest]
    line = program(sample).splitlines()[3]
    call = line.index("swap@") + 1
    if len(types) < 2 or not sample["dots"] and len(types) > 2:
        message = "template args num not enough" if sample["dots"] else "template args num not match"
        return [error(4, call, message)]
    args = types[:2]
    errors = [error(4, call) for a, t in zip(sample["values"], args, strict=True) if a != t]
    for name, got, want in zip(("x:", "y:"), reversed(args), sample["results"], strict=True):
        if got != want:
            errors.append(error(4, line.index(name) + 1))
    return diagnostics(errors)


def method_expected(sample):
    # No assumptions about cache keys, scheduling order or the number of
    # times an identical body is checked. Both distinct sets must be complete.
    required = sorted(f"{a}/{a}/{t}/{t}" for a, t in product("ab", (I, S)))
    stages = {"receivers": True, "bodies": required, "signatures": required, "diagnostics": []}
    for i, call in enumerate(sample["calls"]):
        stage = ("first" if i < 4 else "repeat") + str(i % 4 + 1)
        stages[stage] = [call["receiver"], call["arg"]]
    return stages


def expected_count(data):
    if data["plan"] == "functions":
        return len(data["samples"])
    return sum(len(method_expected(s)) for s in data["samples"])


def reference_report(data):
    samples = data["samples"]
    if data["plan"] == "functions":
        return dict(origin="独立的类型实参数量、值实参与返回位置及函数体检查",
                    samples=len(samples),
                    cases={s["id"]: dict(source=program(s), expected=expected_diagnostics(s))
                           for s in samples})
    return dict(origin="同一方法在两个接收者、两种显式实参和两种语法之间的绑定",
                samples=len(samples), stages={s["id"]: method_expected(s) for s in samples})


def validate_method(row, target):
    if not isinstance(row, dict) or row.keys() != target.keys() or type(row["receivers"]) is not bool:
        raise ValueError("missing receiver or invocation stage")
    labels = ("a", "b", I, S, "other")
    diagnostics(row["diagnostics"])
    for stage in ("bodies", "signatures"):
        entries = row[stage]
        if (not isinstance(entries, list) or not entries
                or any(not isinstance(item, str) or len(item.split("/")) != 4
                       or any(label not in labels for label in item.split("/")) for item in entries)
                or sorted(set(entries)) != entries):
            raise ValueError("missing or invalid instance readback")
    for stage in target:
        if stage.startswith(("first", "repeat")):
            values = row[stage]
            if (not isinstance(values, list) or len(values) != 2
                    or any(item not in labels for item in values)):
                raise ValueError("missing method result position")


def evaluate(data):
    failures, count = [], 0

    def check(key, expected, actual):
        nonlocal count
        count += 1
        if canonical(expected) != canonical(actual):
            failures.append(dict(id=key, expected=expected, actual=actual))

    if data["plan"] == "functions":
        for sample in data["samples"]:
            actual = diagnostics(check_source(program(sample)))
            check(sample["id"] + "/diagnostics", expected_diagnostics(sample), actual)
    else:
        rows = run_lua("inst_calls.lua", data)
        if not isinstance(rows, dict) or set(rows) != {s["id"] for s in data["samples"]}:
            raise ValueError("incomplete method observations")
        for sample in data["samples"]:
            key = sample["id"]
            target = method_expected(sample)
            row = rows[key]
            validate_method(row, target)
            for stage, want in target.items():
                check(key + "/" + stage, want, row[stage])
    return count, failures
