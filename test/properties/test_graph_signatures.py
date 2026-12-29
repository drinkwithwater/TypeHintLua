"""Independent closed-relation enumeration and injected observation failures."""
from itertools import product
import unittest
from unittest.mock import patch

from . import graph_signatures as sig, replay

I, N = "Integer", "Number"


def closed_relations(shape, left, right):
    """Try every relation between the components, including both directions.

    Use source and target nodes, not the adapter's left-contains-right notation.
    For these payloads the only forbidden read is Number as Integer.
    """
    table = {(side, i): row for side, spec in enumerate((left, right))
             for i, row in enumerate(spec["nodes"], 1)}
    edges = [(a, b) for a, b in product(table, repeat=2) if a[0] != b[0]]

    def accepts(a, b, selected):
        if table[a]["value"] == N and table[b]["value"] == I:
            return False
        x = (a[0], table[a]["edge"])
        y = (b[0], table[b]["edge"])
        if shape != "param" and (x, y) not in selected:
            return False
        if shape in ("param", "mixed") and (y, x) not in selected:
            return False
        return True

    supported = set()
    for mask in range(1 << len(edges)):
        subset = {edge for i, edge in enumerate(edges) if mask & (1 << i)}
        if all(accepts(a, b, subset) for a, b in subset):
            supported.update(subset)
    return supported, 1 << len(edges)


