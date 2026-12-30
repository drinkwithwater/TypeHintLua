"""The allowed unit is a complete, reviewed observation, never an error count."""
from collections import Counter
from pathlib import PurePosixPath
import re

from .common import CONFIG, clean_output, decode, invoke, read, require

FIELDS = ("file", "line", "column", "severity", "message")
CATEGORIES = {"SOURCE_ERROR", "CHECKER_ERROR", "SPEC_GAP", "UNSUPPORTED", "DECLARATION_GAP",
              "ANALYSIS_BLOCKED", "INTERNAL_ERROR", "UNCLASSIFIED"}


def path_of(name):
    require(isinstance(name, str) and name, "empty filename")
    path = name.replace("\\", "/").removeprefix("./")
    require(path and not PurePosixPath(path).is_absolute() and ".." not in path.split("/")
            and not re.match(r"^[A-Za-z]:", path), "unexpected path outside project")
    return path


def ordered(rows):
    require(isinstance(rows, list), "expected diagnostics array")
    result = []
    for d in rows:
        require(isinstance(d, dict) and set(d) == set(FIELDS)
                and all(type(d[k]) is int for k in ("line", "column", "severity"))
                and d["line"] > 0 and d["column"] >= 0 and 1 <= d["severity"] <= 4
                and isinstance(d["message"], str) and d["message"], f"invalid diagnostic {d}")
        # Preserve message whitespace. Only normalize the path portion of embedded locations.
        msg = re.sub(r"\./(?:thlua|lib)[\\/][\w./\\-]+\.thlua(?=:\d+,\d+)",
                     lambda m: m[0].replace("\\", "/"), d["message"])
        result.append(dict(d, file=path_of(d["file"]), message=msg))
    return sorted(result, key=identity)


def identity(row):
    return tuple(row[k] for k in FIELDS)


def parse_check(p):
    rows = ordered(decode(clean_output(p)))
    require(p.returncode == int(any(d["severity"] == 1 for d in rows)),
            "checker exit code disagrees with diagnostic severities")
    return rows


def variants(data, revision, source):
    require(data["schemaVersion"] == 2 and data["revision"] == revision, "wrong baseline revision")
    records = {}
    for item in data["diagnostics"]:
        key = item["id"]
        require(re.fullmatch(r"SELF-\d{4}", key) and key not in records
                and item["classification"] in CATEGORIES and item["reason"].strip(),
                "invalid or duplicate baseline entry")
        records[key] = item["diagnostic"]
    groups = data["observations"]
    require(set(groups) == {"S0", "S1"} and source in groups, "invalid observation groups")
    choices = {}
    used = set()
    for name, group in groups.items():
        require(isinstance(group, dict) and group, "empty observation group")
        choices[name] = {}
        for label, keys in group.items():
            require(label and isinstance(keys, list) and len(set(keys)) == len(keys)
                    and set(keys) <= records.keys(), "bad observation")
            used.update(keys)
            rows = ordered([records[k] for k in keys])
            require(rows not in choices[name].values(), "duplicate observation")
            choices[name][label] = rows
    require(used == records.keys(), "orphan baseline entry")
    return choices[source]


def delta(a, b):
    """Preserve multiplicity. Pair only unambiguous single-field edits."""
    old, new = (Counter(map(identity, seq)) for seq in (a, b))
    minus, plus = sorted((old-new).elements()), sorted((new-old).elements())
    changes = []
    for kind, positions in (("DIFF-03", (1, 2)), ("DIFF-04", (3,)), ("DIFF-05", (4,))):
        def key(row):
            return tuple(v for i, v in enumerate(row) if i not in positions)
        left, right = Counter(map(key, minus)), Counter(map(key, plus))
        for prev in minus.copy():
            if left[key(prev)] == right[key(prev)] == 1:
                now = next(row for row in plus if key(row) == key(prev))
                minus.remove(prev)
                plus.remove(now)
                changes.append(dict(kind=kind, before=dict(zip(FIELDS, prev)), after=dict(zip(FIELDS, now))))
    changes.extend(dict(kind="DIFF-02", before=dict(zip(FIELDS, v))) for v in minus)
    changes.extend(dict(kind="DIFF-01", after=dict(zip(FIELDS, v))) for v in plus)
    return changes


def classify(rows, choices, strict=False):
    matched = next((name for name, expected in choices.items() if expected == rows), None)
    nearest = min(choices, key=lambda name: len(delta(choices[name], rows)))
    changes = delta(choices[nearest], rows)
    if matched:
        status = "KNOWN" if rows else "PASS"
    else:
        status = "RESOLVED" if all(c["kind"] == "DIFF-02" for c in changes) else "CHANGED"
    return dict(status=status, observation=matched, comparedWith=nearest, changes=changes,
                accepted=(not rows if strict else matched is not None))


def check(binary, root, lock, source, strict=False):
    p = invoke([binary, "check", "--project", ".", "--json"], root, codes=(0, 1))
    rows = parse_check(p)
    choices = variants(read(CONFIG / "baselines/self-check.json"), lock["revision"], source)
    return dict(raw=decode(p.stdout), diagnostics=rows, exit=p.returncode, seconds=p.seconds,
                **classify(rows, choices, strict))
