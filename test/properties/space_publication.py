"""SPACE-16. Separate candidate validation from a committed subscriber's failure."""
from .host import run_lua
from .replay import canonical

CODE = "SPACE-16"
PHASES = ("merge", "validate", "notify")


def fixed():
    samples = [dict(id=phase + ("-fail" if fail else "-ok"), phase=phase, fail=fail)
               for phase in PHASES for fail in (False, True)]
    return {CODE: dict(plan="publication-boundaries", samples=samples)}


def validate(code, data):
    if (code != CODE or not isinstance(data, dict) or not isinstance(data.get("samples"), list)
            or not 1 <= len(data["samples"]) <= 6):
        raise ValueError("invalid publication batch")
    original = fixed()[CODE]
    original["samples"] = [s for s in original["samples"] if s in data["samples"]]
    if canonical(original) != canonical(data):
        raise ValueError("altered publication history")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(data, samples=[sample])


def expected(s):
    # "none" is a non-blocking miss, never a successful type. "failed"
    # means that the reader received the original failure, exactly once.
    def reply(value):
        pending = value == "none"
        return dict(state="waiting" if pending else "done", entered=1,
                    replies=0 if pending else 1, value=value)

    def readers(value):
        return {key: reply(value) for key in ("one", "two", "via")}

    def snapshot(value):
        visible = "none" if value == "failed" else value
        return dict(visible=dict(source=visible, instance=visible), readers=readers(value))

    phase, fail = s["phase"], s["fail"]
    committed = phase == "notify"
    value = "wide" if phase == "merge" else "Integer"
    final = value if committed or not fail else "failed"
    facts = dict(before=snapshot("none"), during=snapshot(value if committed else "none"),
                 callback=dict(calls=0 if phase == "merge" else 1,
                               own="none" if phase == "merge" else value,
                               argument=value if phase == "validate" else "none"),
                 outcome="space publication failure at " + phase if fail else "success",
                 after=snapshot(final), fresh=readers(final), cached=reply(final),
                 independent=reply("Number"), final=snapshot(final))
    if phase == "merge":
        facts["members"] = dict(source=2, instance=2)
    return facts


def expected_count(data):
    return sum(len(expected(s)) for s in data["samples"])


def keys(row, names):
    if not isinstance(row, dict) or row.keys() != set(names):
        raise ValueError("incomplete publication observation")


def validate_trace(data, trace):
    keys(trace, {s["id"] for s in data["samples"]})
    for trial in trace.values():
        keys(trial, ("before", "during", "after", "final"))
        for stage in trial.values():
            keys(stage, ("source", "instance"))
            for events in stage.values():
                keys(events, ("members", "result"))
                if any(type(b) is not bool for b in events.values()):
                    raise ValueError("invalid publication event flags")


def validate_fact(actual, want):
    if isinstance(want, dict):
        keys(actual, want)
        for key, value in want.items():
            validate_fact(actual[key], value)
    elif type(actual) is not type(want) or isinstance(actual, int) and actual < 0:
        raise ValueError("invalid publication fact")


def evaluate(data):
    rows = run_lua("space_publication.lua", data, timeout=30)
    keys(rows, {s["id"] for s in data["samples"]})
    count, failures, traces = 0, [], {}
    for s in data["samples"]:
        key = s["id"]
        row = rows[key]
        keys(row, ("facts", "trace"))
        traces[key] = row["trace"]
        targets = expected(s)
        validate_fact(row["facts"], targets)
        for stage, want in targets.items():
            actual = row["facts"][stage]
            if actual != want:
                failures.append(dict(id=f"{key}/{stage}", expected=want, actual=actual))
            count += 1
    return count, failures, traces
