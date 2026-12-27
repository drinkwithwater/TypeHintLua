"""Independent oracle for named, required records and fixed, non-null signatures.

In contains(target, source) the source value must be usable as the target.
No Lua result, type ID or order of allocation contributes to that decision.
"""
import json
import random
import re

from .host import run_lua


DOMAINS = {
    "Integer": {"integer"},
    "Number": {"integer", "fraction"},
    "String": {"text"},
}
PLANS = {"STR-01": "records", "STR-02": "signatures", "STR-03": "generated"}
FUNCTION_OVERLAP = "function-overlap"


def _record(kind, /, **fields):
    return {"kind": kind, "fields": fields}


def _fn(params, returns):
    return {"kind": "Fn", "params": params, "returns": returns}


def _covers_tuple(target, source):
    # No optional positions, nil or variadic tails in this fragment.
    return len(target) == len(source) and all(contains(t, s) for t, s in zip(target, source))


def contains(target, source):
    if isinstance(target, str) or isinstance(source, str):
        return (isinstance(target, str) and isinstance(source, str)
                and DOMAINS[source] <= DOMAINS[target])
    if "Fn" in (target["kind"], source["kind"]):
        return (target["kind"] == source["kind"]
                and _covers_tuple(source["params"], target["params"])
                and _covers_tuple(target["returns"], source["returns"]))
    t, s = target["fields"], source["fields"]
    if target["kind"] == "Struct":
        # A mutable slot must accept writes in addition to supporting reads.
        return (source["kind"] == "Struct" and t.keys() == s.keys()
                and all(contains(t[k], s[k]) and contains(s[k], t[k]) for k in t))
    return t.keys() <= s.keys() and all(contains(t[k], s[k]) for k in t)


def _common(left, right):
    """Build a common subtype of two required record fields, or prove a conflict."""
    if contains(left, right):
        return right
    if contains(right, left):
        return left
    if any(isinstance(t, str) or t["kind"] != "Interface" for t in (left, right)):
        return None
    a, b = left["fields"], right["fields"]
    fields = {**a, **b}
    for key in sorted(a.keys() & b.keys()):
        fields[key] = _common(a[key], b[key])
        if fields[key] is None:
            return None
    return _record("Struct", **fields)


def _pair(name, left, right):
    pair = {"id": name, "left": left, "right": right}
    if (right != "reuse" and left["kind"] == right["kind"] == "Interface"
            and not contains(left, right) and not contains(right, left)):
        witness = _common(left, right)
        if witness:
            pair["witness"] = witness
    return pair


def _sessions():
    return [
        {"create": order.copy(), "query": queries * 2}
        for order in (["left", "right"], ["right", "left"])
        for queries in (["lr", "rl"], ["rl", "lr"])
    ]


def _batch(code, samples):
    return {"plan": PLANS[code] + "-v2", "samples": samples, "sessions": _sessions()}


def _function_overlap():
    return {
        "plan": FUNCTION_OVERLAP,
        "create": ["A", "B", "C"], "query": ["AB", "BA"],
        "A": _fn(["Integer"], ["Integer"]),
        "B": _fn(["Number"], ["Number"]),
        "C": _fn(["Number"], ["Integer"]),
    }


