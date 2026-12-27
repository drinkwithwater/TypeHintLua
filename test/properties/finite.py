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
POWER_V1 = "all-subsets-pairs-triples"
POWER = "all-subsets-pairs-triples-v2"
POWER_PLANS = (POWER_V1, POWER)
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
    if plan in POWER_PLANS:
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
    allowed = POWER_PLANS if code == "FIN-01" else (PLANS.get(code),)
    if not isinstance(instance, dict) or code not in PLANS or instance.get("plan") not in allowed:
        raise ValueError(f"{code}: invalid finite operation plan")
    _inputs(instance)


def enumeration(instance):
    """Eligible tuples in the reference domain, independent of the measured tables."""
    k = len(instance["atoms"])
    n = 2**k
    domain = {"subsets": n, "pairs": n**2, "triples": n**3, "mutualSubtypePairs": n,
              "identityChains": n, "equivalentChains": n, "subtypeChains": 4**k}
    if instance["plan"] == POWER:
        # A subset pair and a disjoint pair each allow three patterns per tag.
        # For A,B <= C there are four choices when C contains the tag and
        # only one otherwise. The dual C <= A,B has the same number of triples.
        domain.update(subtypePairs=3**k, properSubtypePairs=3**k - n,
                      inhabitedProperSubtypePairs=3**k - 2 * n + 1,
                      commonUpperTriples=5**k, commonLowerTriples=5**k,
                      inhabitedWitnessPairs=n**2 - 3**k,
                      neverCounterexamplePairs=3**k - 2 * n + 1,
                      overlapUnionRows=n**2)
    return domain


def _base_count(instance):
    n = 2 ** len(instance["atoms"])
    return (9 if instance["plan"] == POWER else 8) * n + 10 * n**2


def expected_count(instance):
    """Number of assertions for a complete table, counting each grouped row once."""
    if instance["plan"] not in POWER_PLANS:
        return (2 * 8 + 2 * 9) * len(instance["samples"])
    # Mutual subtyping and the identity/equivalence chains each have n witnesses.
    # For A <= B <= C each tag has 4 membership patterns (000, 001, 011, 111).
    domain = enumeration(instance)
    original = (_base_count(instance) + 7 * domain["subsets"] + 7 * domain["pairs"]
                + domain["mutualSubtypePairs"] + domain["identityChains"]
                + domain["equivalentChains"] + domain["subtypeChains"] + 4 * domain["triples"])
    if instance["plan"] == POWER_V1:
        return original
    return (original + 8 * domain["subsets"] + 7 * domain["pairs"] + domain["overlapUnionRows"]
            + 2 * domain["subtypePairs"] + 2 * domain["properSubtypePairs"]
            + domain["inhabitedProperSubtypePairs"] + domain["commonUpperTriples"]
            + domain["commonLowerTriples"] + domain["inhabitedWitnessPairs"]
            + domain["neverCounterexamplePairs"])


def _projections(s, cross):
    row = dict(members=_key(s), truthy=_key(s - FALSY), falsy=_key(s & FALSY),
               notnil=_key(s - {"nil"}), nilable="nil" in s, empty=not s,
               rebuilt=_key(s), interned=True)
    if cross:
        row["projectionsClosed"] = True
    return row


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


def can_block(instance, count, failures):
    """Only a failure in a complete base table can block composition."""
    if (instance["plan"] not in POWER_PLANS or not failures
            or type(count) is not int or count != _base_count(instance)):
        return False
    _, sets, names = _inputs(instance)
    by_name = dict(zip(names, sets))
    for failure in failures:
        op, *keys = failure["id"].split("/")
        if not all(key in by_name for key in keys):
            return False
        if len(keys) == 1:
            row = _projections(by_name[keys[0]], instance["plan"] == POWER)
        elif len(keys) == 2:
            row = _relation(by_name[keys[0]], by_name[keys[1]], None, True)
        else:
            return False
        if (op not in row or type(row[op]) is not type(failure["expected"])
                or type(row[op]) is not type(failure["actual"])
                or row[op] != failure["expected"] or row[op] == failure["actual"]):
            return False
    return True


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


