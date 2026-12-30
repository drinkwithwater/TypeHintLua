"""INST-05. Ordered pairs of unary instances in six small, inhabited contexts."""
from itertools import product

from .graph_cases import candidates
from .host import run_lua
from .inst_templates import ATOMS
from .replay import canonical
from .tuple_model import atoms

CONTEXTS = ("read", "write", "input", "output", "both", "constant")


def fixed():
    samples = []
    for k, a, b in product(CONTEXTS, ATOMS, ATOMS):
        # The sole undecided case is a zero-argument function with disjoint
        # normal results. A shared input-only or identity function is total.
        intersection = k != "output" or bool(atoms(a) & atoms(b))
        samples.append(dict(id=f"{k}-{a}-{b}", kind=k, left=a, right=b, intersection=intersection))
    return {"INST-05": dict(plan="instance-relations", samples=samples)}


def validate(code, data):
    if (code != "INST-05" or not isinstance(data, dict) or set(data) != {"plan", "samples"}
            or not isinstance(data["samples"], list) or not 1 <= len(data["samples"]) <= 54):
        raise ValueError("invalid relation controls")
    rows = fixed()[code]
    rows["samples"] = [s for s in rows["samples"] if s in data["samples"]]
    if canonical(rows) != canonical(data):
        raise ValueError("changed context, orientation or intersection premise")


def supported(kind, source, target):
    read = atoms(source) <= atoms(target)
    write = atoms(target) <= atoms(source)
    return {"read": read, "write": read and write, "output": read, "input": write,
            "both": read and write, "constant": True}[kind]


def expected(s):
    kind, a, b = s["kind"], s["left"], s["right"]

    def shape(t):
        return {"read": "read/" + t, "write": "write/" + t, "input": f"fn/{t}/-",
                "output": f"fn/-/{t}", "both": f"fn/{t}/{t}", "constant": "read/String"}[kind]

    def construction(t):
        return dict(shape=shape(t), direct=shape(t), forward=True, reverse=True)

    lr, rl = supported(kind, b, a), supported(kind, a, b)
    members = [shape(a)] if lr else [shape(b)] if rl else sorted([shape(a), shape(b)])

    def query(holds):
        result = dict(include=holds, members=members)
        if s["intersection"]:
            if lr or rl:
                result.update(nonempty=True, empty=False, kind="exact", payload=shape(b if lr else a))
            elif kind in ("input", "both"):
                # A witness does not describe the full intersection.
                result.update(nonempty=True, empty=False, kind="overlap", payload="unrepresented")
            else:
                result.update(nonempty=False, empty=True, kind="empty", payload="Never")
        return result
    return dict(left=construction(a), right=construction(b), lr=query(lr), rl=query(rl), again=[lr, rl])


def reference_report(data):
    rows = data["samples"]
    return dict(origin="六种位置中的有向包含与手写展开", samples=len(rows),
                intersections=sum(s["intersection"] for s in rows),
                coverage={k: sum(s["kind"] == k and supported(k, s["left"], s["right"])
                                 for s in rows) for k in CONTEXTS})


def expected_count(data):
    return 5 * len(data["samples"])


def evaluate(data):
    rows = run_lua("inst_relations.lua", data)
    if not isinstance(rows, dict) or rows.keys() != {s["id"] for s in data["samples"]}:
        raise ValueError("missing instance pair")
    failures, count = [], 0
    for sample in data["samples"]:
        key = sample["id"]
        actual, target = rows[key], expected(sample)
        if not isinstance(actual, dict) or actual.keys() != target.keys():
            raise ValueError("missing comparison stage")
        for stage, want in target.items():
            got = actual[stage]
            if (type(want) is not type(got) or isinstance(want, dict) and (
                    want.keys() != got.keys() or any(type(got[k]) is not type(v) for k, v in want.items()))
                    or stage == "again" and (len(got) != 2 or not all(type(b) is bool for b in got))):
                raise ValueError("incomplete relation readback")
            if canonical(want) != canonical(got):
                failures.append(dict(id=f"{key}/{stage}", expected=want, actual=got))
            count += 1
    return count, failures