def fixed() -> dict[str, dict]:
    point = _record("Interface", x="Integer")
    pixel = _record("Interface", x="Integer", color="String")
    numeric = _record("Interface", x="Number")
    color = _record("Interface", color="String")
    cell = _record("Struct", x="Integer")
    wide = _record("Struct", x="Number")
    data = [
        _pair("Point-Pixel", point, pixel),
        _pair("Point-reuse", point, "reuse"),
        _pair("Pixel-reuse", pixel, "reuse"),
        _pair("Point-copy", point, point),
        _pair("Pixel-copy", pixel, pixel),
        _pair("read", numeric, point),
        _pair("read-mutable", numeric, cell),
        _pair("write", wide, cell),
        _pair("write-copy", cell, cell),
        _pair("write-width", cell, _record("Struct", x="Integer", color="String")),
        _pair("complement", point, color),
        _pair("conflict", point, _record("Interface", x="String")),
        _pair("nested-read", _record("Interface", at=point), _record("Interface", at=pixel)),
        _pair("nested-write", _record("Struct", at=point), _record("Struct", at=pixel)),
        _pair("nested-overlap", _record("Interface", at=point), _record("Interface", at=color)),
        _pair("temporary", _record("Interface", probe="Integer"), _record("Interface", probe="String")),
    ]
    identity = _fn(["Integer"], ["Integer"])
    fn = [
        _pair("same-signature", identity, identity),
        _pair("parameter", identity, _fn(["Number"], ["Integer"])),
        _pair("result", identity, _fn(["Integer"], ["Number"])),
        _pair("combined", _fn(["Integer"], ["Number"]), _fn(["Number"], ["Integer"])),
        _pair("opposed", identity, _fn(["Number"], ["Number"])),
        _pair("second-parameter", _fn(["String", "Integer"], ["String", "Integer"]),
              _fn(["String", "Number"], ["String", "Integer"])),
        _pair("second-result", _fn(["String", "Integer"], ["String", "Number"]),
              _fn(["String", "Integer"], ["String", "Integer"])),
        _pair("parameter-count", identity, _fn(["Integer", "String"], ["Integer"])),
        _pair("return-count", identity, _fn(["Integer"], ["Integer", "String"])),
        _pair("record-slots", _fn([pixel, "Integer"], ["String", point]),
              _fn([point, "Number"], ["String", pixel])),
        _pair("callback", _fn([identity], ["String"]),
              _fn([_fn(["Number"], ["Integer"])], ["String"])),
    ]
    return {"STR-01": _batch("STR-01", data), "STR-02": _batch("STR-02", fn),
            "STR-04": _function_overlap()}


def generate(rng: random.Random, count: int, depth: int, width: int) -> dict:
    """Correlate both operands so one varying position can actually decide a comparison."""
    if any(type(n) is not int or not 1 <= n <= bound
           for n, bound in ((count, 120), (depth, 4), (width, 4))):
        raise ValueError("invalid structural generation bounds")

    def slots(a, b, size):
        left = [rng.choice(tuple(DOMAINS)) for _ in range(size)]
        right = left.copy()
        i = rng.randrange(size)
        left[i], right[i] = a, b
        return left, right

    def fields(values):
        return {f"x{i}": value for i, value in enumerate(values)}

    def nested(a, b, levels, signature):
        for _ in range(levels):
            lhs, rhs = slots(a, b, rng.randint(1, width))
            if signature and rng.randrange(2):
                # Higher-order input reverses the order of the varied pair.
                a, b = _fn(rhs, ["String"]), _fn(lhs, ["String"])
            else:
                a, b = _record("Interface", **fields(lhs)), _record("Interface", **fields(rhs))
        return a, b

    def record(case):
        a = "Integer" if case == "copy" else "Number"
        b = "String" if case == "conflict" else "Integer"
        levels = depth - 1 if case == "read" else rng.randrange(depth)
        a, b = nested(a, b, levels, False)
        # Leave room for the extra field in the common Struct witness.
        size = rng.randint(1, width - 1 if case == "overlap" and width > 1 else width)
        lhs, rhs = slots(a, b, size)
        left, right = fields(lhs), fields(rhs)
        if case == "overlap" and width > 1:
            right["extra"] = right.pop("x0")
        if case == "width" and width > 1:
            if len(left) == width:
                del left["x0"]
            else:
                right["extra"] = "String"
        mutable = case in ("write", "copy")
        return (_record("Struct" if mutable else "Interface", **left),
                _record("Struct" if mutable or case == "view" else "Interface", **right))

    def signature(case):
        p = ("Integer", "Number") if case in ("params", "both", "opposed") else ("String", "String")
        r = ("Number", "Integer") if case in ("returns", "both") else ("Integer", "Integer")
        if case == "opposed":
            r = ("Integer", "Number")
        # Keep at least one full-depth, full-width signature in each complete cycle.
        full = case == "params"
        p = nested(*p, depth - 1 if full else rng.randrange(depth), True)
        r = nested(*r, rng.randrange(depth), True)
        ap, bp = slots(*p, width if full else rng.randint(1, width))
        ar, br = slots(*r, width if full else rng.randint(1, width))
        if case == "arity" and width > 1:
            if len(bp) == width:
                bp.pop()
            else:
                bp.append("String")
        return _fn(ap, ar), _fn(bp, br)

    families = ("read", "params", "write", "returns", "overlap", "both",
                "view", "conflict", "opposed", "width", "copy", "arity")
    samples = []
    for i in range(count):
        case = families[i % len(families)]
        make = signature if case in ("params", "returns", "both", "opposed", "arity") else record
        a, b = make(case)
        if rng.randrange(2):
            a, b = b, a
        samples.append(_pair(f"s{i + 1}", a, b))
    return _batch("STR-03", samples)