class _Tables:
    """Index measured results only after checking closure on the actual Lua objects."""
    def __init__(self, unary, binary):
        self.labels = [row["members"] for row in unary]
        positions = {key: i for i, key in enumerate(self.labels)}
        n = len(unary)
        self.empty = [row["empty"] for row in unary]
        self.projections = {op: [positions[row[op]] for row in unary]
                            for op in ("truthy", "falsy", "notnil")}

        def table(field):
            return [[binary[a * n + b][field] for b in range(n)] for a in range(n)]

        self.identity = table("identity")
        self.eq = table("equivalent")
        self.sub = table("subtype")
        self.overlap = table("overlap")
        self.kind = table("kind")
        self.join = [[positions[key] for key in row] for row in table("join")]
        self.meet = [[positions[key] for key in row] for row in table("meet")]


def _laws(check, names, reference, t, *, cross):
    """Use the reference sets for premises only. Compose real measured operations."""
    indices = range(len(names))
    le = [[a <= b for b in reference] for a in reference]
    labels, same, eq, sub = t.labels, t.identity, t.eq, t.sub
    overlap, join, meet = t.overlap, t.join, t.meet
    for a in indices:
        args = (names[a],)
        check("identity-reflexive", args, True, same[a][a])
        check("equivalent-reflexive", args, True, eq[a][a])
        check("subtype-reflexive", args, True, sub[a][a])
        check("union-idempotent", args, labels[a], labels[join[a][a]])
        check("intersection-idempotent", args, labels[a], labels[meet[a][a]])
        yes, no = t.projections["truthy"][a], t.projections["falsy"][a]
        check("branch-cover", args, labels[a], labels[join[yes][no]])
        check("branch-disjoint", args, False, overlap[yes][no])

    for a, b in product(indices, repeat=2):
        args = (names[a], names[b])
        for op, relation in (("identity", same), ("equivalent", eq), ("overlap", overlap)):
            check(op + "-symmetric", args, relation[a][b], relation[b][a])
        for op, operation, dual in (("union", join, meet), ("intersection", meet, join)):
            check(op + "-commutative", args, labels[operation[a][b]], labels[operation[b][a]])
            check(op + "-absorbs", args, labels[a], labels[operation[a][dual[a][b]]])
        if le[a][b] and le[b][a]:
            check("subtype-antisymmetric-modulo-equivalence", args, True, eq[a][b])

        for c in indices:
            args3 = (*args, names[c])
            # One interned object per subset in this fragment only. An omitted
            # edge in a measured relation must not remove a test obligation.
            if a == b == c:
                check("identity-transitive", args3, True, same[a][c])
            if reference[a] == reference[b] == reference[c]:
                check("equivalent-transitive", args3, True, eq[a][c])
            if le[a][b] and le[b][c]:
                check("subtype-transitive", args3, True, sub[a][c])
            check("union-associative", args3,
                  labels[join[join[a][b]][c]], labels[join[a][join[b][c]]])
            check("intersection-associative", args3,
                  labels[meet[meet[a][b]][c]], labels[meet[a][meet[b][c]]])
            check("union-distributes", args3,
                  labels[join[a][meet[b][c]]], labels[meet[join[a][b]][join[a][c]]])
            check("intersection-distributes", args3,
                  labels[meet[a][join[b][c]]], labels[join[meet[a][b]][meet[a][c]]])
    if cross:
        _cross_laws(check, names, reference, le, t)


