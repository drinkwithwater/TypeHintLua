"""Independent obligations on finite, rooted record graphs, using 1-based local IDs.

A record has a required value, a required or nilable next, and optionally a
required fork. Records in each graph have one kind. No hint code runs here.
"""
from collections import deque
from itertools import product

VALUES = {"Integer": {1}, "Number": {1, 1.5}, "String": {"x"}}
EDGES = ("next", "fork")


def instant_cycle(dependencies):
    """Strip declarations whose immediate dependencies have all been built."""
    pending = {name: set(refs) for name, refs in dependencies.items()}
    if any(refs - pending.keys() for refs in pending.values()):
        raise ValueError("unknown name in declaration graph")
    while pending:
        ready = {name for name, refs in pending.items() if not refs}
        if not ready:
            return True
        pending = {name: refs - ready for name, refs in pending.items() if name not in ready}
    return False


def node(graph, key):
    return graph["nodes"][key - 1]


def validate(graph, limit=32, forks=32):
    if (not isinstance(graph, dict) or set(graph) != {"root", "nodes", "kind"}
            or graph["kind"] not in ("Struct", "Interface")
            or not isinstance(graph["nodes"], list) or not 1 <= len(graph["nodes"]) <= limit):
        raise ValueError("invalid record graph or node bounds")

    def ref(index):
        return type(index) is int and 1 <= index <= len(graph["nodes"])

    if not ref(graph["root"]):
        raise ValueError("bad graph root")
    for item in graph["nodes"]:
        if (not isinstance(item, dict) or item.keys() - {"value", "next", "optional", "fork"}
                or not isinstance(item.get("value"), str) or item["value"] not in VALUES
                or type(item.get("optional")) is not bool or not ref(item.get("next"))
                or "fork" in item and not ref(item["fork"])):
            raise ValueError("invalid field or dangling graph edge")
    if sum("fork" in item for item in graph["nodes"]) > forks:
        raise ValueError("graph exceeds edge bounds")
    if len(reachable(graph)) != len(graph["nodes"]):
        raise ValueError("unreachable graph node")


def reachable(graph):
    seen, stack = set(), [graph["root"]]
    while stack:
        key = stack.pop()
        if key not in seen:
            seen.add(key)
            current = node(graph, key)
            stack.extend(current[edge] for edge in EDGES if edge in current)
    return seen


def renumber(graph, order):
    """Copy a reachable subgraph, including back edges, in the specified order."""
    mapping = {key: i for i, key in enumerate(order, 1)}
    nodes = [{field: mapping[v] if field in EDGES else v
              for field, v in node(graph, key).items()} for key in mapping]
    return dict(graph, nodes=nodes, root=mapping[graph["root"]])


def subtype(source, target):
    """Greatest simulation by synchronous elimination, not a recursion guard.

    All rows in this grammar are inhabited. For a writable target both
    contracts must be writable and permit the same reads and writes.
    """
    root = (source["root"], target["root"])
    active = set(product(range(1, len(source["nodes"]) + 1), range(1, len(target["nodes"]) + 1)))
    size = len(active)
    mutable = target["kind"] == "Struct"
    failures = {}

    def violation(a, b):
        if mutable and source["kind"] != "Struct":
            return ("write",)
        x, y = VALUES[a["value"]], VALUES[b["value"]]
        if not x <= y or mutable and x != y:
            return ("value",)
        if (a["optional"] and not b["optional"]
                or mutable and a["optional"] != b["optional"]):
            return ("next", "nil")
        if mutable and ("fork" in a) != ("fork" in b):
            return ("fork",)
        for field in EDGES:
            if field not in b:
                continue
            if field not in a:
                return (field,)
            successor = (a[field], b[field])
            if successor not in active:
                return (field,) + failures[successor]
        return None

    rounds = 0
    while active:
        removed = {}
        for pair in active:
            reason = violation(node(source, pair[0]), node(target, pair[1]))
            if reason:
                removed[pair] = reason
        if not removed:
            break
        failures.update(removed)
        active.difference_update(removed)
        rounds += 1
    return {"holds": root in active, "path": list(failures.get(root, ())),
            "rounds": rounds, "pairs": size, "remaining": len(active)}