def _validate_type(spec, depth=0, in_signature=False):
    if isinstance(spec, str) and depth and spec in DOMAINS:
        return
    if not isinstance(spec, dict) or depth >= 4:
        raise ValueError("invalid or too deeply nested structural type")
    if ((not depth or in_signature) and spec.get("kind") == "Fn"
            and set(spec) == {"kind", "params", "returns"}):
        for part in ("params", "returns"):
            if not isinstance(spec[part], list) or not 1 <= len(spec[part]) <= 4:
                raise ValueError("invalid fixed tuple")
            for component in spec[part]:
                _validate_type(component, depth + 1, in_signature=True)
        return
    if spec.get("kind") not in ("Struct", "Interface") or set(spec) != {"kind", "fields"}:
        raise ValueError("expected named record")
    fields = spec["fields"]
    if not isinstance(fields, dict) or not 1 <= len(fields) <= 4:
        raise ValueError("invalid field count")
    for key, value in fields.items():
        if not isinstance(key, str) or not re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]{0,63}", key):
            raise ValueError("invalid field name")
        # Only top-level record pairs need to compute a meet of their fields.
        _validate_type(value, depth + 1, in_signature)


def _reduction_of(spec, original):
    """Only edits offered by _reductions are valid under a fixed sample name."""
    if isinstance(original, str):
        return spec == original
    if isinstance(spec, str):
        return spec == "Integer"
    if spec["kind"] != original["kind"]:
        return False
    if spec["kind"] == "Fn":
        # A deletion cannot reorder the remaining tuple components.
        for part in ("params", "returns"):
            remaining = iter(original[part])
            for item in spec[part]:
                if not any(_reduction_of(item, prior) for prior in remaining):
                    return False
        return True
    fields = original["fields"]
    return all(k in fields and _reduction_of(v, fields[k]) for k, v in spec["fields"].items())


def validate(code, instance):
    if code == "STR-04":
        if instance != _function_overlap():
            raise ValueError("expected the complete A/B/C function overlap group")
        return
    if (code not in PLANS or not isinstance(instance, dict)
            or set(instance) != {"plan", "samples", "sessions"}
            or instance["plan"] not in (PLANS[code], PLANS[code] + "-v2")
            or instance["sessions"] != _sessions()):
        raise ValueError("invalid structural plan or session order")
    samples = instance["samples"]
    if not isinstance(samples, list) or not 1 <= len(samples) <= 120:
        raise ValueError("invalid structural sample count")
    registered = {} if code == "STR-03" else {p["id"]: p for p in fixed()[code]["samples"]}
    if instance["plan"] == "records":
        del registered["temporary"]
    order = list(registered) if registered else [f"s{i}" for i in range(1, 121)]
    remaining = iter(order)
    for pair in samples:
        if not isinstance(pair, dict) or not {"id", "left", "right"} <= pair.keys():
            raise ValueError("incomplete structural comparison")
        name, left, right = pair["id"], pair["left"], pair["right"]
        if not isinstance(name, str) or name not in remaining:
            raise ValueError("unknown, duplicate or reordered structural sample id")
        _validate_type(left)
        if right != "reuse":
            _validate_type(right)
            if (left["kind"] == "Fn") != (right["kind"] == "Fn"):
                raise ValueError("records and functions must be compared separately")
        if registered:
            original = registered[name]
            if not all(_reduction_of(pair[k], original[k]) for k in ("left", "right")):
                raise ValueError("fixed comparison must be an original or its reduction")
        elif right == "reuse":
            raise ValueError("invalid generated comparison")
        if "witness" in pair:
            _validate_type(pair["witness"])
        if pair != _pair(name, left, right):
            raise ValueError("unrecognized fields or invalid overlap witness")


