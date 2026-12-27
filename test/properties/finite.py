"""Reference algebra over tagged singleton values, independent of the Lua checker.

Only the fixed literal powerset is closed under all the operations here. FIN-02 uses
handwritten facts about infinite types. FIN-03 checks pairs of concrete expression
trees without claiming exhaustive coverage of those trees.
"""
import re
from collections.abc import Iterable
from itertools import combinations, product
from random import Random

from .host import run_lua


# Tags avoid both Python's True == 1 == 1.0 and Lua's numeric table-key coercion.
ATOMS = ("nil", "false", "true", "int:1", "float:1.0", "str:")
LEAVES = ATOMS + ("int:0", "int:-1", "float:2.5", "str:1", "str:a")
FALSY = {"false", "nil"}
POWER = "all-subsets-pairs-triples"
WIDE = "wide-pairs-both-orders"
TREES = "nested-unions-both-orders"
PLANS = {"FIN-01": POWER, "FIN-02": WIDE, "FIN-03": TREES}

# left, right, least upper bound, exact meet. These are symbolic types, not
# abbreviations for the finite selection of witnesses in ATOMS.
WIDE_CASES = (
    ("int:1", "Integer", "Integer", "int:1"),
    ("int:0", "Truth", "Truth", "int:0"),
    ("int:-1", "Number", "Number", "int:-1"),
    ("float:1.0", "Integer", "Integer|float:1.0", ""),
    ("float:1.0", "Number", "Number", "float:1.0"),
    ("Integer", "Number", "Number", "Integer"),
    ("Integer", "String", "Integer|String", ""),
    ("str:1", "Number", "Number|str:1", ""),
    ("str:", "String", "String", "str:"),
    ("String", "Truth", "Truth", "String"),
    ("Number", "Truth", "Truth", "Number"),
    ("true", "Truth", "Truth", "true"),
    ("false", "Truth", "Truth|false", ""),
    ("nil", "Truth", "Truth|nil", ""),
    ("Boolean", "Truth", "Truth|false", "true"),
    ("Truth", "Any", "Truth|false|nil", "Truth"),
    ("Integer", "Any", "Truth|false|nil", "Integer"),
    ("nil", "Any", "Truth|false|nil", "nil"),
    ("Boolean", "Any", "Truth|false|nil", "false|true"),
    ("Never", "Any", "Truth|false|nil", ""),
)
BOUNDS = {(a, b): (join, meet) for a, b, join, meet in WIDE_CASES}
BUILTINS = {"Never": (), "Any": ("Truth", "false", "nil"), "Boolean": ("false", "true")}


def fixed() -> dict[str, dict]:
    return {
        "FIN-01": {"plan": POWER, "atoms": list(ATOMS)},
        "FIN-02": {"plan": WIDE, "samples": [
            {"id": f"{a}/{b}", "left": a, "right": b} for a, b in BOUNDS
        ]},
    }


def generate(rng: Random, count: int, depth: int, width: int) -> dict:
    """A list node is a nonempty Union invocation. Preserve order and duplicates."""
    if any(type(value) is not int or not 1 <= value <= limit
           for value, limit in ((count, 120), (depth, 4), (width, 4))):
        raise ValueError("expected 1..120 samples and depth and width in 1..4")

    def union(level):
        return [union(level - 1) if level > 1 and rng.randrange(2) else rng.choice(LEAVES)
                for _ in range(rng.randint(1, width))]

    return {"plan": TREES, "samples": [
        {"id": f"s{i + 1}", "left": union(depth), "right": union(depth)}
        for i in range(count)
    ]}


def _leaves(expr, depth=0):
    if isinstance(expr, str) and expr in LEAVES and depth:
        return frozenset([expr])
    if not isinstance(expr, list) or not 1 <= len(expr) <= 4 or depth >= 4:
        raise ValueError(f"invalid nested union at depth {depth}: {expr!r}")
    return frozenset().union(*(_leaves(child, depth + 1) for child in expr))


def _key(values):
    return "|".join(sorted(values))


