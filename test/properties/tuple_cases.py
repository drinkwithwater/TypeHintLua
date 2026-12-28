"""Closed, data-only tuple fixtures, generation bounds and shrink candidates."""
from copy import deepcopy
import re

from .tuple_model import branch as row, universe

N, F, T, I, B, S, R = "Nil", "False", "True", "Integer", "Boolean", "String", "Number"
TYPES = (N, F, T, I, B, S, R)
PLANS = dict(zip(("TUP-%02d" % n for n in range(1, 7)),
                 ("members", "inclusion", "branches", "tails", "adjust", "signatures")))
SESSIONS = [
    {"create": ["left", "right"], "query": ["lr", "rl", "lr", "rl"]},
    {"create": ["right", "left"], "query": ["rl", "lr", "rl", "lr"]},
]


def pair(name, left, right, **params):
    return {"id": name, "left": left, "right": right, **params}


def fixed():
    tagged = [row(T, I), row(F, S)]
    return {
        "TUP-01": {"plan": "members", "values": [list(v) for v in universe()]},
        "TUP-02": {"plan": "inclusion", "samples": [
            pair("absent", [row()], [row(N)]),
            pair("nullable", [row(I, [N, S])], [row(I)]),
            pair("explicit", [row(I, [N, S])], [row(I, N)]),
            pair("extra", [row(I)], [row(I, N)]),
            pair("split", [row(B)], [row(T), row(F)]),
            pair("covariant", [row(R)], [row(I)], leftParams=[I], rightParams=[R]),
            pair("omission", [row()], [row()], leftParams=[I, [N, S]], rightParams=[I]),
            pair("numeric", [row(I, R)], [row(R, I)]),
        ]},
        "TUP-03": {"plan": "branches", "samples": [
            pair("length", [row(I), row(I, S)], [row(I, N)]),
            pair("reorder", tagged, tagged[::-1]),
            pair("mixed", tagged, [row(B, [I, S])]),
            pair("cross", tagged, [row(T, S), row(F, I)]),
            pair("zero", [row(), row(N)], [row(N)]),
            pair("duplicate", [row(T), row(T)], [row(T)]),
            pair("absorbed", [row(B), row(T)], [row(B)]),
            pair("partial", [row([N, T], I), row(B, S)], [row(T, S)]),
            pair("merge", [row(I, S), row(I, B)], [row(I, [S, B])]),
            pair("third", [row(I, S, T), row(I, S, F)], [row(I, S, B)]),
        ]},
        "TUP-04": {"plan": "tails", "samples": [
            pair("short", [row(I, tail=S)], [row()]),
            pair("minimum", [row(I, tail=S)], [row(I)]),
            pair("many", [row(I, tail=S)], [row(I, S, S)]),
            pair("hole", [row(I, tail=S)], [row(I, N, S)]),
            pair("nullable", [row(I, tail=S)], [row(I, tail=[N, S])]),
            pair("only-empty", [row(tail=I)], [row(tail=S)]),
            pair("prefix", [row(I, tail=S)], [row(I, S, tail=S)]),
            pair("only-prefix", [row(I, tail=T)], [row(I, tail=F)]),
            pair("mixed", [row(tail=T), row(tail=F)], [row(tail=B)]),
            pair("tagged", [row(T, tail=I), row(F, tail=S)], [row(T, I, S)]),
        ]},
        "TUP-05": {"plan": "adjust", "values": [
            [], [N], [I], [I, S], [I, N], [T, I], [F, S], [I, N, S], ["Float"], [S, N, N],
        ]},
    }


