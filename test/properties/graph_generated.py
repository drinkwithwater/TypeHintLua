"""GRAPH-12. Paired changes on recursive signature graphs; inclusion only."""
from collections import Counter
from copy import deepcopy
import re

from . import graph_signatures as signatures
from .graph_cases import candidates as subsets
from .graph_model import VALUES

evaluate = signatures.evaluate_inclusions
expected_count = signatures.inclusion_count


def walk(graph):
    """Return first-visit order and the zero-based entry into the cycle."""
    seen, i = {}, graph["root"]
    while i not in seen:
        seen[i] = len(seen)
        i = graph["nodes"][i - 1]["edge"]
    return list(seen), seen[i]


def values(graph):
    return [graph["nodes"][i - 1]["value"] for i in walk(graph)[0]]


def permute(graph, order):
    mapping = {old: new for new, old in enumerate(order, 1)}
    nodes = [graph["nodes"][i - 1] for i in order]
    return {"root": mapping[graph["root"]],
            "nodes": [dict(value=n["value"], edge=mapping[n["edge"]]) for n in nodes]}


def limit(shape, depth):
    # A mixed node has two simultaneous obligations on the same successor.
    # Keep the branching case small even with a checker that revisits paths.
    return min(4, 2 ** depth) if shape == "mixed" else 2 ** depth


def generate(rng, count, depth, width):
    samples = []
    for i in range(count):
        shape = signatures.SHAPES[i % len(signatures.SHAPES)]
        size = rng.randint(1, limit(shape, depth))
        left = signatures.cycle(*(rng.choice(tuple(VALUES)) for _ in range(size)),
                                end=rng.randint(1, size))
        right = deepcopy(left)
        # Every fourth block uses only a local renaming. For the others edit
        # one to width payloads without altering which edge closes the cycle.
        if i // len(signatures.SHAPES) % 4 != 0:
            for part in rng.sample(right["nodes"], rng.randint(1, min(width, size))):
                part["value"] = rng.choice([v for v in VALUES if v != part["value"]])
        order = list(range(1, size + 1))
        rng.shuffle(order)
        if size > 1 and order[0] == 1:
            order.reverse()
        samples.append(signatures.pair(f"s{i+1}", shape, left, permute(right, order)))
    return {"plan": "signed-pairs", "sessions": signatures.sessions(), "samples": samples}


def check_bounds(sample, depth, width):
    signatures.validate_sample(sample)
    a, b = sample["left"], sample["right"]
    if len(a["nodes"]) != len(b["nodes"]) or walk(a)[1] != walk(b)[1]:
        raise ValueError("different signature cycle or stem")
    if (len(a["nodes"]) > limit(sample["shape"], depth)
            or sum(x != y for x, y in zip(values(a), values(b), strict=True)) > width):
        raise ValueError("signature sample exceeds declared bounds")


def validate(code, data):
    if (code != "GRAPH-12" or not isinstance(data, dict) or set(data) != {"plan", "sessions", "samples"}
            or data["plan"] != "signed-pairs" or data["sessions"] != signatures.sessions()
            or not isinstance(data["samples"], list) or not 1 <= len(data["samples"]) <= 120):
        raise ValueError("invalid generated signature plan or history")
    previous = 0
    for sample in data["samples"]:
        check_bounds(sample, 4, 4)
        if not re.fullmatch("s[1-9][0-9]{0,2}", sample["id"]):
            raise ValueError("invalid signature ID")
        i = int(sample["id"][1:])
        if not previous < i <= 120:
            raise ValueError("missing or unordered signature sample")
        previous = i


def reference_report(data):
    result = signatures.reference_report(data)
    result["origin"] = "生成签名的回边、两向包含和首次查询顺序"
    proofs = result["proofs"]
    result["shapes"] = dict(Counter(s["shape"] for s in data["samples"]))
    result["renamings"] = sum(values(s["left"]) == values(s["right"]) for s in data["samples"])
    result["failedDirections"] = sum(not p[d]["holds"] for p in proofs.values() for d in ("lr", "rl"))
    return result


def invariant(sample):
    proof = signatures.analyze(sample)
    return (sample["shape"], proof["lr"], proof["rl"],
            *(len(sample[k]["nodes"]) - walk(sample[k])[1] for k in ("left", "right")),
            *(sample[k]["root"] == 1 for k in ("left", "right")))


def candidates(data):
    if len(data["samples"]) > 1:
        yield from subsets(data)
        return
    original, = data["samples"]
    # Remove matching prefix nodes, retaining the exact cycle and both
    # directed paths, including every parameter reversal to a conflict.
    if walk(original["left"])[1]:
        sample = deepcopy(original)
        for side in ("left", "right"):
            graph = sample[side]
            old = graph["root"]
            graph["root"] = graph["nodes"][old - 1]["edge"]
            sample[side] = permute(graph, [k for k in range(1, len(graph["nodes"]) + 1) if k != old])
        if invariant(sample) == invariant(original):
            yield dict(data, samples=[sample])
