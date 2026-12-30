"""HS-10. Two independent finite evaluators, not a production cache benchmark."""
import re

VALUES = ("Integer", "String", "Boolean", None)


def history(name, levels, width, edits):
    return dict(id=name, depth=levels, width=width,
                edits=[[i, *edit] for i, edit in enumerate(edits, 1)])


def fixed():
    return {"SPACE-14": {"samples": [
        history("shadow", 3, 2, [(1, 1, "Integer"), (2, 1, "String"), (1, 1, "Boolean"),
                                  (3, 1, "String"), (3, 1, None), (2, 1, None)]),
        history("export", 1, 2, [(0, 1, "String"), (0, 1, None), (0, 2, "String"),
                                  (0, 2, "Boolean"), (0, 1, "String")]),
        history("capture", 2, 1, [(1, 1, "String"), (2, 1, "Integer"), (1, 1, None),
                                   (2, 1, None), (0, 1, "Boolean"), (0, 1, "Boolean")])
    ]}}


def generate(rng, count, depth, width):
    samples = []
    for i in range(1, count + 1):
        d, w = rng.randint(1, depth), rng.randint(1, width)
        edits = [(rng.randint(0, d), rng.randint(1, w), rng.choice(VALUES))
                 for _ in range(2 + d * w)]
        samples.append(history(f"s{i}", d, w, edits))
    return {"samples": samples}


def check_bounds(sample, depth, width):
    if sample["depth"] > depth or sample["width"] > width:
        raise ValueError("history exceeds frame or name bounds")


def validate(code, data):
    if (not isinstance(data, dict) or data.keys() != {"samples"}
            or not isinstance(data["samples"], list) or not 1 <= len(data["samples"]) <= 120):
        raise ValueError("invalid history batch")
    known = {s["id"]: s for s in fixed()["SPACE-14"]["samples"]}
    seen = set()
    for s in data["samples"]:
        if (not isinstance(s, dict) or s.keys() != {"id", "depth", "width", "edits"}
                or not isinstance(s["id"], str) or s["id"] in seen
                or code == "SPACE-15" and not re.fullmatch(r"s[1-9][0-9]{0,2}", s["id"])
                or code == "SPACE-14" and s["id"] not in known
                or code not in ("SPACE-14", "SPACE-15")
                or any(type(s[k]) is not int or not 1 <= s[k] <= 4 for k in ("depth", "width"))
                or not isinstance(s["edits"], list) or not 1 <= len(s["edits"]) <= 18):
            raise ValueError("invalid history")
        seen.add(s["id"])
        last = 0
        for e in s["edits"]:
            if (not isinstance(e, list) or len(e) != 4 or any(type(n) is not int for n in e[:3])
                    or not last < e[0] <= 18 or not 0 <= e[1] <= s["depth"]
                    or not 1 <= e[2] <= s["width"] or e[3] not in VALUES):
                raise ValueError("invalid edit")
            last = e[0]
        if code == "SPACE-14":
            original = known[s["id"]]
            if (s["depth"] != original["depth"] or s["width"] != original["width"]
                    or any(e not in original["edits"] for e in s["edits"])):
                raise ValueError("changed fixed edit")


def rebuild(prefix, depth, width):
    # Read the last write at each coordinate from scratch. Frame 0 exports,
    # frame 1 defines a template, the innermost frame is its caller.
    answer = {}
    for key in range(1, width + 1):
        for start in sorted({0, 1, depth}):
            hit = None
            for level in range(start, -1, -1):
                value = next((v for _, i, j, v in reversed(prefix) if i == level and j == key), None)
                if value is not None:
                    hit = [level, value]
                    break
            answer[f"{start}.{key}"] = hit
    return answer


class Environment:
    def __init__(self):
        self.version = 0
        self.table, self.cache, self.deps = {}, {}, {}

    def change(self, edit):
        version, level, key, value = edit
        addr = level, key
        self.version = version
        if self.table.get(addr) != value:
            self.table[addr] = value
            for query, deps in self.deps.items():
                if addr in deps:
                    self.cache.pop(query, None)

    def publish(self, version, query, result):
        if self.version == version:
            self.cache[query] = result

    def query(self, level, key):
        query = f"{level}.{key}"
        if query not in self.cache:
            path = self.deps[query] = set()
            result = None
            for index in reversed(range(level + 1)):
                addr = index, key
                path.add(addr)  # Negative lookups are dependencies too.
                value = self.table.get(addr)
                if value is not None:
                    result = [index, value]
                    break
            self.publish(self.version, query, result)


def evaluate(data):
    failures, trace = [], {}
    for s in data["samples"]:
        env = Environment()
        history_trace = trace[s["id"]] = []
        for n, edit in enumerate(s["edits"], 1):
            previous = env.version
            env.change(edit)
            reused = len(env.cache)
            for frame in {0, 1, s["depth"]}:
                for key in range(1, s["width"] + 1):
                    env.query(frame, key)
            clean = rebuild(s["edits"][:n], s["depth"], s["width"])
            actual = env.cache.copy()
            env.publish(previous, "1.1", [-1, "stale"])
            history_trace.append([edit[0], reused, len(clean) - reused])
            for phase, result in (("lookup", actual), ("late", env.cache.copy())):
                if result != clean:
                    failures.append(dict(id=f"{s['id']}/{edit[0]}/{phase}", actual=result, expected=clean))
    return expected_count(data), failures, trace


def expected_count(data):
    return 2 * sum(len(s["edits"]) for s in data["samples"])


def validate_trace(data, trace):
    if not isinstance(trace, dict) or set(trace) != {s["id"] for s in data["samples"]}:
        raise ValueError("wrong history trace")
    for s in data["samples"]:
        rows = trace[s["id"]]
        size = len({0, 1, s["depth"]}) * s["width"]
        if (not isinstance(rows, list) or len(rows) != len(s["edits"])
                or any(not isinstance(r, list) or len(r) != 3
                       or any(type(v) is not int or v < 0 for v in r)
                       or r[0] != edit[0] or sum(r[1:]) != size
                       for r, edit in zip(rows, s["edits"]))):
            raise ValueError("invalid version or work count")


def candidates(data):
    samples = data["samples"]
    for i, s in enumerate(samples):
        if len(samples) > 1:
            yield dict(samples=samples[:i] + samples[i + 1:])
        if len(s["edits"]) > 1:
            for j in range(len(s["edits"])):
                short = dict(s, edits=s["edits"][:j] + s["edits"][j + 1:])
                yield dict(samples=samples[:i] + [short] + samples[i + 1:])