def member(graph, values):
    """Check a concrete table graph. No claim about write permission follows."""
    visited = set()
    todo = [(graph["root"], 1)]
    while todo:
        key, ref = todo.pop()
        if type(ref) is not int or not 1 <= ref <= len(values):
            return False
        if (key, ref) in visited:
            continue
        visited.add((key, ref))
        spec, obj = node(graph, key), values[ref - 1]
        if not isinstance(obj, dict):
            return False
        value = obj.get("value")
        representative = {str: "x", int: 1, float: 1.5}.get(type(value))
        if representative not in VALUES[spec["value"]]:
            return False
        for field in EDGES:
            if field in spec:
                if field == "next" and spec["optional"] and field not in obj:
                    continue
                todo.append((spec[field], obj.get(field)))
    return True


def common(left, right):
    """Satisfy both read contracts at once, giving each dependency pair a table.

    The next field can be omitted exactly when every constraint permits it.
    A fork required by just one side still has to exist, even beyond a cycle.
    """
    root = (left["root"], right["root"])
    ids = {root: 1}
    queue = deque([(root, [])])
    tables = []
    while queue:
        (i, j), path = queue.popleft()
        x, y = (node(g, k) if k else {} for g, k in ((left, i), (right, j)))
        allowed = [VALUES[r["value"]] for r in (x, y) if r]
        choices = set.intersection(*allowed)
        if not choices:
            return {"witness": None, "conflict": path + ["value"]}
        current = {"value": min(choices)}
        tables.append(current)
        for field in EDGES:
            if field == "next" and all(r.get("optional", True) for r in (x, y)):
                continue
            child = (x.get(field), y.get(field))
            if child == (None, None):
                continue
            if child not in ids:
                ids[child] = len(ids) + 1
                queue.append((child, path + [field]))
            current[field] = ids[child]
    if not all(member(graph, tables) for graph in (left, right)):
        raise ValueError("invalid common table witness")
    return {"witness": tables, "conflict": []}


def analyze(sample):
    left, right = sample["left"], sample["right"]
    # 'lr' denotes target left accepting source right in the Lua API.
    lr, rl = subtype(right, left), subtype(left, right)
    readable = common(left, right)
    if lr["holds"] or rl["holds"]:
        if readable["witness"] is None:
            raise ValueError("inhabited subtype without a common read witness")
        relation = "=" if lr["holds"] == rl["holds"] else ">" if lr["holds"] else "<"
    elif readable["witness"] is None:
        relation = "~"
    elif left["kind"] == right["kind"] == "Interface":
        relation = "&"
    elif (left["kind"] == right["kind"] == "Struct"
          and all("fork" not in item for item in left["nodes"] + right["nodes"])):
        # This domain has fixed writable keys and invariant slot contracts.
        # A shared instantaneous table does not grant incompatible writes.
        relation = "~"
    else:
        raise ValueError("incomparable mixed capabilities outside the graph oracle")
    return {"lr": lr, "rl": rl, "relation": relation, "read": readable}


def fingerprint(sample):
    """Keep the root cycle, exits, directions and the same conflict paths."""
    result = analyze(sample)

    def topology(graph):
        seen, key = {}, graph["root"]
        while key not in seen:
            seen[key] = len(seen)
            key = node(graph, key)["next"]
        cycle = list(seen)[seen[key]:]
        return (graph["root"] == key, tuple(node(graph, k)["optional"] for k in cycle),
                any("fork" in item for item in graph["nodes"]))

    return (result["relation"], result["lr"]["path"], result["rl"]["path"],
            result["read"]["conflict"], topology(sample["left"]), topology(sample["right"]))


def laws(family):
    """Premises for equal substitution and transitivity come only from the model."""
    ids = range(len(family))
    graphs = [g["graph"] for g in family]
    sub = {(i, j) for i, j in product(ids, repeat=2) if subtype(graphs[i], graphs[j])["holds"]}
    eq = {(i, j) for i, j in sub if (j, i) in sub}
    if not graphs or any((i, i) not in eq for i in ids):
        raise ValueError("missing reflexivity or empty graph family")
    chains = substitutions = 0
    for i, j, k in product(ids, repeat=3):
        if (i, j) in sub and (j, k) in sub:
            chains += 1
            if (i, k) not in sub:
                raise ValueError(f"non-transitive reference relation: {i}, {j}, {k}")
        if (i, j) in eq:
            substitutions += 1
            if ((i, k) in sub) != ((j, k) in sub) or ((k, i) in sub) != ((k, j) in sub):
                raise ValueError(f"reference equivalence failed substitution: {i}, {j}, {k}")
    return {"graphs": len(graphs), "orderedPairs": len(graphs)**2, "inclusions": len(sub),
            "equivalentPairs": len(eq), "chains": chains, "substitutions": substitutions}
