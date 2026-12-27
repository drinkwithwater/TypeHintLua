"""Small, closed grammars for two reproducible source-level counterexamples."""
from .host import check_source

MEMBERS = ("True", "Literal(1)", 'Literal("x")', "Interface {}", "AnyFunction",
           "Thread", "LightUserdata", "False")
ASSIGNMENTS = {"number": "local value:U = 2", "string": 'local text:U = "y"'}
ORDERS = [["index", "named"], ["named", "index"]]


def fixed():
    return {
        "SRC-01": {"plan": "membership", "members": list(MEMBERS), "assertions": list(ASSIGNMENTS)},
        "SRC-02": {"plan": "creation", "orders": ORDERS, "query": ["index", "named"],
                   "fields": ["x", "spare"]},
    }


def subsequence(items, domain):
    return isinstance(items, list) and items and items == [x for x in domain if x in items]


def validate(code, data):
    base = fixed()[code]
    valid = data.keys() == base.keys() and data["plan"] == base["plan"]
    if valid and code == "SRC-01":
        valid = (subsequence(data["assertions"], ASSIGNMENTS) and subsequence(data["members"], MEMBERS)
                 and all(x in data["members"] for x in ('Literal(1)', 'Literal("x")')))
    elif valid:
        valid = (data["orders"] == ORDERS and data["query"] == base["query"]
                 and data["fields"] in (["x"], ["x", "spare"]))
    if not valid:
        raise ValueError(f"{code}: invalid input or incomplete control group")


def programs(data):
    if data["plan"] == "membership":
        union = "(@let.U = Union(" + ", ".join(data["members"]) + "))"
        yield "\n".join([union] + [ASSIGNMENTS[name] for name in data["assertions"]]) + "\n"
    else:
        fields = "x=String" + (", spare=Integer" if "spare" in data["fields"] else "")
        statements = {"index": "(@let.Index = Interface {[String]=Integer})",
                      "named": "(@let.Named = Interface {" + fields + "})"}
        for order in data["orders"]:
            yield ("\n".join(statements[name] for name in order)
                   + "\nconst function compare(a:Index, b:Named):Ret(False)\n\treturn a == b\nend\n")


def evaluate(data):
    results = [check_source(program) for program in programs(data)]
    if data["plan"] == "creation":
        # A mandatory string field conflicts with the integer index value in
        # both orders. No extra field can remove that contradiction.
        failure = {"id": "creation-order", "expected": [[], []], "actual": results}
        return 1, [failure] if any(results) else []

    # Neither 2 nor "y" is a member, irrespective of the unrelated categories.
    failures = []
    actual = results[0]
    for line, name in enumerate(data["assertions"], 2):
        expected = [{"file": "main.thlua", "line": line, "column": 7, "severity": 1,
                     "message": "type not match"}]
        observed = [d for d in actual if d["line"] == line]
        if observed != expected:
            failures.append({"id": name, "expected": expected, "actual": observed})
    extra = [d for d in actual if not 2 <= d["line"] <= 1 + len(data["assertions"])]
    if extra:
        failures.append({"id": "outside-assertions", "expected": [], "actual": extra})
    return len(data["assertions"]), failures


def expected_count(instance):
    return 1 if instance["plan"] == "creation" else len(instance["assertions"])


def candidates(data):
    if data["plan"] == "creation":
        if len(data["fields"]) > 1:
            yield dict(data, fields=["x"])
        return
    if len(data["assertions"]) > 1:
        for name in data["assertions"]:
            yield dict(data, assertions=[name])
    for member in data["members"]:
        if member not in ('Literal(1)', 'Literal("x")'):
            yield dict(data, members=[x for x in data["members"] if x != member])