class SignatureModelTests(unittest.TestCase):
    def test_small_relation_powersets(self):
        graphs = [sig.cycle(x) for x in (I, N)]
        graphs += [sig.cycle(x, y, end=k) for x, y, k in product((I, N), (I, N), (1, 2))]
        total = 0
        for shape, left, right in product(sig.SHAPES, graphs, graphs):
            relation, count = closed_relations(shape, left, right)
            total += count
            proof = sig.analyze(sig.pair("tiny", shape, left, right))
            self.assertEqual(proof["lr"]["holds"], ((1, 1), (0, 1)) in relation)
            self.assertEqual(proof["rl"]["holds"], ((0, 1), (1, 1)) in relation)
            self.assertEqual(proof["remaining"], len(relation))
            self.assertLessEqual(proof["rounds"], proof["pairs"])
        self.assertEqual(total, 67648)

    def test_variance_paths_and_same_payload(self):
        results = sig.reference_report(sig.fixed()["GRAPH-08"])["proofs"]
        for shape in ("param", "mixed"):
            self.assertEqual(results[shape]["rl"]["path"], ["rl", "apply", "param", "lr", "value"])
        for shape in ("ret", "double", "alternating"):
            self.assertFalse(results[shape]["lr"]["holds"])
            self.assertTrue(results[shape]["rl"]["holds"])
        self.assertEqual(results["double"]["lr"]["fnPath"],
                         ["lr", "apply", "param", "rl", "param", "lr", "value"])
        for shape in ("odd-equal", "mixed-equal"):
            self.assertTrue(all(results[shape][d]["holds"] for d in ("lr", "rl")))
        self.assertTrue(results["shared-result"]["lr"]["fn"])
        self.assertFalse(results["shared-result"]["lr"]["holds"])

    def test_deep_path_after_renumbering_and_flip(self):
        sample = sig.fixed()["GRAPH-08"]["samples"][-1]
        result = sig.analyze(sample)
        self.assertEqual(result["lr"]["path"].count("param"), 12)
        self.assertEqual(result["rl"]["path"].count("param"), 11)
        def reverse(key):
            return 13 - key
        rows = [dict(node, edge=reverse(node["edge"])) for node in reversed(sample["right"]["nodes"])]
        renamed = dict(sample, right={"root": 12, "nodes": rows})
        sig.validate_sample(renamed)
        self.assertEqual(sig.analyze(renamed), result)

    def test_malformed_and_switched_graphs(self):
        for edge in (True, 0, 1.0, 2, "1"):
            bad = sig.pair("bad", "mixed", sig.cycle(I, end=edge), sig.cycle(N))
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                sig.validate_sample(bad)
        full = sig.fixed()["GRAPH-08"]
        changed = dict(full["samples"][0], shape="param")
        for data in (dict(full, sessions=full["sessions"][1:]), dict(full, samples=[changed]),
                     dict(full, samples=full["samples"] * 2)):
            with patch.object(sig, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("GRAPH-08", sig, data)
            host.assert_not_called()


def simulate(_, request):
    """Healthy test double. Individual tests corrupt exactly one observation."""
    rows = []
    for plan in request["sessions"]:
        batch = {}
        for s in request["samples"]:
            proof = sig.analyze(s)
            row = sig.construction(s, plan, request["witness"])
            for side in ("left", "right"):
                row[side] = dict(s[side], shape=s["shape"])
            row["queries"] = []
            for d in plan["query"]:
                a, b = proof[d]["holds"], proof[sig.REVERSE[d]]["holds"]
                q = dict(direction=d, first=plan["first"], fn=proof[d]["fn"], isolated=a, record=a)
                if request["witness"]:
                    q.update(fnOverlap=True, recordOverlap=True,
                             published="=" if a and b else ">" if a else "<" if b else "&")
                row["queries"].append(q)
            batch[s["id"]] = row
        rows.append(batch)
    return rows


class SignatureAdapterTests(unittest.TestCase):
    def test_flip_shortcut_and_blanket_rejection(self):
        data = sig.fixed()["GRAPH-08"]
        for key, pos, field in (("param", 1, "fn"), ("double", 1, "fn"), ("mixed", 1, "record"),
                                ("odd-equal", 0, "isolated"), ("deep", 2, "record")):
            rows = simulate(None, dict(data, witness=True))
            q = rows[0][key]["queries"][pos]
            q[field] = not q[field]
            with self.subTest(key=key), patch.object(sig, "run_lua", return_value=rows):
                result = replay.observe("GRAPH-08", sig, data)
                self.assertEqual(result["checks"], 410)
                self.assertEqual([f["id"] for f in result["failures"]],
                                 [f"{key}/0/{pos}/{q['direction']}"])

    def test_witness_and_relation_remain_independent(self):
        data = sig.fixed()["GRAPH-08"]
        rows = simulate(None, dict(data, witness=True))
        rows[2]["mixed"]["queries"][3].update(recordOverlap=False, published="~")
        rows[3]["mixed"]["siblings"]["ret"] = False
        with patch.object(sig, "run_lua", return_value=rows):
            result = replay.observe("GRAPH-08", sig, data)
        sibling, overlap = result["failures"]
        self.assertEqual(sibling["id"], "mixed/3/construct")
        self.assertEqual(overlap["id"], "mixed/overlap")
        self.assertEqual(overlap["actual"]["fn"], "1" * 32)
        self.assertEqual(overlap["actual"]["published"], "&" * 11 + "~" + "&" * 20)

    def test_missing_query_or_changed_readback(self):
        data = sig.fixed()["GRAPH-08"]
        with patch.object(sig, "run_lua", side_effect=simulate):
            self.assertEqual(sig.evaluate_inclusions(data), (400, []))
        for fault in ("missing", "order", "shape", "field"):
            rows = simulate(None, dict(data, witness=True))
            row = rows[1]["param"]
            if fault == "missing":
                row["queries"].pop()
            elif fault == "order":
                row["queries"].reverse()
            elif fault == "shape":
                row["left"]["shape"] = "ret"
            else:
                del row["queries"][2]["fn"]
            with self.subTest(fault=fault), patch.object(sig, "run_lua", return_value=rows):
                with self.assertRaises(ValueError):
                    replay.observe("GRAPH-08", sig, data)

    def test_warm_only_failure_retains_cold_directions(self):
        data = sig.fixed()["GRAPH-08"]

        def fault(_, request):
            rows = simulate(_, request)
            if "double" in rows[3]:
                q = rows[3]["double"]["queries"][2]
                q["fn"] = not q["fn"]
            return rows

        with patch.object(sig, "run_lua", side_effect=fault):
            result = replay.observe("GRAPH-08", sig, data)
            child, = replay.shrink("GRAPH-08", sig, data, result, 32)["reductions"]
        self.assertEqual(child["instance"]["samples"], [data["samples"][3]])
        self.assertEqual(child["result"]["checks"], 41)
        self.assertEqual(child["result"]["failures"], result["failures"])
