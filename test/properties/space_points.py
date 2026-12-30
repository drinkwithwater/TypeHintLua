"""HS-01/10. Compare real stdio hovers at equal points before/after a suffix edit."""
from integration import test_lsp

from .replay import canonical

CODE = "SPACE-17"
TYPES = {"3": "Literal(3)", '"done"': "Literal('done')"}


def fixed():
    return {CODE: {"samples": [dict(id="number", first="3", last='"done"'),
                                dict(id="text", first='"done"', last="3")]}}


def validate(code, data):
    if (code != CODE or not isinstance(data, dict) or not isinstance(data.get("samples"), list)
            or not 1 <= len(data["samples"]) <= 2):
        raise ValueError("invalid hover history")
    subset = [s for s in fixed()[CODE]["samples"] if s in data["samples"]]
    if canonical(data) != canonical(dict(samples=subset)):
        raise ValueError("unregistered hover program")


def candidates(data):
    if len(data["samples"]) > 1:
        for sample in data["samples"]:
            yield dict(samples=[sample])


def observe_points(sample):
    case = test_lsp.LspTests()
    try:
        case.setUp()
        session = test_lsp.Session(case)
        case.initialize(session)
        uri = case.write("points.thlua", "").as_uri()
        prefix = "local item:Union(Integer,String) = 1\nitem = " + sample["first"] + "\nprint(item)\n"
        suffix = "item = " + sample["last"] + "\nprint(item)\n"
        facts = {}
        for version, source, points in [
                (1, prefix, [("prefix", 2)]),
                (2, prefix + suffix, [("early", 2), ("late", 4), ("repeat", 2)]),
                (3, prefix, [("undo", 2)])]:
            case.check_revision(session, uri, version, source, [])
            for tag, line in points:
                params = {"textDocument": {"uri": uri}, "position": {"line": line, "character": 8}}
                reply = session.request(tag, "textDocument/hover", params)["result"]["contents"]
                case.assertEqual(reply["kind"], "plaintext")
                facts[tag] = reply["value"]
        case.shutdown(session)
        return facts
    finally:
        case.doCleanups()


def expected_count(data):
    return 5 * len(data["samples"])


def validate_trace(data, trace):
    if (not isinstance(trace, dict) or set(trace) != {s["id"] for s in data["samples"]}
            or any(not isinstance(row, dict) or set(row) != {"prefix", "early", "late", "repeat", "undo"}
                   or any(not isinstance(v, str) or not v for v in row.values()) for row in trace.values())):
        raise ValueError("invalid hover observations")


def evaluate(data):
    failures, trace = [], {}
    for sample in data["samples"]:
        name = sample["id"]
        row = trace[name] = observe_points(sample)
        for key in ("prefix", "early", "late", "repeat", "undo"):
            expected = TYPES[sample["last" if key == "late" else "first"]]
            if row[key] != expected:
                failures.append(dict(id=name + "/" + key, expected=expected, actual=row[key]))
    return expected_count(data), failures, trace
