"""Stable application histories (INST-08) and per-request completion (INST-09)."""
from itertools import product
import re

from .host import run_lua
from .replay import canonical

ERRORS = {"throw": "deliberate template failure", "invalid": "to type failed",
          "cycle": "recursive build type"}


def fixed():
    applications = [dict(id=(order + "-" + calls).lower(), kind="ordered", create=order, calls=calls)
                    for order, calls in product(("AB", "BA"), ("ABA", "BAB"))]
    applications.extend([
        dict(id="identity", kind="identity"),
        dict(id="stable", kind="capture", mutate=False),
        dict(id="mutable", kind="capture", mutate=True),
        dict(id="delayed", kind="delayed"),
        dict(id="environments", kind="environments"),
    ])
    trials = [dict(id=path, kind="lifecycle", path=path) for path in ("publish", *ERRORS)]
    return {"INST-08": dict(plan="instance-history", samples=applications),
            "INST-09": dict(plan="instance-completion", samples=trials)}


def validate(code, data):
    original = fixed().get(code)
    if (not original or not isinstance(data, dict) or set(data) != set(original)
            or not isinstance(data["samples"], list) or not 0 < len(data["samples"]) <= len(original["samples"])):
        raise ValueError("invalid application history")
    original["samples"] = [sample for sample in original["samples"] if sample in data["samples"]]
    if canonical(data) != canonical(original):
        raise ValueError("altered template, capture, or request order")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def expected(sample):
    kind = sample["kind"]
    if kind == "ordered":
        # A exposes (x,y), B exposes (y,x). Creation order is irrelevant.
        pair = {"A": dict(first="Integer", second="String"), "B": dict(first="String", second="Integer")}
        first, second, third = sample["calls"]
        return dict(binding=True, call1=pair[first], call2=pair[second], call3=pair[third],
                    repeatEqual=True, swapped=pair[second])
    if kind == "identity":
        return dict(equalInputs=True, first=True, second=True, equalOutputs=True)
    if kind == "capture":
        if sample["mutate"]:
            return dict(before=True, sameKey=True, newKey=True, newTemplate=True)
        return dict(before="Integer", sameKey="Integer", newKey="Integer",
                    newTemplate="Integer", original="Integer")
    if kind == "delayed":
        integer = dict(param="Integer", result="Integer")
        return dict(pending=True, firstFn=integer, directFn=integer, repeatFn=integer,
                    changedFn=dict(param="String", result="String"),
                    firstType="Integer", directType="Integer", repeatType="Integer")
    if kind == "environments":
        return dict(local1=True, local2=True, separate=True,
                    result1=dict(arg="Integer", localType="Integer"),
                    result2=dict(arg="Integer", localType="String"))
    if kind != "lifecycle":
        raise ValueError("unknown instance control")
    failure = ERRORS.get(sample["path"])
    answer = failure or "Integer"
    # Each query relies on the very same outcome, even via an extra wrapper.
    published = {k: dict(members=not failure, final=not failure, result="none" if failure else "Integer")
                 for k in ("first", "peer", "direct", "alias", "shared")}
    return dict(stable="String", guard=True, enter=dict(first=True, peer=True, unpublished=True),
                production=failure or "published", initial=dict(first=answer, peer=answer),
                retry=dict(original=answer, direct=answer, alias=answer), shared=answer,
                independent=dict(stable="String", separate="Number", other="Integer"),
                publication=published, links=dict(extra=0, missing=0), rebuilt="Integer")


def trace_shape(kind):
    # Only the *shape* of these observations is required. Raw identity, cache
    # cardinality and callback counts are not language-level guarantees.
    if kind == "ordered":
        return dict(calls=dict(A=int, B=int), entries=dict(A=int, B=int), sameRequest=bool, sameResult=bool)
    if kind == "identity":
        return dict(structuralCalls=int, sameOutput=bool, identical=str, equivalent=str)
    if kind == "capture":
        return dict(callsAfterRepeat=int, totalCalls=int, before=str, sameKey=str,
                    newKey=str, newTemplate=str, original=str)
    if kind == "delayed":
        return dict(component=bool, directReuse=bool, repeatReuse=bool,
                    before=dict(templateCalls=int, functionCalls=int, entries=int,
                                templateWaiting=bool, functionWaiting=bool),
                    after=dict(templateCalls=int, functionCalls=int, entries=int, specializations=int))
    if kind == "environments":
        return dict(sameId=bool)
    return dict(initial=dict(calls=int, entries=int, owner=bool, peer=bool),
                after=dict(calls=int, entries=int, firstDead=bool, peerDead=bool, stale=bool))


def check_shape(actual, shape):
    required = shape if isinstance(shape, type) else type(shape)
    if type(actual) is not required:
        raise ValueError("wrong instance observation type")
    if required is dict:
        if actual.keys() != shape.keys():
            raise ValueError("missing or unexpected instance stage")
        for key, value in shape.items():
            check_shape(actual[key], value)
    elif required is int and actual < 0:
        raise ValueError("negative event or cache count")
    elif required is str:
        if actual in ("Integer", "String", "Number", "Never", "other"):
            return
        if (shape is str or actual not in ("none", "published", "unfinished", "unanswered", "loop",
                                          *ERRORS.values())
                and not re.fullmatch(r"(?:dead|other)@[1-9][0-9]*", actual)):
            raise ValueError("unrecognized instance outcome")


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def reference_report(data):
    trials = data["samples"]
    origin = ("稳定模板替换、调用历史及独立管理器" if data["plan"] == "instance-history"
              else "模板生产任务、两名请求者、重试及独立依赖")
    return dict(origin=origin, samples=len(trials), stages={s["id"]: expected(s) for s in trials})


def inspect(data):
    """Return raw observations, including the descriptive-only trace for each case."""
    rows = run_lua("inst_state.lua", data)
    if not isinstance(rows, dict) or set(rows) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing or unexpected instance sample")
    for sample in data["samples"]:
        check_shape(rows[sample["id"]], dict(facts=expected(sample), trace=trace_shape(sample["kind"])))
    return rows


def observe_foreign():
    """Non-language experiment only. Never registered or replayed as an instance."""
    return run_lua("inst_state.lua", {"plan": "foreign-observation"})


def validate_trace(data, trace):
    check_shape(trace, {s["id"]: trace_shape(s["kind"]) for s in data["samples"]})


def evaluate(data):
    rows = inspect(data)
    count, failures = 0, []
    for sample in data["samples"]:
        key = sample["id"]
        for stage, want in expected(sample).items():
            actual = rows[key]["facts"][stage]
            count += 1
            if canonical(want) != canonical(actual):
                failures.append(dict(id=f"{key}/{stage}", expected=want, actual=actual))
    return count, failures, {key: row["trace"] for key, row in rows.items()}