def _expected(pair, extended=True):
    reuse = pair["right"] == "reuse"
    l = pair["left"]
    r = l if reuse else pair["right"]
    facts = {"sameObject": reuse, "sameId": reuse, "sameSet": reuse, "memberCount": 1 if reuse else 2}
    if extended:
        facts.update(leftType=l, rightType=r)
        if "witness" in pair:
            facts["witnessType"] = pair["witness"]
        if pair["id"] == "temporary":
            facts.update(assumed=True, reverse=False, separate=False, symmetric=True, directed=False,
                         unwound=True, retryInclude=False, retryOverlap=False)
            for stage in ("active.", "afterRetry."):
                facts[stage + "lr"] = facts[stage + "rl"] = "absent"
    lr, rl = contains(l, r), contains(r, l)
    for direction, a, b, ab, ba in (("lr", l, r, lr, rl), ("rl", r, l, rl, lr)):
        prefix = direction + "."
        for operation in ("first", "repeat", "walk"):
            facts[prefix + operation] = ab
        facts[prefix + "equal"] = ab and ba
        if l["kind"] == "Fn":
            for slot in ("params", "returns"):
                facts[prefix + slot] = _covers_tuple(a[slot], b[slot])
            if not (ab or ba):
                # No general meet rule for incomparable signatures is specified.
                # Their intersection is still checked for symmetry in evaluate.
                continue
        else:
            relation = ("=" if ab and ba else ">" if ab else "<" if ba
                        else "&" if "witness" in pair else "~")
            facts["cold." + direction] = "absent"
            for stage in ("published.", "warm."):
                facts[stage + direction] = "absent" if reuse else relation
        if "witness" in pair:
            facts[prefix + "witness"] = True
        kind = "exact" if ab or ba else "overlap" if "witness" in pair else "empty"
        facts[prefix + "kind"] = kind
        facts[prefix + "payload"] = {"exact": "type", "empty": "Never", "overlap": "false"}[kind]
        facts[prefix + "nonempty"] = kind != "empty"
        facts[prefix + "matchesTarget"] = ba
        facts[prefix + "matchesSource"] = ab
        if extended:
            facts[prefix + "empty"] = kind == "empty"
            facts[prefix + "type"] = (b if ab else a if ba else
                                      "Never" if kind == "empty" else "unrepresented")
    return facts


# For incomparable functions compare both orientations without asserting emptiness.
_MIRROR = {"kind": "kind", "payload": "payload", "nonempty": "nonempty",
           "matchesTarget": "matchesSource", "matchesSource": "matchesTarget"}
_EXTENDED_MIRROR = {**_MIRROR, "empty": "empty", "type": "type"}
_DESCRIPTORS = {"leftType", "rightType", "witnessType", "lr.type", "rl.type"}


def _model(instance):
    if not isinstance(instance, dict):
        raise ValueError("expected structural input")
    code = next((k for k, v in PLANS.items() if instance.get("plan") in (v, v + "-v2")), None)
    validate(code, instance)
    extended = instance["plan"].endswith("-v2")
    return {p["id"]: _expected(p, extended) for p in instance["samples"]}


