"""Property registration, repeatable sample selection, and dual-mode unittest cases."""
from functools import lru_cache
import hashlib
import random
import unittest

from harness.catalog import ROOT, read_json
from harness.language import must_fail
from . import contexts, finite, graphs, sources, structures, tuples
from . import graph_combined, graph_generated, graph_permissions, graph_recovery, graph_signatures
from . import inst_calls, inst_recursive, inst_relations, inst_state, inst_templates, inst_tuples
from . import inst_cycles, inst_recovery, inst_reuse, inst_universal
from . import space_names, space_eval, space_edits, space_publication, space_points, space_schedule
from .host import HERE, binary
from .replay import canonical, comparisons, load_record, observe, save, shrink, validate_failures

ADAPTERS = {"FIN": finite, "STR": structures, "CTX": contexts, "SRC": sources,
            "TUP": tuples, "GRAPH": graphs, "GRAPH-08": graph_signatures,
            "GRAPH-09": graph_permissions, "GRAPH-10": graph_recovery,
            "GRAPH-11": graph_combined, "GRAPH-12": graph_generated,
            "INST-01": inst_templates, "INST-02": inst_templates,
            "INST-03": inst_calls, "INST-04": inst_calls,
            "INST-05": inst_relations, "INST-06": inst_tuples, "INST-07": inst_recursive,
            "INST-08": inst_state, "INST-09": inst_state, "INST-10": inst_templates,
            "INST-11": inst_reuse, "INST-12": inst_reuse, "INST-13": inst_universal,
            "INST-14": inst_universal, "INST-15": inst_cycles, "INST-16": inst_recovery,
            "INST-17": inst_cycles, "SPACE-16": space_publication, "SPACE-17": space_points,
            "SPACE-18": space_schedule}
ADAPTERS.update({f"SPACE-{n:02}": module for module, numbers in (
    (space_names, range(1, 7)), (space_eval, range(7, 14)), (space_edits, range(14, 16))
) for n in numbers})
GENERATED = {"FIN-03", "STR-03", "TUP-06", "GRAPH-07", "GRAPH-12", "INST-10", "INST-17",
             "SPACE-06", "SPACE-13", "SPACE-15"}
SPACE_OPERATIONS = {"Lookup", "Reserve", "Define", "Close", "Demand", "Publish",
                    "Call", "Effect", "Import", "Invalidate"}
OPERATIONS = {"Identity", "Equivalent", "Subtype", "Assignable", "Union",
              "Intersection", "Overlap", "Narrow", "TupleEquivalent", "TupleSubtype",
              "TupleUnion", "TupleIntersection", "TupleOverlap", "Instantiate"}
VERSION = 1
DEFERRED = (
    "具名记录和受限签名之外的一般递归、泛型实例增长与跨环境失效",
    "未定型值的推导及其对赋值和缓存的影响",
    "任意不可比函数签名的精确交集及其可表示性",
    "跨分支合并、别名写入和副作用后的控制流收窄",
)


def adapter_for(code):
    return ADAPTERS.get(code) or ADAPTERS[code.split("-")[0]]


def registry():
    catalog = read_json(HERE / "catalog.json")
    gaps = read_json(HERE / "gaps.json")
    modules = dict.fromkeys(module for key, module in ADAPTERS.items() if key not in GENERATED)
    fixed = {k: v for module in modules for k, v in module.fixed().items()}
    fixed[space_names.GENERATED] = space_names.reviewed()
    if set(catalog) != set(fixed) | GENERATED or not set(gaps) <= set(fixed):
        raise ValueError("property registry does not match fixed and generated inputs")
    for code, item in catalog.items():
        operations = SPACE_OPERATIONS if code.startswith("SPACE-") else OPERATIONS
        if (set(item) != {"title", "operations", "rules", "probes", "domain", "law", "shrink"}
                or not all(item.values()) or not set(item["operations"]) <= operations
                or item["shrink"] not in ("single", "group")):
            raise ValueError(f"{code}: invalid property registration")
    for code, gap in gaps.items():
        if (set(gap) != {"reason", "instance", "observed"} or not gap["reason"].strip()
                or not gap["observed"] or canonical(gap["instance"]) != canonical(fixed[code])):
            raise ValueError(f"{code}: unexplained gap or changed input")
        validate_failures(gap["observed"])
    return catalog, fixed, gaps


