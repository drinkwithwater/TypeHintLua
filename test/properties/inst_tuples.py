"""INST-06. Substitute a bound argument into actual Pfn return branches."""
from . import tuple_model, tuples
from .graph_cases import candidates
from .host import run_lua
from .replay import canonical
from .tuple_cases import pair
from .tuple_model import branch as row


def fixed():
    t, f, i, s, b, n, v = "True", "False", "Integer", "String", "Boolean", "Nil", "$"
    return {"INST-06": {"plan": "bound-results", "samples": [
        pair("lookup", [row(f), row(i, v)], [row(i, s), row(f)], leftArg=s),
        pair("label", [row(t, v), row(f, s)], [row(t, v), row(f, s)], leftArg=i, rightArg=s),
        pair("variable", [row(i, tail=v)], [row(i, s, s)], leftArg=s),
        pair("explicit", [row(i, [n, v])], [row(i, n)], leftArg=s),
        pair("missing", [row(i, [n, v])], [row(i)], leftArg=s),
        pair("cover", [row(t, v), row(f, v)], [row(b, v)], leftArg=i, rightArg=i),
        pair("before", [row(i), row(v, s)], [row(i)], leftArg=t),
        pair("merge", [row(i), row(v, s)], [row(i)], leftArg=i),
        pair("shared", [row(v), row(t, i)], [row(f)], leftArg=b),
    ]}}


def validate(code, data):
    if code != "INST-06" or not isinstance(data, dict) or not isinstance(data.get("samples"), list):
        raise ValueError("invalid tuple instance")
    known = fixed()[code]
    known["samples"] = [s for s in known["samples"] if s in data["samples"]]
    if not known["samples"] or canonical(known) != canonical(data):
        raise ValueError("changed tuple binding or control")


def expand(data):
    """The Python side substitutes first. The Lua probe receives the unbound rows."""
    samples = []
    for sample in data["samples"]:
        result = {"id": sample["id"]}
        for side in ("left", "right"):
            argument = sample.get(side + "Arg")
            def bind(slot):
                if isinstance(slot, list):
                    return [bind(part) for part in slot]
                return argument if slot == "$" else slot
            result[side] = [row(*map(bind, r["items"]), tail=bind(r.get("tail"))) for r in sample[side]]
        samples.append(result)
    return {"plan": data["plan"], "samples": samples}


def expected_count(data):
    return tuples.expected_count(data)


def valid_count(data, count, failures):
    # Only an exact failed constructor can account for its two unissued queries.
    expanded = expand(data)
    blocked = set()
    legal = set()
    for sample in expanded["samples"]:
        prefix = sample["id"] + "/0/"
        for side in ("left", "right"):
            expected = tuples.observed_shape(tuple_model.snapshot(sample[side], []))
            key = prefix + "construct/" + side
            legal.add(key)
            for f in failures:
                if f["id"] == key and f["actual"] == tuples.ERROR:
                    if canonical(f["expected"]) != canonical(expected):
                        return False
                    blocked.add(sample["id"])
        if sample["id"] not in blocked:
            legal.update((prefix + "0/lr", prefix + "1/rl"))
    return (count + 2 * len(blocked) == expected_count(data)
            and all(f["id"] in legal for f in failures))


def can_block(data, count, failures):
    return count < expected_count(data) and valid_count(data, count, failures)


def reference_report(data):
    result = tuples.reference_report(expand(data))
    return dict(result, origin="泛型签名替换前的分支与替换后的完整序列")


def evaluate(data):
    actual = run_lua("tuples.lua", tuples.probe(data))
    return tuples.compare_signatures(tuples.probe(expand(data)), actual)
