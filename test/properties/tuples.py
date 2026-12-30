"""Observe tuple witnesses, signatures and Lua adjustment without a checker oracle."""
from itertools import product
from pathlib import Path
import tempfile

from . import tuple_model as model
from .host import invoke, run_lua
from .replay import canonical
from .tuple_cases import SESSIONS, candidates, fixed, generate, pair, validate, valid_width

# No input text is executed. Only these closed tags select literal spellings.
LITERALS = {"Nil": "nil", "False": "false", "True": "true", "Integer": "1",
            "String": '"x"', "Float": "1.0"}
ERROR = {"error": "return tuples' first type must be independent"}
CONTEXTS = ("direct", "paren", "repack", "prefix", "middle", "forward")
ADJUST = """
local function observe(id, context, ...)
    local tags = {}
    for i = 1, select("#", ...) do
        local v = select(i, ...)
        local tag = type(v)
        if tag == "boolean" then tag = tostring(v) end
        if tag == "number" then tag = math.type(v) end
        tags[i] = tag
    end
    print(id, context, select("#", ...), table.concat(tags, ","))
end
local function forward(...) return ... end
local function group(id, ...)
    local args = table.pack(...)
    local function f() return table.unpack(args, 1, args.n) end
    local function direct() return f() end
    local function paren() return (f()) end
    local function repack() local a, b = f() return a, b end
    local function prefix() return false, f() end
    local function middle() return f(), f() end
    observe(id, "direct", direct())
    observe(id, "paren", paren())
    observe(id, "repack", repack())
    observe(id, "prefix", prefix())
    observe(id, "middle", middle())
    observe(id, "forward", forward(...))
end
"""


def adjust(values):
    first = (values + ["Nil"])[:1]
    return [values, first, (values + ["Nil", "Nil"])[:2], ["False"] + values, first + values, values]


def runtime(values):
    program = ADJUST + "".join("group(" + ", ".join([str(i), *(LITERALS[x] for x in seq)]) + ")\n"
                               for i, seq in enumerate(values))
    with tempfile.TemporaryDirectory(prefix="thlua-tuple-") as temp:
        cwd = Path(temp)
        (cwd / "input.thlua").write_text(program, encoding="utf-8")
        (cwd / "verify.thlua").write_text('assert(loadfile("emitted.lua"))()', encoding="utf-8")
        emitted = invoke(cwd, "compile", "input.thlua", "-o", "emitted.lua", timeout=30)
        if emitted.returncode or emitted.stdout or emitted.stderr:
            raise ValueError(f"failed tuple compilation: {emitted}")
        result = invoke(cwd, "run", "verify.thlua", timeout=30)
        if result.returncode or result.stderr:
            raise ValueError(f"failed tuple runtime: {result}")
    return parse_runtime(result.stdout, len(values))


def parse_runtime(output, size):
    rows = []
    controls = product(range(size), CONTEXTS)
    for line, (index, name) in zip(output.splitlines(), controls, strict=True):
        sample, context, arity, tags = line.split("\t")
        if sample != str(index) or context != name:
            raise ValueError(f"unexpected sequence or adjustment context: {line!r}")
        seq = [tag.capitalize() for tag in tags.split(",")] if tags else []
        if str(len(seq)) != arity or not all(tag in LITERALS for tag in seq):
            raise ValueError(f"malformed observation: {line!r}")
        rows.append(seq)
    n = len(CONTEXTS)
    return [rows[i:i + n] for i in range(0, len(rows), n)]


def label(values):
    return "(" + ",".join(values) + ")"


def reference_report(data):
    """Check the oracle against independent finite sets before consulting Lua."""
    if data["plan"] == "members":
        return {"origin": "签名与返回元组", "vectors": len(data["values"]),
                "pairs": len(data["values"]) ** 2}
    if data["plan"] == "adjust":
        return {"origin": "擦除后 Lua 执行", "vectors": len(data["values"]), "contexts": 6}
    evidence = {"origin": "签名与返回元组", "samples": len(data["samples"]), "witnesses": {}}
    # Even if the checker rejects a constructor, the original products and
    # their counterexamples are available in the report.
    for s in data["samples"]:
        a, b = s["left"], s["right"]
        bound = (max(len(r["items"]) for r in a + b)
                 + max(1, sum("tail" in r for r in a), sum("tail" in r for r in b)))
        x, y = model.window(a, bound), model.window(b, bound)
        common = model.window(model.intersect(a, b), bound)
        if common != x & y or model.window(a + b, bound) != x | y:
            raise ValueError(f"{s['id']}: tuple set operation disagrees with enumeration")
        witnesses = {"through": bound, "common": min(common, key=lambda seq: (len(seq), seq), default=None)}
        for key, src, dst, missing in (("leftOnly", a, b, x - y), ("rightOnly", b, a, y - x)):
            value = model.difference(src, dst)
            if (value is None) != (not missing) or value is not None and value not in missing:
                raise ValueError(f"{s['id']}: invalid {key} witness {value!r}")
            witnesses[key] = value
        evidence["witnesses"][s["id"]] = witnesses
    if data["plan"] == "inclusion":
        family = [s[k] for s in data["samples"] for k in ("left", "right")]
        evidence["laws"] = model.laws(family)
    return evidence


