"""Independent denotation of small unions of products, including homogeneous tails.

The tags form a partition for this grammar only. No Lua query is an oracle.
None means no witness. A zero-length witness must survive every conversion.
"""
from itertools import product

TAGS = ("Nil", "False", "True", "Integer", "Float", "String")
SLOTS = {tag: {tag} for tag in TAGS}
SLOTS.update(Boolean={"False", "True"}, Number={"Integer", "Float"}, Never=set())


def atoms(slot):
    if isinstance(slot, str):
        return SLOTS[slot]
    return set().union(*(atoms(name) for name in slot))


def labels(slot):
    values = atoms(slot)
    return [name for name in TAGS if name in values]


def branch(*items, tail=None):
    result = {"items": list(items)}
    if tail is not None:
        result["tail"] = tail
    return result


def columns(row, n):
    """None for a forbidden length. The empty list is a valid product."""
    prefix = row["items"]
    if n < len(prefix) or (n > len(prefix) and "tail" not in row):
        return None
    return prefix + [row.get("tail")] * (n - len(prefix))


def accepts(rows, values):
    for row in rows:
        slots = columns(row, len(values))
        if slots is not None and all(v in atoms(s) for v, s in zip(values, slots, strict=True)):
            return True
    return False


def window(rows, maximum):
    return {seq for row in rows for n in range(len(row["items"]), maximum + 1)
            if (slots := columns(row, n)) is not None
            for seq in product(*(labels(s) for s in slots))}


def intersect(left, right):
    """Distribute over alternatives and retain exact products for this grammar."""
    result = []
    for a, b in product(left, right):
        n = max(len(a["items"]), len(b["items"]))
        x, y = columns(a, n), columns(b, n)
        if x is None or y is None:
            continue
        slots = [sorted(atoms(s) & atoms(t)) for s, t in zip(x, y, strict=True)]
        if all(slots):
            tail = atoms(a.get("tail", "Never")) & atoms(b.get("tail", "Never"))
            result.append(branch(*slots, tail=sorted(tail) or None))
    return result


def difference(source, target):
    """Return a concrete sequence in source \\ target, or None.

    After M positions every remaining target must accept the whole suffix
    through a repeat. Kill each candidate with one missing tag. If there
    are no repeating candidates, one more tag rules out all fixed rows.
    """
    m = max((len(row["items"]) for row in source + target), default=0)
    for row in source:
        for n in range(len(row["items"]), m + 1):
            slots = columns(row, n)
            if slots is None:
                break
            for seq in product(*(labels(s) for s in slots)):
                if not accepts(target, seq):
                    return seq
                tail = labels(row.get("tail", "Never"))
                if n != m or not tail:
                    continue
                suffix = []
                for other in target:
                    if "tail" in other and accepts([other], seq):
                        missing = [t for t in tail if t not in atoms(other["tail"])]
                        if not missing:
                            break
                        suffix.append(missing[0])
                else:
                    return seq + tuple(suffix or tail[:1])
    return None


def param_domain(slots):
    """Legal supplied argument sequences, including permitted omissions."""
    rows = [branch(*slots)]
    while slots and "Nil" in atoms(slots[-1]):
        slots = slots[:-1]
        rows.append(branch(*slots))
    return rows


def snapshot(rows, params):
    """Expected observable normal form, without field IDs or creation order."""
    def describe(row):
        tail = row.get("tail")
        return {"items": [labels(slot) for slot in row["items"]],
                "tail": labels(tail) if tail else False,
                "next": labels([tail, "Nil"]) if tail else ["Nil"]}
    return {"branches": [describe(row) for row in rows], "params": [labels(s) for s in params]}


def expected(sample, direction):
    a, b = ("left", "right") if direction == "lr" else ("right", "left")
    left = param_domain(sample.get(a + "Params", []))
    right = param_domain(sample.get(b + "Params", []))
    returned = difference(sample[b], sample[a]) is None
    return {"ret": returned, "params": difference(right, left) is None,
            "fn": returned and difference(left, right) is None}


def universe(tags=TAGS[:4], maximum=2):
    return [seq for n in range(maximum + 1) for seq in product(tags, repeat=n)]


def laws(family):
    """Cross-check product construction and the order on a finite family."""
    if not family or any("tail" in r for rows in family for r in rows):
        raise ValueError("expected a nonempty family of fixed products")
    bound = max((len(r["items"]) for rows in family for r in rows), default=0)
    values = [window(rows, bound) for rows in family]
    ids = range(len(family))
    union, meet, sub = {}, {}, {}
    for i, j in product(ids, repeat=2):
        a, b = family[i], family[j]
        union[i, j] = window(a + b, bound)
        meet[i, j] = window(intersect(a, b), bound)
        sub[i, j] = difference(a, b) is None
        if (union[i, j] != values[i] | values[j] or meet[i, j] != values[i] & values[j]
                or sub[i, j] != (values[i] <= values[j])):
            raise ValueError(f"reference pair {i}, {j} disagrees with its members")
    chains = equal = triples = 0
    for i, j, k in product(ids, repeat=3):
        x, y, z = values[i], values[j], values[k]
        triples += 1
        if sub[i, j] and sub[j, k]:
            chains += 1
            if not sub[i, k]:
                raise ValueError(f"non-transitive tuple inclusion {i}, {j}, {k}")
        if sub[i, j] and sub[j, i]:
            equal += 1
            if x != y or sub[i, k] != sub[j, k] or meet[i, k] != meet[j, k]:
                raise ValueError(f"incorrect equivalent replacement {i}, {j}, {k}")
        if (union[i, i] != x or meet[i, i] != x
                or union[i, j] != union[j, i] or meet[i, j] != meet[j, i]
                or x | meet[i, j] != x or x & union[i, j] != x
                or union[i, j] | z != x | union[j, k] or meet[i, j] & z != x & meet[j, k]
                or x & union[j, k] != meet[i, j] | meet[i, k]
                or x | meet[j, k] != union[i, j] & union[i, k]
                or sub[i, k] and sub[j, k] and not union[i, j] <= z
                or sub[k, i] and sub[k, j] and not z <= meet[i, j]):
            raise ValueError(f"reference tuple law failed for {i}, {j}, {k}")
    return {"products": len(family), "triples": triples, "chains": chains, "replacementTriples": equal}