def classify(instance, failures, gap):
    reviewed = gap and canonical(instance) == canonical(gap["instance"])
    if not failures:
        return "RESOLVED" if reviewed else "PASS"
    if reviewed and canonical(failures) == canonical(gap["observed"]):
        return "KNOWN_GAP"
    return "REGRESSION"


@lru_cache(maxsize=2)
def binary_digest(path):
    # Identify the embedded implementation even for --binary outside this checkout.
    return hashlib.sha256(path.read_bytes()).hexdigest()


def report_record(code, instance, generation, result, replay=None):
    record = {"version": 2 if "trace" in result else VERSION,
              "property": code, "instance": instance, "generation": generation,
              "binary_sha256": binary_digest(binary()), "result": result}
    if replay and "parent" in replay:
        # A reduced batch remains a child even after a successful replay.
        record.update(parent=replay["parent"], assertion=replay["assertion"])
    return record


def save_reductions(code, instance, record, original_path, budget):
    reduced = shrink(code, adapter_for(code), instance, record["result"], budget)
    for item in reduced["reductions"]:
        child = report_record(code, item.pop("instance"), record["generation"], item.pop("result"))
        child.update(parent=original_path.name, assertion=item["assertion"])
        item["replay"] = save(child).relative_to(ROOT).as_posix()
    return reduced


class PropertyCase(unittest.TestCase):
    phase = "check"

    def __init__(self, code, entry, instance, generation, known, strict, budget, replay=None):
        super().__init__("runTest")
        self.property_id = code
        self.entry, self.instance, self.generation = entry, instance, generation
        self.known, self.strict, self.budget, self.replay = known, strict, budget, replay
        self.observation = {"property": code, "phase": "check", "status": "ERROR",
                            "operations": entry["operations"], "rules": entry["rules"]}

    def id(self):
        return "property." + self.property_id

    def __str__(self):
        return self.id()

    def shortDescription(self):
        return self.entry["title"]

    def runTest(self):
        code, instance = self.property_id, self.instance
        row = self.observation
        if code == "FIN-01":
            row["enumeration"] = finite.enumeration(instance)
        elif "samples" in instance:
            row["samples"] = len(instance["samples"])
        try:
            adapter = adapter_for(code)
            if hasattr(adapter, "reference_report"):
                row["evidence"] = adapter.reference_report(instance)
            result = observe(code, adapter, instance)
        except Exception as error:
            if binary().is_file():
                record = report_record(code, instance, self.generation, {"error": str(error)}, self.replay)
                row["replay"] = save(record).relative_to(ROOT).as_posix()
            raise
        record = report_record(code, instance, self.generation, result, self.replay)
        path = save(record)
        row.update(result, replay=path.relative_to(ROOT).as_posix(), generation=self.generation)
        failures = result["failures"]
        if hasattr(adapter, "implementation_checks"):
            pinned = adapter.implementation_checks(instance)
            row["implementationChecks"] = sorted(pinned)
            row["implementationDrift"] = [f["id"] for f in failures if f["id"] in pinned]
            row["semanticFailures"] = [f["id"] for f in failures if f["id"] not in pinned]
        status = classify(instance, failures, self.known)
        if self.known and status in {"KNOWN_GAP", "RESOLVED"}:
            row["reason"] = self.known["reason"]
        if self.replay is not None and "result" in self.replay:
            previous = self.replay["result"]
            row["reproduced"] = canonical(comparisons(previous)) == canonical(comparisons(result))
            if "trace" in previous:
                row["traceMatches"] = canonical(previous["trace"]) == canonical(result.get("trace"))
            if not row["reproduced"]:
                if status != "RESOLVED":
                    status = "REGRESSION"
                row["reason"] = "Replay differs from the saved observation. Review the original counterexample."
                row["previous"] = self.replay["result"]
        if self.budget and failures and row.get("reproduced", True):
            row["shrink"] = save_reductions(code, instance, record, path, self.budget)
        row["status"] = status
        if must_fail(status, self.strict):
            self.fail(f"{status}: {code}, {len(failures)} failing assertions. See {path}")