def generate(rng, count, depth, width):
    # A comparable pair, a tagged alternative, a swapped association, then
    # an arbitrary product. Vary prefix length and tail on single branches.
    # Ambiguous first keys and collective coverage have separate fixed probes.
    samples = []
    for i in range(1, count + 1):
        def slots():
            return [rng.choice(TYPES) for _ in range(rng.randrange(depth + 1))]

        def widen(values):
            return [{I: R, F: B, T: B}.get(v, v) for v in values]

        args = slots()
        tag_count = rng.randint(2, min(width, 4)) if width > 1 and i % 4 in (2, 3) else 0
        tags = rng.sample([T, F, I, S], tag_count) if tag_count else [None]
        left, right = [], []
        for tag in tags:
            prefix = [] if tag is None else [tag]
            values = slots()[:depth - len(prefix)]
            tail = rng.choice(TYPES) if rng.getrandbits(1) else None
            other = [rng.choice(TYPES) for _ in values] if i % 4 == 0 else widen(values)
            left.append(row(*prefix, *values, tail=tail))
            right.append(row(*prefix, *other, tail=tail))
        if i % 4 == 3 and tag_count:
            right[0]["items"][0], right[1]["items"][0] = tags[1], tags[0]
        params = widen(args)
        if i % 8 == 4:
            prefix = left[0]["items"][:depth - 1]
            left[0] = row(*prefix, tail=S)
            right[0] = row(*prefix, S)
        elif i % 8 == 0:
            prefix = left[0]["items"]
            left[0] = row(*prefix, tail=T)
            right[0] = row(*prefix, tail=B)
            params = args[:depth - 1] + [S]
            args = args[:depth - 1]
        samples.append(pair(f"s{i}", left, right[::-1], leftParams=params, rightParams=args))
    return {"plan": "signatures", "samples": samples}


def valid_width(sample, depth, width):
    return all(len(sample[side]) <= width and len(sample.get(side + "Params", [])) <= depth
               and all(len(r["items"]) <= depth for r in sample[side]) for side in ("left", "right"))


def validate(code, data):
    if not isinstance(data, dict) or data.get("plan") != PLANS[code]:
        raise ValueError(f"{code}: wrong tuple plan")
    if code in ("TUP-01", "TUP-05"):
        values = data.get("values")
        # Only allow the literal vectors of the corresponding trusted fixture.
        if (set(data) != {"plan", "values"} or not isinstance(values, list) or not values
                or values != [v for v in fixed()[code]["values"] if v in values]):
            raise ValueError(f"{code}: missing or invalid tuple sequence")
        return
    samples = data.get("samples")
    if (set(data) != {"plan", "samples"} or not isinstance(samples, list)
            or not 1 <= len(samples) <= 120 or any(not isinstance(s, dict) for s in samples)):
        raise ValueError(f"{code}: expected tuple samples")
    if code != "TUP-06":
        original = fixed()[code]["samples"]
        if samples != [s for s in original if s in samples]:
            raise ValueError(f"{code}: invalid tuple control group")
        return

    def vector(value):
        return isinstance(value, list) and all(tag in TYPES for tag in value)

    def valid_row(r):
        return (isinstance(r, dict) and r.keys() <= {"items", "tail"}
                and vector(r.get("items")) and ("tail" not in r or r["tail"] in TYPES))

    ids = []
    for s in samples:
        if (set(s) != {"id", "left", "right", "leftParams", "rightParams"}
                or not isinstance(s["id"], str) or not re.fullmatch(r"s[1-9][0-9]{0,2}", s["id"])
                or not all(isinstance(s[k], list) and s[k] and all(map(valid_row, s[k]))
                           and vector(s[k + "Params"]) for k in ("left", "right"))
                or not valid_width(s, 4, 4)):
            raise ValueError(f"{code}: invalid tuple sample or bounds")
        ids.append(int(s["id"][1:]))
    if ids != sorted(set(ids)) or max(ids) > 120:
        raise ValueError(f"{code}: invalid sample IDs")


def candidates(data):
    field = "samples" if "samples" in data else "values"
    rows = data[field]
    if len(rows) > 1:
        # Bisect first, so isolating the final sample does not cost 120 trials.
        for half in (rows[:len(rows)//2], rows[len(rows)//2:]):
            yield {**data, field: half}
        for i in range(len(rows)):
            yield {**data, field: rows[:i] + rows[i+1:]}
    if data["plan"] != "signatures" or len(rows) != 1:
        return
    sample = rows[0]
    for side in ("left", "right"):
        if sample[side + "Params"]:
            new = deepcopy(data)
            new["samples"][0][side + "Params"].pop()
            yield new
        for j, r in enumerate(sample[side]):
            if len(sample[side]) > 1:
                new = deepcopy(data)
                new["samples"][0][side].pop(j)
                yield new
            if "tail" in r:
                new = deepcopy(data)
                del new["samples"][0][side][j]["tail"]
                yield new
            for k, slot in enumerate(r["items"]):
                new = deepcopy(data)
                new["samples"][0][side][j]["items"].pop(k)
                yield new
                if len(slot) > len(N):
                    new = deepcopy(data)
                    new["samples"][0][side][j]["items"][k] = N
                    yield new
