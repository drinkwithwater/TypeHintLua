"""SPACE-18. Compare real scheduler outcomes, including pre-Future runtimes."""
from .host import run_lua
from .replay import canonical

CODE = "SPACE-18"
EXPECTED = {
    "publish": dict(order="abp", cleanups=0, retried=False, coldRan=True, notifications=1,
                    exit="resolved", doneAtExit=True, published=True, clear=True, clean=True),
    "cancel": dict(order="", cleanups=3, retried=True, coldRan=False, notifications=1,
                   exit="interrupt by cancelSchedule()", doneAtExit=True, published=True,
                   clear=True, clean=True),
    "abort": dict(unrelated=False, caught=True, notifications=1, exit="resolved",
                  doneAtExit=True, oneDiagnostic=True),
    "diagnostics": dict(finished=4, primary=2, secondary=2, plain=2),
    "easyMap": dict(early="failed", late="failed", independent="Number", finished=True),
}


def fixed():
    return {CODE: dict(plan="task-outcomes", samples=[dict(id=name) for name in EXPECTED])}


def validate(code, data):
    original = fixed()[CODE]
    if code != CODE or not isinstance(data, dict) or not isinstance(data.get("samples"), list):
        raise ValueError("invalid task scenario batch")
    original["samples"] = [s for s in original["samples"] if s in data["samples"]]
    if not original["samples"] or canonical(data) != canonical(original):
        raise ValueError("changed task scenario or order")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def expected_count(data):
    return sum(len(EXPECTED[s["id"]]) for s in data["samples"])


def evaluate(data):
    rows = run_lua("space_schedule.lua", data, timeout=30)
    if not isinstance(rows, dict) or rows.keys() != {s["id"] for s in data["samples"]}:
        raise ValueError("missing task scenario")
    count, failures = 0, []
    for sample in data["samples"]:
        key = sample["id"]
        row, expected = rows[key], EXPECTED[key]
        if not isinstance(row, dict) or row.keys() != expected.keys():
            raise ValueError("incomplete task observation")
        for field, want in expected.items():
            got = row[field]
            if type(got) is not type(want) or type(got) is int and got < 0:
                raise ValueError("invalid task observation")
            count += 1
            if got != want:
                failures.append(dict(id=f"{key}/{field}", expected=want, actual=got))
    return count, failures
