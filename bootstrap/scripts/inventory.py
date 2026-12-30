"""Static source roles and independent observations of the embedded checker."""
from collections import Counter
from pathlib import Path, PurePosixPath
import re

from .common import (CONFIG, clean_output, decode, invoke, read, require, sha, source_names, write)
from .diagnostics import path_of

HOST = {"thlua.server.json", "thlua.server.stdio"}
FLAGS = {"unchecked": r"@\?", "nonNilCast": r"@!", "any": r"\bAny\b",
         "noCheck": r"\.nocheck\b", "open": r"\.open\b", "explicitGeneric": r"@<"}
DECL = re.compile(r"\bfunction(?:[.:]\w+(?:\([^\n]*?\))?)?\s+(?:[\w.]+:)?(\w+)@<")
DEP = re.compile(r"""\b(?:require|import)(?:@<[^>\n]+>)?\s*\(?\s*["']([\w.]+)["']""")


def inventory(root):
    files = source_names(root)
    texts = {name: (root / name).read_text(encoding="utf-8") for name in files}
    # Textual hints for manual review, not a parser or an exemption list.
    generics = {name for text in texts.values() for name in DECL.findall(text)}
    call = re.compile(r"\b(" + "|".join(sorted(generics)) + r")\s*\(") if generics else None
    result = {}
    modules = set()
    for name, text in texts.items():
        module = name.split(".d.thlua")[0] if name.endswith(".d.thlua") else name.rsplit(".", 1)[0]
        module = module.replace("/", ".")
        if name == "throot.thlua":
            role = "project-root"
        elif name.endswith(".d.thlua"):
            role = "declaration"
        elif name.startswith("lib/"):
            role = "external"
        elif module in HOST:
            role = "host-replaced"
        elif name == "thlua/code/ParseEnv.lua":
            role = "seed"
        elif name.endswith(".lua"):
            role = "lua"
        elif name.startswith("thlua/global/"):
            role = "global-wrapper"
        elif PurePosixPath(name).with_suffix(".lua").as_posix() in texts:
            role = "shadowed"
        else:
            role = "module"
        embedded = role not in ("project-root", "declaration", "external", "shadowed")
        if embedded:
            require(module not in modules, f"module name collision: {module}")
            modules.add(module)
        flags = {}
        for key, pattern in FLAGS.items():
            lines = [i for i, line in enumerate(text.splitlines(), 1) if re.search(pattern, line)]
            if lines:
                flags[key] = lines
        suspects = [(i, m[1]) for i, line in enumerate(text.splitlines(), 1)
                    for m in (call.finditer(line) if call else ())]
        result[name] = dict(module=module, role=role, embedded=embedded,
                            compile=name.endswith(".thlua") and role != "declaration",
                            sha256=sha(root / name), literalDependencies=sorted(set(DEP.findall(text))),
                            reviewLines=flags, possibleImplicitCalls=suspects)
    return result


def coverage(binary, root):
    p = invoke([binary, "run", CONFIG / "scripts/observe.lua"], root)
    result = decode(clean_output(p))
    require(isinstance(result, dict) and set(result) == {"files", "modules"}, "missing module observation")
    for k in result:
        require(isinstance(result[k], list) and result[k] and all(isinstance(v, str) and v for v in result[k]),
                "invalid coverage list")
        names = sorted(path_of(v) for v in result[k])
        require(len(set(names)) == len(names), "duplicate module observation")
        result[k] = names
    return result


def names_in(entries, group):
    require(isinstance(entries, list) and all(isinstance(v, str) and v for v in entries)
            and len(set(entries)) == len(entries), f"invalid coverage group {group}")
    return set(entries)


def coverage_policy(lock, source, compiler):
    """Disk inputs follow the source snapshot. Loaded Lua modules follow the binary."""
    policy = read(CONFIG / "baselines/compatibility.json")
    require(policy["schemaVersion"] == 2 and policy["revision"] == lock["revision"],
            "stale coverage policy")
    require(source in ("S0", "S1") and compiler in ("stable", "dev"), "unknown matrix input")
    apply = {"sources": source == "S1", "files": source == "S1", "modules": compiler == "dev"}
    require(policy["changes"].keys() == apply.keys(), "invalid coverage changes")
    result = {}
    for group, current in apply.items():
        base = names_in(policy[group], group)
        changes = policy["changes"][group]
        require(set(changes) == {"add", "remove"}, f"invalid changes to {group}")
        added = names_in(changes["add"], group)
        removed = names_in(changes["remove"], group)
        require(base and removed <= base and added.isdisjoint(base), f"stale changes to {group}")
        result[group] = sorted((base - removed) | added if current else base)
    return result


def audit(rows, observation, policy):
    """Separate disk inputs, virtual global declarations and compiler-side requires."""
    files, loaded = set(observation["files"]), set(observation["modules"])
    drift = {}
    for group in ("sources", "files", "modules"):
        require(names_in(policy[group], group), f"empty coverage group {group}")
    for group in ("files", "modules"):
        expected, actual = set(policy[group]), set(observation[group])
        if expected != actual:
            drift[group] = dict(missing=sorted(expected-actual), added=sorted(actual-expected))
    names = set(rows)
    expected = set(policy["sources"])
    if names != expected:
        drift["sources"] = dict(missing=sorted(expected-names), added=sorted(names-expected))
    for path, row in rows.items():
        module, role = row["module"], row["role"]
        virtual = "@virtual-file:" + module.split(".")[-1]
        row["loaded"] = row["embedded"] and module in loaded and role not in ("host-replaced", "shadowed")
        if path in files:
            row["checked"] = "disk"
        elif role == "global-wrapper" and virtual in files:
            row["checked"] = "compiler-global"
        else:
            row["checked"] = "not-observed"
    return dict(drift=drift, checked=dict(Counter(r["checked"] for r in rows.values())),
                loaded=sum(r["loaded"] for r in rows.values()),
                embedded=sum(r["embedded"] for r in rows.values()),
                requiresCompilation=sum(r["compile"] for r in rows.values()))


def compile_modules(binary, root, rows, folder):
    folder.mkdir(parents=True, exist_ok=False)
    tasks = [dict(path=path, out=str(folder / f"{n}.lua"))
             for n, (path, item) in enumerate(rows.items()) if item["compile"]]
    require(tasks, "empty compilation")
    write(folder / "input.json", tasks)
    p = invoke([binary, "run", CONFIG / "scripts/compile.lua", folder / "input.json"], root)
    results = decode(clean_output(p))
    require(isinstance(results, list) and len(results) == len(tasks), "incomplete compile output")
    records = {}
    for task, info in zip(tasks, results, strict=True):
        path = task["path"]
        require(isinstance(info, dict) and info.get("path") == path, "wrong compiler output path")
        if set(info) == {"path", "failure"}:
            require(isinstance(info["failure"], str) and info["failure"], "bad compile failure")
            records[path] = {"failure": info["failure"]}
            continue
        output = Path(task["out"])
        require(set(info) == {"path", "bytes"} and type(info["bytes"]) is int
                and output.stat().st_size == info["bytes"], "missing or truncated Lua output")
        records[path] = {"bytes": info["bytes"], "sha256": sha(output)}
    return dict(seconds=p.seconds, records=records,
                bytes=sum(v.get("bytes", 0) for v in records.values()),
                failures=[k for k, v in records.items() if "failure" in v])