def expected_count(instance):
    if isinstance(instance, dict) and instance.get("plan") == FUNCTION_OVERLAP:
        validate("STR-04", instance)
        return 1
    model = _model(instance)
    # Keep the legacy comparison budget for stored inputs. Independently
    # count the v2 descriptors, protocol checks and temporary context group.
    extended = instance["plan"].endswith("-v2")
    per_plan = 0
    for pair in instance["samples"]:
        if pair["left"]["kind"] == "Fn":
            per_plan += 26 if "lr.kind" in model[pair["id"]] else 21
        else:
            per_plan += 28 + 2 * ("witness" in pair)
        if extended:
            per_plan += 6 + ("witness" in pair) + 12 * (pair["id"] == "temporary")
    plans = len(instance["sessions"])
    return plans * per_plan + (plans - 1) * len(model)


def _check_function_overlap(instance):
    # A function such as function(n) return 0 end inhabits C. C satisfies both
    # A and B. This establishes nonemptiness without prescribing an exact meet.
    validate("STR-04", instance)
    expected = {key: {"contains": False, "acceptsC": True, "overlap": True, "nonempty": True}
                for key in ("AB", "BA")}
    actual = run_lua("structures.lua", instance)
    if (not isinstance(actual, dict) or actual.keys() != expected.keys()
            or any(not isinstance(row, dict) or row.keys() != expected[key].keys()
                   or any(type(value) is not bool for value in row.values())
                   for key, row in actual.items())):
        raise ValueError("incomplete function overlap observation")
    if actual == expected:
        return 1, []
    return 1, [{"id": "common-witness", "expected": expected, "actual": actual}]


def _check_meet_protocol(check, prefix, row, expected):
    """A general signature meet is unknown. Its protocol and lower bounds are not."""
    for side in ("lr.", "rl."):
        kind = row[side + "kind"]
        shape = row[side + "type"]
        if kind == "exact":
            valid = (isinstance(shape, dict) and contains(expected["leftType"], shape)
                     and contains(expected["rightType"], shape))
        else:
            valid = shape == ("Never" if kind == "empty" else "unrepresented")
        # An exact meet equal to either operand would imply comparability.
        target = dict(empty=kind == "empty", nonempty=kind != "empty",
                      matchesSource=False, matchesTarget=False, validResult=True)
        actual = {key: row[side + key] for key in target if key != "validResult"}
        actual["validResult"] = valid
        check(prefix + side + "protocol", target, actual)


def _same_shape(expected, actual):
    # The mirror check compares two observations, so validate both operands.
    for spec in (expected, actual):
        if isinstance(spec, dict):
            _validate_type(spec)
        elif spec not in ("Never", "unrepresented", *DOMAINS):
            raise ValueError("invalid structural result")
    if isinstance(actual, dict) and isinstance(expected, dict):
        return contains(expected, actual) and contains(actual, expected)
    return expected == actual