def _inputs(case):
    """Return expressions, independent denotations, and stable names for shrinking."""
    plan = case["plan"]
    if plan == POWER:
        atoms = case.get("atoms")
        if (set(case) != {"plan", "atoms"} or not isinstance(atoms, list)
                or not 1 <= len(atoms) <= len(ATOMS) or not all(a in ATOMS for a in atoms)
                or len(set(atoms)) != len(atoms)):
            raise ValueError("expected a nonempty subset of distinct finite tags")
        exprs = [list(subset) for n in range(len(atoms) + 1) for subset in combinations(atoms, n)]
        sets = list(map(frozenset, exprs))
        return exprs, sets, [_key(s) or "Never" for s in sets]

    if plan not in (WIDE, TREES) or set(case) != {"plan", "samples"}:
        raise ValueError("invalid finite operation plan")
    samples = case["samples"]
    if not isinstance(samples, list) or not 1 <= len(samples) <= 120:
        raise ValueError("invalid finite sample count")
    exprs, sets, names = [], [], []
    for sample in samples:
        if not isinstance(sample, dict) or set(sample) != {"id", "left", "right"}:
            raise ValueError("invalid finite sample")
        token = sample["id"]
        if not isinstance(token, str) or not token:
            raise ValueError("invalid sample id")
        a, b = sample["left"], sample["right"]
        if plan == WIDE:
            if not isinstance(a, str) or not isinstance(b, str) or (
                    (a, b) not in BOUNDS or token != f"{a}/{b}"):
                raise ValueError(f"unregistered wide comparison {token!r}")
            sets.extend(frozenset(BUILTINS.get(expr, (expr,))) for expr in (a, b))
        else:
            if not re.fullmatch(r"s(?:[1-9]|[1-9][0-9]|1[01][0-9]|120)", token):
                raise ValueError(f"invalid generated sample id {token!r}")
            sets.extend((_leaves(a), _leaves(b)))
        names.extend((token + "/left", token + "/right"))
        exprs.extend((a, b))
    if len(set(names)) != len(names):
        raise ValueError("duplicate sample id")
    return exprs, sets, names


def validate(code, instance):
    """Validate saved instances, including shrunk subsets with noncontiguous ids."""
    if not isinstance(instance, dict) or code not in PLANS or instance.get("plan") != PLANS[code]:
        raise ValueError(f"{code}: invalid finite operation plan")
    _inputs(instance)


def enumeration(instance):
    """Eligible tuples in the reference domain, independent of the measured tables."""
    n = 2 ** len(instance["atoms"])
    return {"subsets": n, "pairs": n**2, "triples": n**3, "mutualSubtypePairs": n,
            "identityChains": n, "equivalentChains": n, "subtypeChains": 4 ** len(instance["atoms"])}


def expected_count(instance):
    """Number of scalar comparisons for a complete, valid observation."""
    if instance["plan"] != POWER:
        return (2 * 8 + 2 * 9) * len(instance["samples"])
    # Per subset: 8 observed fields and 7 laws. Per pair: 10 fields and 7 laws.
    # Mutual subtyping and the identity/equivalence chains each have n witnesses.
    # For A <= B <= C each tag has 4 membership patterns (000, 001, 011, 111).
    domain = enumeration(instance)
    return ((8 + 7) * domain["subsets"] + (10 + 7) * domain["pairs"] + domain["mutualSubtypePairs"]
            + domain["identityChains"] + domain["equivalentChains"] + domain["subtypeChains"]
            + 4 * domain["triples"])


def _projections(s):
    return dict(members=_key(s), truthy=_key(s - FALSY), falsy=_key(s & FALSY),
                notnil=_key(s - {"nil"}), nilable="nil" in s, empty=not s,
                rebuilt=_key(s), interned=True)


def _relation(a, b, bounds, closed):
    if bounds is None:
        join, meet, subtype = _key(a | b), _key(a & b), a <= b
    else:
        join, meet = bounds
        subtype = meet == _key(a)
    # Object identity is canonical only for this literal/builtin fragment.
    row = dict(identity=a == b, equivalent=a == b, subtype=subtype,
               overlap=bool(meet), join=join, meet=meet, kind="exact" if meet else "empty",
               substitutedJoin=join, substitutedMeet=meet)
    if closed:
        row["closed"] = True
    return row


class _Checks:
    def __init__(self):
        self.count = 0
        self.failures = []

    def compare(self, op, operands, expected, actual):
        self.count += 1
        if type(actual) is not type(expected):
            raise ValueError(f"wrong result type for {op}: {actual!r}")
        if actual != expected:
            self.failures.append({"id": op + "/" + "/".join(operands),
                                  "expected": expected, "actual": actual})

    def row(self, operands, expected, actual):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"malformed finite observation for {operands}: {actual!r}")
        for op, value in expected.items():
            self.compare(op, operands, value, actual[op])