def add_options(parser):
    group = parser.add_argument_group("type properties")
    group.add_argument("--properties", action="store_true", help="run only registered type properties")
    group.add_argument("--generate", type=int, metavar="N", help="only generated properties, N samples each (1-120)")
    group.add_argument("--seed", type=int, help="only generated properties, with this seed")
    group.add_argument("--depth", type=int, help="generation depth (1-4)")
    group.add_argument("--width", type=int, help="generation width (1-4)")
    group.add_argument("--replay", metavar="FILE", help="run the concrete instance in a saved JSON record")
    group.add_argument("--shrink", action="store_true", help="shrink failing property assertions after replay")
    group.add_argument("--shrink-budget", type=int, metavar="N", help="maximum trials per property (1-500)")


def configure(args, parser):
    args.generated_only = any(x is not None for x in (args.generate, args.seed, args.depth, args.width))
    if args.generated_only and args.replay is not None:
        parser.error("replay uses stored inputs and cannot accept generation options")
    if args.shrink_budget is not None and not args.shrink:
        parser.error("--shrink-budget requires --shrink")
    for name, default, bound in (("generate", 12, 120), ("depth", 3, 4), ("width", 3, 4),
                                 ("shrink_budget", 32, 500)):
        value = getattr(args, name)
        if value is None:
            setattr(args, name, default)
        elif not 1 <= value <= bound:
            parser.error(f"--{name.replace('_', '-')} must be between 1 and {bound}")
    if args.seed is None:
        args.seed = 1729
    args.properties |= args.generated_only or args.shrink or args.replay is not None


def check_batch(code, instance, generation, reduced):
    """Check a validated concrete batch without regenerating any samples."""
    if code not in GENERATED:
        raise ValueError(f"{code}: unexpected generator metadata")
    samples = instance["samples"]
    ids = [int(s["id"][1:]) for s in samples]
    original = range(1, generation["count"] + 1)
    if (any(i not in original for i in ids) or ids != sorted(set(ids))
            or not reduced and ids != list(original)):
        raise ValueError(f"{code}: missing, reordered or out-of-range sample")

    def check_size(value, depth):
        if isinstance(value, str):
            return
        if isinstance(value, list):
            groups = [value]  # a Union expression
        elif value["kind"] == "Fn":
            groups = [value["params"], value["returns"]]
        else:
            groups = [value["fields"].values()]
        for group in groups:
            if depth >= generation["depth"] or len(group) > generation["width"]:
                raise ValueError(f"{code}: sample exceeds declared generator bounds")
            for child in group:
                check_size(child, depth + 1)

    for s in samples:
        if code.startswith("SPACE-") or code in ("GRAPH-07", "GRAPH-12", "INST-10", "INST-17"):
            adapter_for(code).check_bounds(s, generation["depth"], generation["width"])
            continue
        if code == "TUP-06":
            if not tuples.valid_width(s, generation["depth"], generation["width"]):
                raise ValueError(f"{code}: sample exceeds declared generator bounds")
            continue
        for key in ("left", "right", "witness"):
            if key in s:
                check_size(s[key], 0)


def examples(args):
    catalog, fixed, gaps = registry()
    replay = load_record(args.replay, catalog) if args.replay is not None else None
    for code, entry in catalog.items():
        if (replay and code != replay["property"]) or (args.generated_only and code not in GENERATED):
            continue
        adapter = adapter_for(code)
        generation = None
        if replay:
            instance = replay["instance"]
            generation = replay.get("generation")
        elif code in GENERATED and (args.generated_only or code not in fixed):
            generation = dict(version=VERSION, seed=args.seed, count=args.generate,
                              depth=args.depth, width=args.width)
            instance = adapter.generate(random.Random(args.seed), args.generate, args.depth, args.width)
        else:
            instance = fixed[code]
        adapter.validate(code, instance)
        if generation:
            check_batch(code, instance, generation, bool(replay and "parent" in replay))
        known = None if generation else gaps.get(code)
        yield PropertyCase(code, entry, instance, generation, known, args.spec_strict,
                           args.shrink_budget if args.shrink else 0, replay)
