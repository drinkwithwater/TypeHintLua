"""INST-13/14. Check instantiated obligations, retain undecided policies as traces."""
from itertools import product

from harness.catalog import diagnostics
from .host import run_lua
from .replay import canonical

I, N, S = ATOMS = ("Integer", "Number", "String")


def fixed():
    def pair(key, left, right, arity=1):
        return dict(id=key, left=left, right=right, alias=key == "alias",
                    arguments=[list(a) for a in product(ATOMS, repeat=arity)])

    families = [
        pair("alias", "id", "id"),
        pair("distinct", "id", "id"),
        pair("rename", "id", "renamed"),
        pair("input", "wide", "narrow"),
        pair("read", "readI", "readN"),
        pair("write", "writeI", "writeN"),
        pair("swapped", "first", "second", 2),
    ]

    def use(key, *types, mode="direct", body="fixed", contrast=None):
        row = dict(id=key, body=body, mode=mode, types=list(types))
        if contrast:
            row["contrast"] = contrast
        return row

    histories = [
        use("integer", I, contrast="unused"),
        use("alias", S, mode="alias", contrast="alias"),
        use("string", S, contrast="take"),
        use("callback", S, mode="callback", contrast="take"),
        use("repeat", I, S, I, mode="alias"),
        use("reverse", S, I, S, mode="alias"),
        use("first", I, body="choose"),
        use("second", S, body="choose"),
        use("both", I, S, body="choose"),
        use("reversed", S, I, body="choose"),
        use("again", I, S, I, body="choose", mode="alias"),
    ]
    return {"INST-13": dict(plan="families", samples=families),
            "INST-14": dict(plan="applications", samples=histories)}


def validate(code, data):
    ref = fixed().get(code)
    if (not ref or not isinstance(data, dict) or data.keys() != ref.keys()
            or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= len(ref["samples"])):
        raise ValueError("invalid universal test batch")
    ref["samples"] = [s for s in ref["samples"] if s in data["samples"]]
    if canonical(data) != canonical(ref):
        raise ValueError("changed quantifier, instance domain or application order")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def expand(form, args):
    # No Lua callback, checker identity or relationship queries in this model.
    t = args[0]
    if form in ("first", "second"):
        return dict(params=args[:], result=args[0 if form == "first" else 1])
    if form in ("wide", "narrow"):
        return dict(params=[N if form == "wide" else I, t], result=t)
    result = {"id": t, "renamed": t, "readI": "read/Integer", "readN": "read/Number",
              "writeI": "write/Integer", "writeN": "write/Number"}
    return dict(params=[t], result=result[form])


def supports(source, target):
    """Source can serve target. Here both sides have matching fixed arity."""
    def subtype(a, b):
        return a == b or (a, b) in {(I, N), ("read/Integer", "read/Number")}

    return all(subtype(b, a) for a, b in zip(source["params"], target["params"], strict=True)) and (
        subtype(source["result"], target["result"]))


def obligations(s):
    for index, args in enumerate(s["arguments"], 1):
        left, right = expand(s["left"], args), expand(s["right"], args)
        yield "p" + str(index), args, dict(left=left, right=right, toRight=supports(left, right),
                                          toLeft=supports(right, left))


def candidate(s):
    rows = list(obligations(s))
    report = {"points": len(rows)}
    for direction in ("toRight", "toLeft"):
        counter = [args for _, args, facts in rows if not facts[direction]]
        report[direction] = dict(holdsInDomain=not counter, counterexamples=counter)
    return report


def expected(data, s):
    if data["plan"] == "families":
        return {key + "/" + stage: want for key, _, row in obligations(s) for stage, want in row.items()}

    def error(line, column):
        return dict(file="[test]", line=line, column=column, severity=1, message="return match failed")

    # The two branches of choose return an integer and a string respectively.
    # Check all branches for each signature even if the caller always passes true.
    used = sorted(set(s["types"]))
    errors = []
    if s["body"] == "choose":
        if S in used:
            errors.append(error(4, 3))
        if I in used:
            errors.append(error(6, 2))
    elif S in used:
        errors.append(error(3, 2))
    return dict(signatures=used, bodies=used[:], complete=True, diagnostics=errors)


def expected_count(data):
    return sum(len(expected(data, s)) for s in data["samples"])