def evaluate(instance):
    if isinstance(instance, dict) and instance.get("plan") == FUNCTION_OVERLAP:
        return _check_function_overlap(instance)
    model = _model(instance)
    extended = instance["plan"].endswith("-v2")
    mirror_fields = _EXTENDED_MIRROR if extended else _MIRROR
    sessions = instance["sessions"]
    observed = run_lua("structures.lua", instance)
    if not isinstance(observed, list) or len(observed) != len(sessions):
        raise ValueError("incomplete structural observations")
    failures, count = [], 0

    def check(label, expected, actual, shape=False):
        nonlocal count
        if not shape and type(actual) is not type(expected):
            raise ValueError(f"wrong type for {label}: {actual!r}")
        same = _same_shape(expected, actual) if shape else actual == expected
        count += 1
        if not same:
            failures.append({"id": label, "expected": expected, "actual": actual})

    for i, (session, observations) in enumerate(zip(sessions, observed)):
        if not isinstance(observations, dict) or observations.keys() != model.keys():
            raise ValueError("incomplete structural session")
        order = f"create-{session['create'][0]}/query-{session['query'][0]}"
        for name, expected in model.items():
            prefix = f"{name}/{order}/"
            row = observations[name]
            keys = set(expected)
            if "lr.kind" not in expected:
                keys.update(direction + suffix for direction in ("lr.", "rl.") for suffix in mirror_fields)
            if not isinstance(row, dict) or row.keys() != keys:
                raise ValueError(f"malformed observation for {name}")
            for key, value in expected.items():
                check(prefix + key, value, row[key], shape=key in _DESCRIPTORS)
            if "lr.kind" not in expected:
                protocol = {"empty": "Never", "exact": "type", "overlap": "false"}
                for side in ("lr.", "rl."):
                    kind = row[side + "kind"]
                    if (not isinstance(kind, str) or kind not in protocol
                            or row[side + "payload"] != protocol[kind]):
                        raise ValueError(f"invalid intersection result for {name}")
                for key, mirror in mirror_fields.items():
                    lhs, rhs = row["lr." + key], row["rl." + mirror]
                    if key != "type" and type(lhs) is not (str if key in ("kind", "payload") else bool):
                        raise ValueError(f"invalid intersection observation for {name}")
                    check(prefix + "symmetry." + key, lhs, rhs, shape=key == "type")
                if extended:
                    _check_meet_protocol(check, prefix, row, expected)
            if i:
                # The first session is a separate comparison, never the model.
                check(prefix + "order", observed[0][name], row)
    return count, failures


def _reductions(spec):
    """Yield edits keyed by path, so a tuple or field can shrink on both sides."""
    if isinstance(spec, str):
        return
    parts = ("params", "returns") if spec["kind"] == "Fn" else ("fields",)
    for part in parts:
        items = spec[part]
        indices = sorted(items) if part == "fields" else range(len(items))
        for key in indices:
            child = items[key]
            if len(items) > 1:
                shorter = items.copy()
                del shorter[key]
                yield (part, key, "drop"), {**spec, part: shorter}
            if isinstance(child, dict):
                simple = items.copy()
                simple[key] = "Integer"
                yield (part, key, "leaf"), {**spec, part: simple}
                for path, smaller in _reductions(child):
                    nested = items.copy()
                    nested[key] = smaller
                    yield (part, key, *path), {**spec, part: nested}


def _record_width(spec):
    if isinstance(spec, str):
        return 0
    fields = spec["fields"]
    return max(len(fields), *(_record_width(value) for value in fields.values()))


def candidates(instance):
    if instance["plan"] == FUNCTION_OVERLAP:
        return  # Both comparisons and the shared witness are indispensable.
    samples = instance["samples"]
    if len(samples) > 1:
        if len(samples) > 3:
            yield {**instance, "samples": samples[:len(samples)//2]}
            yield {**instance, "samples": samples[len(samples)//2:]}
        for i in range(len(samples)):
            yield {**instance, "samples": samples[:i] + samples[i+1:]}
    for i, sample in enumerate(samples):
        a, b = sample["left"], sample["right"]
        left, right = dict(_reductions(a)), dict(_reductions(b))
        for path in dict.fromkeys([*left, *right]):
            edits = []
            if path in left and path in right:
                edits.append((left[path], right[path]))
            if path in left:
                edits.append((left[path], b))
            if path in right:
                edits.append((a, right[path]))
            for l, r in edits:
                pair = _pair(sample["id"], l, r)
                # Removing a conflicting field can create a new witness. Do not
                # silently exceed the original batch width, even on hand replays.
                if "witness" in pair and _record_width(pair["witness"]) > max(
                        _record_width(a), _record_width(b), _record_width(sample.get("witness", ""))):
                    continue
                if len(json.dumps(pair)) < len(json.dumps(sample)):
                    yield {**instance, "samples": samples[:i] + [pair] + samples[i+1:]}
