"""Load the reviewed inputs independently of the command-line runner."""
import json
import re
from pathlib import Path

TEST = Path(__file__).resolve().parents[1]
ROOT = TEST.parent
CASES = TEST / "cases"
BASELINES = TEST / "baselines"
PHASES = ("compile", "check", "run")
CASE_FIELDS = {"name", "description", "source", "project", "entry", "run",
               "compile", "lua", "syntaxError", "diagnostics", "stdout",
               "origin", "legacyMarkers", "rule", "knownFailure"}
CASE_NAME = re.compile(r"[a-z0-9_]+(?:/[a-z0-9_]+)+")


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def unique_object(pairs):
    obj = {}
    for field, value in pairs:
        if field in obj:
            raise ValueError(f"duplicate JSON key {field!r}")
        obj[field] = value
    return obj


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def inside(root, relative, *, directory=False):
    if not nonempty(relative):
        raise ValueError(f"invalid path {relative!r} under {root}")
    path = (root / relative).resolve()
    if (Path(relative).is_absolute() or not path.is_relative_to(root.resolve())
            or not (path.is_dir() if directory else path.is_file())):
        raise ValueError(f"invalid path {relative!r} under {root}")
    return path


def phases(case):
    yield "compile"
    if "diagnostics" in case:
        yield "check"
    if "stdout" in case:
        yield "run"


def diagnostics(values):
    """Canonicalize order, never multiplicity. No fuzzy message matching."""
    fields = {"file", "line", "column", "severity", "message"}
    if not isinstance(values, list):
        raise ValueError("expected a diagnostic array")
    for item in values:
        if (not isinstance(item, dict) or item.keys() != fields
                or not all(isinstance(item[k], str) for k in ("file", "message"))
                or not all(type(item[k]) is int for k in ("line", "column", "severity"))
                or item["line"] < 1 or item["column"] < 0 or item["severity"] not in range(1, 5)):
            raise ValueError(f"invalid diagnostic {item!r}")
    return sorted(values, key=lambda d: (d["file"], d["line"], d["column"], d["severity"], d["message"]))


def validate_failure(case):
    failure = case["knownFailure"]
    if (not isinstance(failure, dict) or failure.keys() != {"phase", "reason", "observed"}
            or failure["phase"] not in ("compile", "run") or failure["phase"] not in phases(case)
            or not nonempty(failure["reason"])):
        raise ValueError(f"{case['name']}: missing failure signature, phase or reason")
    observed = failure["observed"]
    if failure["phase"] == "run":
        valid = (isinstance(observed, dict) and observed.keys() == {"code", "out", "err"}
                 and type(observed["code"]) is int and observed["code"] in (0, 1)
                 and isinstance(observed["out"], str) and isinstance(observed["err"], str)
                 and observed != {"code": 0, "out": case["stdout"], "err": ""})
    elif "syntaxError" in case:
        valid = (isinstance(observed, dict) and observed.keys() == {"accepted"}
                 and isinstance(observed["accepted"], str))
    else:
        valid = nonempty(observed)
    if not valid:
        raise ValueError(f"{case['name']}: invalid known failure signature")


def validate_cases(cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError("expected a nonempty test catalog")
    names, paths, methods = set(), set(), set()
    for case in cases:
        if not isinstance(case, dict) or not nonempty(case.get("name")):
            raise ValueError("case requires a name")
        name = case["name"]
        method = name.replace("/", "_")
        if not CASE_NAME.fullmatch(name) or name in names or method in methods:
            raise ValueError(f"duplicate or invalid test ID {name}")
        names.add(name)
        methods.add(method)
        if unknown := case.keys() - CASE_FIELDS:
            raise ValueError(f"{name}: unknown fields {sorted(unknown)}")
        if not nonempty(case.get("description")) or ("project" in case) == ("source" in case):
            raise ValueError(f"{name}: require a description and one input")
        if not (case.keys() & {"syntaxError", "compile", "diagnostics", "stdout", "lua"}):
            raise ValueError(f"{name}: fixture has no expectations")
        if case.get("compile", True) is not True or not isinstance(case.get("stdout", ""), str):
            raise ValueError(f"{name}: invalid compile or stdout expectation")
        origin = case.get("origin", name)
        if not isinstance(origin, str) or not CASE_NAME.fullmatch(origin):
            raise ValueError(f"{name}: invalid origin")
        if "legacyMarkers" in case or origin.startswith("legacy/"):
            if case.get("legacyMarkers") is not True or "diagnostics" not in case or "source" not in case:
                raise ValueError(f"{name}: legacy markers require a checked single source")
        project = "project" in case
        source = inside(TEST, case["project" if project else "source"], directory=project)
        if source in paths or not source.is_relative_to(CASES):
            raise ValueError(f"{name}: duplicate or misplaced input")
        paths.add(source)
        if project:
            inside(source, case.get("entry"))
            if "run" in case:
                if "stdout" not in case:
                    raise ValueError(f"{name}: run requires stdout")
                inside(source, case["run"])
        elif "entry" in case or "run" in case:
            raise ValueError(f"{name}: only projects can override entry or run")
        if "lua" in case:
            if not inside(TEST, case["lua"]).is_relative_to(BASELINES):
                raise ValueError(f"{name}: misplaced Lua baseline")
        if "syntaxError" in case and (not nonempty(case["syntaxError"])
                                      or case.keys() & {"stdout", "diagnostics", "lua"}):
            raise ValueError(f"{name}: invalid syntax requires a compiler error only")
        if name.startswith("conformance/") and not case.get("rule"):
            raise ValueError(f"{name}: missing rule")
        if "rule" in case and ("diagnostics" not in case or not nonempty(case["rule"])
                               or not re.fullmatch(r"[A-Z]+-\d{2}", case["rule"])):
            raise ValueError(f"{name}: a rule requires a check and a valid ID")
        if "diagnostics" in case:
            diagnostics(case["diagnostics"])
        if "knownFailure" in case:
            validate_failure(case)


def validate_gaps(cases, gaps):
    if not isinstance(gaps, dict):
        raise ValueError("expected type gaps keyed by test ID")
    by_name = {case["name"]: case for case in cases}
    for name, gap in gaps.items():
        case = by_name.get(name)
        if (not case or not case.get("rule") or not isinstance(gap, dict)
                or gap.keys() != {"reason", "observed"} or not nonempty(gap["reason"])):
            raise ValueError(f"{name}: orphan or unexplained type gap")
        if diagnostics(case["diagnostics"]) == diagnostics(gap["observed"]):
            raise ValueError(f"{name}: gap is identical to the target")


def load():
    cases = read_json(CASES / "manifest.json")
    validate_cases(cases)
    gaps = read_json(BASELINES / "gaps.json")
    validate_gaps(cases, gaps)
    return cases, gaps