def reference_report(data):
    samples = data["samples"]
    if data["plan"] == "families":
        return dict(origin="固定元数的实例逐点比较。整体赋值只记录实际观察",
                    samples=len(samples), points=sum(len(s["arguments"]) for s in samples),
                    candidates={s["id"]: candidate(s) for s in samples})
    return dict(origin="实际用到的签名、体内实参与逐位置返回错误。未调用对照单列",
                samples=len(samples), stages={s["id"]: expected(data, s) for s in samples})


def fields(row, keys):
    if not isinstance(row, dict) or set(row) != set(keys):
        raise ValueError("missing or extra universal stage")


def messages(values):
    rows = diagnostics(values)
    if any(d["file"] != "[test]" or not d["message"] for d in rows):
        raise ValueError("unexpected diagnostic origin")
    return rows


def validate_use(row):
    fields(row, ("early", "bodies", "complete", "signatures", "diagnostics"))
    early = row["early"]
    fields(early, ("entered", "total", "ready", "finished"))
    if (any(type(n) is not int or n < 0 for n in early.values())
            or not early["finished"] <= early["ready"] <= early["total"]
            or type(row["complete"]) is not bool):
        raise ValueError("invalid application timeline")
    for k in ("bodies", "signatures"):
        if (not isinstance(row[k], list) or any(t not in ATOMS for t in row[k])
                or row[k] != sorted(row[k])):
            raise ValueError("invalid instance readback")
    if messages(row["diagnostics"]) != row["diagnostics"]:
        raise ValueError("unsorted application diagnostics")


def validate_trace(data, trace):
    fields(trace, (s["id"] for s in data["samples"]))
    for s in data["samples"]:
        row = trace[s["id"]]
        if data["plan"] == "families":
            fields(row, ("before", "after", "same", "assignment"))
            if type(row["same"]) is not bool or messages(row["assignment"]) != row["assignment"]:
                raise ValueError("invalid whole family observation")
            for phase in ("before", "after"):
                fields(row[phase], ("toRight", "toLeft"))
                if not all(type(x) is bool for x in row[phase].values()):
                    raise ValueError("invalid inclusion trace")
        else:
            fields(row, ("used", "contrast") if "contrast" in s else ("used",))
            for stage in row.values():
                validate_use(stage)


def point_facts(row, target):
    fields(row, ("facts", "trace"))
    facts = row["facts"]
    fields(facts, target)
    for key, entry in facts.items():
        if isinstance(target[key], dict):
            fields(entry, ("params", "result"))
            if (not isinstance(entry["params"], list) or len(entry["params"]) not in (1, 2)
                    or any(t not in ATOMS for t in entry["params"])
                    or entry["result"] not in (*ATOMS, "read/Integer", "read/Number",
                                                "write/Integer", "write/Number")):
                raise ValueError("invalid concrete signature")
        elif type(entry) is not bool:
            raise ValueError("invalid instance direction")
    trace = row["trace"]
    fields(trace, ("before", "after", "same", "assignment"))
    return facts, dict(trace, assignment=messages(trace["assignment"]))


def evaluate(data):
    actual = run_lua("inst_universal.lua", data)
    fields(actual, (s["id"] for s in data["samples"]))
    count, failures, trace = 0, [], {}
    for s in data["samples"]:
        k = s["id"]
        want, row = expected(data, s), actual[k]
        if data["plan"] == "families":
            facts, trace[k] = point_facts(row, want)
        else:
            fields(row, ("used", "contrast") if "contrast" in s else ("used",))
            trace[k] = {}
            for stage, value in row.items():
                fields(value, ("early", "bodies", "complete", "signatures", "diagnostics"))
                clean = dict(value, diagnostics=messages(value["diagnostics"]))
                validate_use(clean)
                trace[k][stage] = clean
            used = trace[k]["used"]
            facts = dict(complete=used["complete"], bodies=sorted(set(used["bodies"])),
                         signatures=sorted(set(used["signatures"])), diagnostics=used["diagnostics"])
        for stage, value in want.items():
            if canonical(value) != canonical(facts[stage]):
                failures.append(dict(id=k + "/" + stage, expected=value, actual=facts[stage]))
            count += 1
    validate_trace(data, trace)
    return count, failures, trace