def probe(data):
    if data["plan"] == "members":
        samples = [pair(label(x) + "/" + label(y), [model.branch(*x)], [model.branch(*y)])
                   for x, y in product(data["values"], repeat=2)]
    else:
        samples = data["samples"]
    sessions = SESSIONS if data["plan"] == "signatures" else [
        {"create": ["left", "right"], "query": ["lr", "rl"]}]
    return {"samples": samples, "sessions": sessions, "literalInteger": data["plan"] == "members"}


def expected_count(data):
    if data["plan"] == "adjust":
        return len(data["values"])
    request = probe(data)
    return len(request["samples"]) * sum(2 + len(s["query"]) for s in request["sessions"])


def can_block(data, count, failures):
    if data["plan"] == "adjust":
        return False
    request = probe(data)
    blocked = set()
    for failure in failures:
        key, stage, side = failure["id"].rsplit("/", 2)
        if stage == "construct" and side in ("left", "right") and failure["actual"] == ERROR:
            blocked.add(key)
    missing = sum(len(session["query"]) for i, session in enumerate(request["sessions"])
                  for sample in request["samples"] if f"{sample['id']}/{i}" in blocked)
    return missing > 0 and count + missing == expected_count(data)


def observed_shape(result):
    # An invalid observation must never be classified as a semantic gap.
    if result == ERROR:
        return result
    if not isinstance(result, dict) or set(result) != {"params", "branches"}:
        raise ValueError("malformed tuple constructor observation")

    def tags(value):
        return (isinstance(value, list) and all(v in model.TAGS for v in value)
                and value == [tag for tag in model.TAGS if tag in value])

    def slots(value):
        return isinstance(value, list) and all(tags(v) for v in value)

    def valid(row):
        return (isinstance(row, dict) and set(row) == {"items", "tail", "next"}
                and slots(row["items"]) and (row["tail"] is False or tags(row["tail"]))
                and tags(row["next"]))

    branches = result["branches"]
    if (not isinstance(branches, list) or not branches or not all(map(valid, branches))
            or not slots(result["params"])):
        raise ValueError("incomplete tuple shape")
    return {**result, "branches": sorted(branches, key=canonical)}


def same_shape(expected, actual):
    """A valid merge, duplicate removal or split can change branch count."""
    if actual == ERROR or expected["params"] != actual["params"]:
        return False

    def products(shape):
        return [model.branch(*b["items"], tail=b["tail"] or None) for b in shape["branches"]]

    for row in actual["branches"]:
        if row["next"] != model.labels([row["tail"] or [], "Nil"]):
            return False
    left, right = products(expected), products(actual)
    return model.difference(left, right) is None and model.difference(right, left) is None


def evaluate(data):
    if data["plan"] == "adjust":
        failures = []
        values = data["values"]
        for seq, observed in zip(values, runtime(values), strict=True):
            expected = adjust(seq)
            if expected != observed:
                failures.append({"id": label(seq) + "/adjust", "expected": expected, "actual": observed})
        return len(values), failures

    request = probe(data)
    return compare_signatures(request, run_lua("tuples.lua", request))


def compare_signatures(request, sessions):
    """Compare real observations with the independent, fully substituted products."""
    failures = []
    count = 0

    def check(name, expected, actual):
        nonlocal count
        count += 1
        if expected != actual:
            failures.append({"id": name, "expected": expected, "actual": actual})

    ids = {s["id"] for s in request["samples"]}
    if not isinstance(sessions, list):
        raise ValueError("missing tuple sessions")
    for i, (plan, results) in enumerate(zip(request["sessions"], sessions, strict=True)):
        if not isinstance(results, dict) or set(results) != ids:
            raise ValueError("missing or extra tuple samples")
        for sample in request["samples"]:
            observed = results[sample["id"]]
            key = f"{sample['id']}/{i}"
            blocked = False
            for side in ("left", "right"):
                expected = observed_shape(model.snapshot(sample[side], sample.get(side + "Params", [])))
                actual = observed_shape(observed[side])
                blocked |= actual == ERROR
                if actual != expected and same_shape(expected, actual):
                    actual = expected
                check(f"{key}/construct/{side}", expected, actual)
            if set(observed) != ({"left", "right"} if blocked else {"left", "right", "queries"}):
                raise ValueError(f"{key}: unexpected or missing queries")
            if blocked:
                continue
            for j, (direction, row) in enumerate(zip(plan["query"], observed["queries"], strict=True)):
                if (not isinstance(row, dict) or set(row) != {"params", "ret", "fn"}
                        or not all(type(v) is bool for v in row.values())):
                    raise ValueError(f"{key}: malformed relation observation")
                check(f"{key}/{j}/{direction}", model.expected(sample, direction), row)
    return count, failures
