"""GRAPH-10: wait for the same delayed field with and without a dependency cycle."""
from itertools import product
import re

from .host import run_lua
from .replay import canonical

RETRIES = ("ab-include", "ba-include", "ab-overlap", "ba-overlap")
RELATION_FIELDS = {"before", "published", "ab", "ba", "beforePair", "rebuilt", "answer"}


def fixed():
    samples = [dict(id=f"{path}-{order}", path=path, order=order, retries=list(RETRIES))
               for path, order in product(("publish", "cycle"), ("ab", "ba"))]
    samples.append(dict(id="cancel", path="cancel"))
    return {"GRAPH-10": {"plan": "recovery", "samples": samples}}


def validate(code, data):
    # Reductions select whole scenarios. A retry cannot be silently removed,
    # reordered or converted into a different type of query.
    if (code != "GRAPH-10" or not isinstance(data, dict) or set(data) != {"plan", "samples"}
            or data["plan"] != "recovery" or not isinstance(data["samples"], list)
            or not 1 <= len(data["samples"]) <= 5):
        raise ValueError("invalid recovery plan")
    original = fixed()[code]["samples"]
    if canonical(data["samples"]) != canonical([s for s in original if s in data["samples"]]):
        raise ValueError("invalid recovery scenario or retry order")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def expected(sample):
    if sample["path"] == "cancel":
        return dict(pending=True, result="interrupt by cancelSchedule()", callbacks=1,
                    closed=True, fresh=True, answer=">")
    failed = sample["path"] == "cycle"
    # b holds Integer, c holds Number. The stable pair b/c is independent
    # of d. Without a cycle, d resolves to Number and a is equivalent to c.
    target = {
        "before": "<",
        "guard": dict(restored=True, registered=True, waiters=0),
        "enter": dict(owner=True, peer=True, count=2, published="none", set=False, final=False),
        "error": "recursive build type" if failed else "none",
        "initial": dict(owner="cycle", peer="cycle") if failed else dict(owner="yes", peer="yes"),
        "retries": {query: "cycle" if failed else "no" if query == "ba-include" else "yes"
                    for query in RETRIES},
        "shared": dict(result="cycle", published="none") if failed else dict(result="yes", published="="),
        "independent": dict(stable="yes", beforePair="<", freshPair="yes"),
        "final": dict(ab="none" if failed else ">", ba="none" if failed else "<",
                      set=not failed, final=not failed, number=not failed),
        "links": dict(extra=0, missing=0, staleSet=False),
    }
    if failed:
        target["independent"].update(newManager=True, rebuilt=">")
    else:
        target["dependency"] = True
    return target


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def reference_report(data):
    samples = data["samples"]
    return {"origin": "等待事件、生产者与查询终态", "samples": len(samples),
            "stages": {s["id"]: list(expected(s)) for s in samples},
            "retryQueries": sum(len(s.get("retries", ())) for s in samples)}


def check_shape(actual, target, field=None):
    if type(actual) is not type(target):
        raise ValueError("invalid recovery observation type")
    if isinstance(target, dict):
        if actual.keys() != target.keys():
            raise ValueError("incomplete recovery trace")
        for key, value in target.items():
            check_shape(actual[key], value, key)
    elif field in RELATION_FIELDS:
        if actual not in ("none", "=", "<", ">", "&", "~"):
            raise ValueError("invalid published relation")
    elif target in ("yes", "no", "cycle"):
        if not re.fullmatch(r"yes|no|cycle|unfinished|not-started|unanswered|loop|(?:dead|other)@[1-9][0-9]*",
                            actual):
            raise ValueError("unknown request outcome")
    elif type(target) is int and actual < 0:
        raise ValueError("negative recovery counter")


def evaluate(data):
    results = run_lua("graph_recovery.lua", data)
    if not isinstance(results, dict) or set(results) != {s["id"] for s in data["samples"]}:
        raise ValueError("missing or unexpected recovery scenario")
    count, failures = 0, []
    for sample in data["samples"]:
        key = sample["id"]
        target, actual = expected(sample), results[key]
        check_shape(actual, target)
        for stage, value in target.items():
            count += 1
            if actual[stage] != value:
                failures.append(dict(id=f"{key}/{stage}", expected=value, actual=actual[stage]))
    return count, failures