def _laws(check, names, unary, binary):
    """Compose the measured Cayley tables, never the Python set operations.

    Lua verifies every join and meet lands on an actual input object. The
    Python comparison has already checked its members and unique identity.
    Thus u[u[a,b],c] indexes the row for that very object in the same runtime.
    """
    n = len(names)
    labels = [row["members"] for row in unary]
    positions = {key: i for i, key in enumerate(labels)}
    indices = range(n)

    def table(field):
        return [[binary[a * n + b][field] for b in indices] for a in indices]

    same, eq, sub, overlap = map(table, ("identity", "equivalent", "subtype", "overlap"))
    join, meet = ([[positions[key] for key in row] for row in table(op)] for op in ("join", "meet"))
    for a in indices:
        args = (names[a],)
        check("identity-reflexive", args, True, same[a][a])
        check("equivalent-reflexive", args, True, eq[a][a])
        check("subtype-reflexive", args, True, sub[a][a])
        check("union-idempotent", args, labels[a], labels[join[a][a]])
        check("intersection-idempotent", args, labels[a], labels[meet[a][a]])
        yes, no = positions[unary[a]["truthy"]], positions[unary[a]["falsy"]]
        check("branch-cover", args, labels[a], labels[join[yes][no]])
        check("branch-disjoint", args, False, overlap[yes][no])

    for a, b in product(indices, repeat=2):
        args = (names[a], names[b])
        for op, relation in (("identity", same), ("equivalent", eq), ("overlap", overlap)):
            check(op + "-symmetric", args, relation[a][b], relation[b][a])
        for op, operation, dual in (("union", join, meet), ("intersection", meet, join)):
            check(op + "-commutative", args, labels[operation[a][b]], labels[operation[b][a]])
            check(op + "-absorbs", args, labels[a], labels[operation[a][dual[a][b]]])
        if sub[a][b] and sub[b][a]:
            check("subtype-antisymmetric-modulo-equivalence", args, True, eq[a][b])

        for c in indices:
            args3 = (*args, names[c])
            # Count implications only when their premises hold.
            if same[a][b] and same[b][c]:
                check("identity-transitive", args3, True, same[a][c])
            if eq[a][b] and eq[b][c]:
                check("equivalent-transitive", args3, True, eq[a][c])
            if sub[a][b] and sub[b][c]:
                check("subtype-transitive", args3, True, sub[a][c])
            check("union-associative", args3,
                  labels[join[join[a][b]][c]], labels[join[a][join[b][c]]])
            check("intersection-associative", args3,
                  labels[meet[meet[a][b]][c]], labels[meet[a][meet[b][c]]])
            check("union-distributes", args3,
                  labels[join[a][meet[b][c]]], labels[meet[join[a][b]][join[a][c]]])
            check("intersection-distributes", args3,
                  labels[meet[a][join[b][c]]], labels[join[meet[a][b]][meet[a][c]]])


def evaluate(instance: dict) -> tuple[int, list[dict]]:
    exprs, sets, names = _inputs(instance)
    exhaustive = instance["plan"] == POWER
    observed = run_lua("finite.lua", {"expressions": exprs, "exhaustive": exhaustive})
    n = len(exprs)
    if (not isinstance(observed, dict) or observed.keys() != {"unary", "binary"}
            or not all(isinstance(rows, list) for rows in observed.values())
            or len(observed["unary"]) != n or len(observed["binary"]) != (n * n if exhaustive else n)):
        raise ValueError("incomplete finite observation tables")
    checks = _Checks()
    for i, row in enumerate(observed["unary"]):
        checks.row((names[i],), _projections(sets[i]), row)
    for k, row in enumerate(observed["binary"]):
        # Exhaustive rows are row-major. Other rows are adjacent forward/reverse pairs.
        i, j = divmod(k, n) if exhaustive else (k, k ^ 1)
        bounds = None
        if instance["plan"] == WIDE:
            start = k - k % 2
            bounds = BOUNDS[exprs[start], exprs[start + 1]]
        checks.row((names[i], names[j]), _relation(sets[i], sets[j], bounds, exhaustive), row)
    if exhaustive and not checks.failures:
        _laws(checks.compare, names, observed["unary"], observed["binary"])
    return checks.count, checks.failures


def _smaller_tree(expr):
    if isinstance(expr, list):
        for i, child in enumerate(expr):
            if len(expr) > 1:
                yield expr[:i] + expr[i+1:]
            if isinstance(child, list):
                yield child
                for shorter in _smaller_tree(child):
                    yield expr[:i] + [shorter] + expr[i+1:]
                if len(child) == 1 and len(expr) > 1:
                    yield expr[:i] + child + expr[i+1:]


def candidates(instance: dict) -> Iterable[dict]:
    field = "atoms" if instance["plan"] == POWER else "samples"
    items = instance[field]
    if len(items) > 1:
        if len(items) > 3:
            yield {**instance, field: items[:len(items)//2]}
            yield {**instance, field: items[len(items)//2:]}
        for i in range(len(items)):
            yield {**instance, field: items[:i] + items[i+1:]}
    if instance["plan"] == TREES:
        for i, sample in enumerate(items):
            for side in ("left", "right"):
                for smaller in _smaller_tree(sample[side]):
                    changed = {**sample, side: smaller}
                    yield {**instance, field: items[:i] + [changed] + items[i+1:]}
