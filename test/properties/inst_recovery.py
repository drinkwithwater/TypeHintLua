"""INST-16. Independent contract for shared keys and active-schedule cancellation."""
from itertools import product
import re

from .host import run_lua
from .replay import canonical


ERRORS = {"throw": "shared template failure", "invalid": "to type failed",
          "mutual": "recursive build type"}
ANSWERS = {"Integer", "String", "Number", "False", "Never", "other", "loop", "pending",
           "unfinished", "unanswered", "cancelled", *ERRORS.values()}
PAIR = {"a", "b"}
RETRIES = {"original", "a2", "b2", "late"}
LEGACY = "shared-instance-recovery"


def fixed():
    samples = [dict(id=path + "-" + order, mode="late", path=path, order=order)
               for path, order in product(("publish", *ERRORS), ("ab", "ba"))]
    samples += [dict(id="main-" + path, mode="main", path=path, order="ab")
                for path in ("publish", "throw", "cancel")]
    return {"INST-16": dict(plan=LEGACY + "-v2", samples=samples)}


def validate(code, data):
    original = fixed().get(code)
    if (not original or not isinstance(data, dict) or not isinstance(data.get("samples"), list)
            or not 1 <= len(data["samples"]) <= len(original["samples"])):
        raise ValueError("invalid recovery batch")
    if data.get("plan") == LEGACY:
        original["plan"] = LEGACY
    original["samples"] = [s for s in original["samples"] if s in data["samples"]]
    if canonical(data) != canonical(original):
        raise ValueError("changed recovery keys, order or scheduler window")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def expected(sample):
    path = sample["path"]
    success = path == "publish"
    failure = ERRORS.get(path)
    source = success or path == "mutual"

    def component(ready, value):
        return dict(members=ready, final=ready, result=value if ready else "none")

    def replies(**values):
        return {name: dict(count=1, answer=answer) for name, answer in values.items()}

    pub = dict(source=component(source, "Integer"), a=component(success, "Integer"),
               b=component(success, "String"))
    initial = replies(a=failure or "Integer", b=failure or "String")
    if sample["mode"] == "main":
        diagnostics = []
        if failure:
            diagnostics.append(dict(file="[test]", line=1, column=1, severity=1, message=failure))
        if path == "cancel":
            initial = replies(a="cancelled", b="cancelled")
        return dict(exit="interrupt by cancelSchedule()" if path == "cancel" else "resolved",
                    notifications=1, diagnostics=diagnostics, publication=pub, fresh="Integer",
                    initial=initial, finishedBeforeNotification=True,
                    links=dict(extra=0, missing=0, pending=0))

    return dict(production=failure or "published", before=pub, initial=initial,
                retry=replies(original=failure or "Integer", a2=failure or "Integer",
                              b2=failure or "String", late=failure or "Integer"),
                independent=replies(stable="Number", prior="Number", fresh="False"),
                after=dict(pub, a2=component(success, "Integer"), b2=component(success, "String"),
                           late=component(success, "Integer")), links=dict(extra=0, missing=0))


def keys(value, names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError("incomplete recovery observation")


def counter(value, low=0, high=None):
    if type(value) is not int or value < low or high is not None and value > high:
        raise ValueError("invalid recovery count")


def check_requests(row, names):
    keys(row, names)
    for result in row.values():
        keys(result, {"answer", "count"})
        counter(result["count"])
        answer = result["answer"]
        if not isinstance(answer, str) or (answer not in ANSWERS and not re.fullmatch(r"dead@[1-9]\d*", answer)):
            raise ValueError("unknown request outcome")


def validate_trace(data, trace):
    keys(trace, {s["id"] for s in data["samples"]})
    for sample in data["samples"]:
        row = trace[sample["id"]]
        main = sample["mode"] == "main"
        fields = {"ticks", "exit", "requests", "links"} if main else {"early", "initial", "retry"}
        keys(row, fields | {"first", "callbacks", "pending"})
        if row["first"] not in ("ab", "ba"):
            raise ValueError("missing shared dependency barrier")
        counter(row["callbacks"], 2, 16)
        counter(row["pending"])
        if main:
            if row["exit"] not in ("resolved", "rejected", "interrupt by cancelSchedule()"):
                raise ValueError("missing main check outcome")
            counter(row["ticks"], 2, 16)
            check_requests(row["requests"], PAIR)
            keys(row["links"], {"extra", "missing"})
            for value in row["links"].values():
                counter(value)
        else:
            check_requests(row["early"], PAIR)
            check_requests(row["initial"], PAIR)
            check_requests(row["retry"], RETRIES)


def checked(model, observed):
    if type(model) is not type(observed):
        raise ValueError("malformed recovery observation")
    if isinstance(model, dict):
        keys(observed, model)
        return {key: checked(item, observed[key]) for key, item in model.items()}
    if isinstance(model, list):
        for diagnostic in observed:
            keys(diagnostic, {"file", "line", "column", "severity", "message"})
            for key in ("line", "column", "severity"):
                counter(diagnostic[key], 1)
            if not all(isinstance(diagnostic[n], str) for n in ("file", "message")):
                raise ValueError("invalid schedule diagnostic")
    elif type(model) is int:
        counter(observed)
    return observed


def facts(sample, row):
    target = expected(sample)
    observed = checked(target, row["facts"])
    for group in ("initial", "retry", "independent"):
        if group not in target:
            continue
        check_requests(observed[group], target[group])
        # Distances depend on the internal wrapper strategy. Keep the exact
        # paths in the trace and compare only the terminal classification.
        for r in observed[group].values():
            if r["answer"].startswith("dead@"):
                r["answer"] = "dead"
    return observed


def project(data, sample, values):
    """Keep the original comparisons when replaying a pre-Future observation."""
    if data["plan"] == LEGACY and sample["mode"] == "main":
        del values["finishedBeforeNotification"], values["links"]
        if sample["path"] != "publish":
            del values["initial"]
        if sample["path"] == "throw" and values["exit"] in ("resolved", "rejected"):
            values["exit"] = "ended"
    return values


def expected_count(data):
    return sum(len(project(data, s, expected(s))) for s in data["samples"])


def reference_report(data):
    return dict(origin="不同实参共同等待、互相依赖和实际主调度撤销", samples=len(data["samples"]),
                stages={s["id"]: list(project(data, s, expected(s))) for s in data["samples"]})


def evaluate(data):
    rows = run_lua("inst_recovery.lua", data, timeout=30)
    keys(rows, {s["id"] for s in data["samples"]})
    for row in rows.values():
        keys(row, {"facts", "trace"})
    trace = {key: row["trace"] for key, row in rows.items()}
    validate_trace(data, trace)
    count, failures = 0, []
    for sample in data["samples"]:
        key = sample["id"]
        observed = project(data, sample, facts(sample, rows[key]))
        for name, target in project(data, sample, expected(sample)).items():
            count += 1
            if canonical(target) != canonical(observed[name]):
                failures.append(dict(id=key + "/" + name, expected=target, actual=observed[name]))
    return count, failures, trace