def _cross_laws(check, names, reference, le, t):
    indices = range(len(names))
    index = {s: i for i, s in enumerate(reference)}
    bottom = index[frozenset()]
    # In a shrunk domain without nil, the part that can be nil is empty.
    nil = index.get(frozenset({"nil"}), bottom)
    join, meet, sub, overlap = t.join, t.meet, t.sub, t.overlap
    for a in indices:
        for op, projection in t.projections.items():
            p = projection[a]
            check(op + "-subtype", (names[a],), True, sub[p][a])
            check(op + "-idempotent", (names[a],), True, t.eq[projection[p]][p])
        rest, removed = t.projections["notnil"][a], meet[a][nil]
        check("notnil-cover", (names[a],), True, t.eq[join[rest][removed]][a])
        check("notnil-disjoint", (names[a],), False, overlap[rest][removed])

    # A row comparison is one assertion over all applicable C. Preserve the
    # first violating C in the counterexample instead of emitting duplicate rows.
    def row(op, args, violations):
        first = next(violations, None)
        check(op, args, [], [] if first is None else [names[first]])

    for a, b in product(indices, repeat=2):
        args = (names[a], names[b])
        u, i = join[a][b], meet[a][b]
        check("union-upper-bound", args, True, sub[a][u] and sub[b][u])
        check("intersection-lower-bound", args, True, sub[i][a] and sub[i][b])
        check("intersection-empty-payload", args, t.kind[a][b] == "empty", t.empty[i])
        check("overlap-nonempty", args, not t.empty[i], overlap[a][b])
        for op, projection in t.projections.items():
            check(op + "-union", args, True, t.eq[projection[u]][join[projection[a]][projection[b]]])
        row("overlap-union", args, (c for c in indices
                                    if overlap[u][c] != (overlap[a][c] or overlap[b][c])))

        if le[a][b]:
            check("subtype-union", args, True, t.eq[u][b])
            check("subtype-intersection", args, True, t.eq[i][a])
        if le[a][b] and a != b:
            row("union-monotone", args, (c for c in indices if not sub[join[a][c]][join[b][c]]))
            row("intersection-monotone", args, (c for c in indices if not sub[meet[a][c]][meet[b][c]]))
            if reference[a]:
                row("overlap-monotone", args, (c for c in indices
                                               if reference[a] & reference[c] and not overlap[b][c]))

        # Select one inhabited singleton from the independent model, never the
        # measured meet. Never is a lower bound too, but cannot witness a value.
        common = reference[a] & reference[b]
        if common:
            witness = index[frozenset({min(common)})]
            check("inhabited-lower-bound", (*args, names[witness]), True,
                  not t.empty[witness] and sub[witness][a] and sub[witness][b] and overlap[a][b])
        elif reference[a] and reference[b]:
            check("never-not-a-witness", args, True,
                  t.empty[bottom] and sub[bottom][a] and sub[bottom][b] and not overlap[a][b])

        for c in indices:
            if le[a][c] and le[b][c]:
                check("union-least", (*args, names[c]), True, sub[u][c])
            if le[c][a] and le[c][b]:
                check("intersection-greatest", (*args, names[c]), True, sub[c][i])


def evaluate(instance: dict) -> tuple[int, list[dict]]:
    exprs, sets, names = _inputs(instance)
    exhaustive = instance["plan"] in POWER_PLANS
    cross = instance["plan"] == POWER
    observed = run_lua("finite.lua", {"expressions": exprs, "exhaustive": exhaustive, "cross": cross})
    n = len(exprs)
    if (not isinstance(observed, dict) or observed.keys() != {"unary", "binary"}
            or not all(isinstance(rows, list) for rows in observed.values())
            or len(observed["unary"]) != n or len(observed["binary"]) != (n * n if exhaustive else n)):
        raise ValueError("incomplete finite observation tables")
    checks = _Checks()
    for i, row in enumerate(observed["unary"]):
        checks.row((names[i],), _projections(sets[i], cross), row)
    for k, row in enumerate(observed["binary"]):
        # Exhaustive rows are row-major. Other rows are adjacent forward/reverse pairs.
        i, j = divmod(k, n) if exhaustive else (k, k ^ 1)
        bounds = None
        if instance["plan"] == WIDE:
            start = k - k % 2
            bounds = BOUNDS[exprs[start], exprs[start + 1]]
        checks.row((names[i], names[j]), _relation(sets[i], sets[j], bounds, exhaustive), row)
    if exhaustive and not checks.failures:
        _laws(checks.compare, names, sets, _Tables(observed["unary"], observed["binary"]), cross=cross)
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
    field = "atoms" if instance["plan"] in POWER_PLANS else "samples"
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
