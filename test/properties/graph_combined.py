"""GRAPH-11. Factor arguments, return branches and delayed fields independently."""
from .graph_cases import candidates, cycle
from .graph_permissions import exposure
from .host import run_lua
from .replay import canonical


def fixed():
    def scenario(key, *, accept="R", offer="W", result="W", wanted="R", wanted_type="Number", stage="ready"):
        return dict(id=key, accept=accept, offer=offer, result=result, wanted=wanted,
                    wantedType=wanted_type, stage=stage)

    return {"GRAPH-11": {"plan": "method-results", "samples": [
        scenario("read"),
        scenario("writable", accept="W"),
        scenario("require-write", accept="W", offer="R"),
        scenario("return-view", result="R"),
        scenario("return-cell", wanted="W", wanted_type="Integer"),
        scenario("widen-write", wanted="W"),
        scenario("late", stage="publish"),
        scenario("late-widen", wanted="W", stage="publish"),
        scenario("cycle", stage="failure"),
    ]}}


def validate(code, data):
    if (code != "GRAPH-11" or not isinstance(data, dict) or set(data) != {"plan", "samples"}
            or data["plan"] != "method-results" or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= len(fixed()[code]["samples"])):
        raise ValueError("invalid method history")
    rows = data["samples"]
    if canonical(rows) != canonical([r for r in fixed()[code]["samples"] if r in rows]):
        raise ValueError("altered receiver, return or resolution controls")


def expected(sample):
    def chain(kind, value=None):
        payload = value or ("Integer" if kind == "W" else "Number")
        return cycle(payload, kind="Struct" if kind == "W" else "Interface")

    stages = {"receiver": True}
    if sample["stage"] != "ready":
        stages.update(guard=True, clean=True)
    if sample["stage"] == "failure":
        # No completed result exists. No downstream comparison is planned.
        return dict(stages, error="recursive build type", unpublished=True, isolated=True)
    # The demands on self are identical after binding. Both targets have
    # a (False, String) branch, only the True branch can distinguish them.
    args = exposure(chain(sample["offer"]), chain(sample["accept"]))["allowed"]
    result = exposure(chain(sample["result"], "Integer"),
                      chain(sample["wanted"], sample["wantedType"]))["allowed"]
    return dict(stages, args=args, returns=result, signature=args and result,
                object=args and result, again=args and result)


def reference_report(data):
    return {"origin": "绑定接收者、完整结果分支及延迟字段", "samples": len(data["samples"]),
            "stages": {s["id"]: expected(s) for s in data["samples"]}}


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def evaluate(data):
    actual = run_lua("graph_combined.lua", data)
    if not isinstance(actual, dict) or set(actual) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing combined observation")
    count, failures = 0, []
    for sample in data["samples"]:
        key = sample["id"]
        row, target = actual[key], expected(sample)
        if not isinstance(row, dict) or set(row) != set(target):
            raise ValueError("missing method stages")
        for stage, want in target.items():
            if type(row[stage]) is not type(want):
                raise ValueError("invalid method observation")
            if row[stage] != want:
                failures.append(dict(id=f"{key}/{stage}", expected=want, actual=row[stage]))
            count += 1
    return count, failures
