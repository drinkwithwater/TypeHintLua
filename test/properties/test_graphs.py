"""Independent answers and fault injection for the recursive graph suite."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from . import graph_model as model, graphs, replay, suite
from .graph_cases import cycle, finite_family, forked, pair, I, N, S


class RecursiveModelTests(unittest.TestCase):
    def test_every_cycle_needs_a_delayed_edge(self):
        self.assertFalse(model.instant_cycle({"A": [], "B": ["A"], "C": ["B", "A"]}))
        self.assertTrue(model.instant_cycle({"A": [], "B": ["A", "C"], "C": ["B"]}))
        self.assertTrue(model.instant_cycle({"A": ["A"]}))
        with self.assertRaises(ValueError):
            model.instant_cycle({"A": ["unbound"]})

    def test_different_periods_and_one_unfolding(self):
        a, b = cycle(I), cycle(I, I)
        unfolded = cycle(I, I, end=2)
        for src, dst in product((a, b, unfolded), repeat=2):
            self.assertTrue(model.subtype(src, dst)["holds"])
        self.assertNotEqual(a, b)
        self.assertTrue(model.subtype(b, cycle(N))["holds"])
        self.assertFalse(model.subtype(cycle(N), b)["holds"])

    def test_optional_conflict_disproves_inclusion_but_not_overlap(self):
        a, c = cycle(I), cycle(I, S)
        for src, dst, value in ((a, c, 42), (c, a, "tea")):
            result = model.subtype(src, dst)
            self.assertEqual(result["path"], ["next", "value"])
            tables = [{"value": 1, "next": 2}, {"value": value}]
            self.assertTrue(model.member(src, tables))
            self.assertFalse(model.member(dst, tables))
        self.assertEqual(model.common(a, c)["witness"], [{"value": 1}])
        a["nodes"][0]["optional"] = False
        self.assertEqual(model.common(a, c), {"witness": None, "conflict": ["next", "value"]})

    def test_finite_cyclic_values_need_valid_table_references(self):
        a = cycle(I, optional=False)
        self.assertEqual(model.common(a, a)["witness"], [{"value": 1, "next": 1}])
        for ref in (0, 2, 1.0, True, None, "1"):
            self.assertFalse(model.member(a, [{"value": 1, "next": ref}]))
        self.assertFalse(model.member(a, [{"value": 1.0, "next": 1}]))
        self.assertFalse(model.member(a, [{"value": True, "next": 1}]))
        self.assertTrue(model.member(a, [{"value": 42, "next": 1}]))

    def test_back_edge_does_not_discharge_a_sibling(self):
        a = forked(True)
        self.assertEqual(model.analyze(pair("shared", a, forked(False)))["relation"], "=")
        b = forked(False, True)
        self.assertEqual(model.common(a, b)["conflict"], ["fork", "value"])
        self.assertEqual(model.subtype(a, b)["path"], ["fork", "value"])
        witness = model.common(cycle(I), b)["witness"]
        self.assertTrue(model.member(b, witness))
        self.assertFalse(model.subtype(cycle(I), b)["holds"])

    def test_deep_disagreement_and_renumbering(self):
        a = cycle(I)
        b = cycle(*([I] * 19 + [S]))
        result = model.subtype(a, b)
        self.assertEqual(result["path"], ["next"] * 19 + ["value"])
        self.assertEqual(result["rounds"], 20)
        renamed = model.renumber(b, range(20, 0, -1))
        self.assertEqual(renamed["root"], 20)
        self.assertEqual(model.subtype(a, renamed), result)
        self.assertTrue(model.subtype(renamed, b)["holds"])

    def test_writable_slots_are_invariant_even_with_a_common_read(self):
        cell, wide = cycle(I, kind="Struct"), cycle(N, kind="Struct")
        self.assertTrue(model.subtype(cell, cycle(N))["holds"])
        self.assertFalse(model.subtype(cycle(I), cell)["holds"])
        self.assertFalse(model.subtype(cell, wide)["holds"])
        self.assertFalse(model.subtype(wide, cell)["holds"])
        self.assertTrue(model.common(cell, wide)["witness"])
        self.assertEqual(model.analyze(pair("cell", cell, wide))["relation"], "~")

    def test_exhaustive_family_matches_concrete_values(self):
        family = finite_family()
        self.assertEqual(len({replay.canonical(g["graph"]) for g in family}), 36)
        self.assertEqual(model.laws(family), dict(graphs=36, orderedPairs=1296, inclusions=150,
                                                equivalentPairs=60, chains=584, substitutions=2160))
        # An independent collection of concrete chains: stop, or point back
        # to any existing table. Cross-check both directions and witnesses.
        examples = []
        for n in range(1, 5):
            for payloads in product((1, "x"), repeat=n):
                for back in range(n + 1):
                    tables = [{"value": value, "next": j + 2} for j, value in enumerate(payloads)]
                    if back:
                        tables[-1]["next"] = back
                    else:
                        del tables[-1]["next"]
                    examples.append(tables)
        members = [{i for i, v in enumerate(examples) if model.member(g["graph"], v)} for g in family]
        for i, j in product(range(36), repeat=2):
            src, dst = family[i]["graph"], family[j]["graph"]
            self.assertEqual(model.subtype(src, dst)["holds"], members[i] <= members[j], (i, j))
            self.assertEqual(bool(model.common(src, dst)["witness"]), bool(members[i] & members[j]), (i, j))


def simulate(request):
    """Test double for corrupting a single field or session at a time."""
    sessions = []
    for plan in request["sessions"]:
        results = {}
        for sample in request["samples"]:
            relation = model.analyze(sample)["relation"]
            queries = []
            for direction in plan["query"]:
                q = graphs.expected_query(sample, relation, direction)
                if q["payload"] == "equivalent":
                    q["payload"] = "right"
                queries.append(q)
            row = dict(left=deepcopy(sample["left"]), right=deepcopy(sample["right"]),
                       same=False, cold="absent", first=plan["first"], queries=queries)
            if sample["union"]:
                row["union"] = {"=": ["left"], ">": ["left"], "<": ["right"]}.get(relation, ["left", "right"])
            results[sample["id"]] = row
        sessions.append(results)
    return sessions


class RecursiveAdapterTests(unittest.TestCase):
    def test_rejected_inputs_never_reach_a_host(self):
        for change in ("root", "edge", "id", "orphan", "repeat", "source", "empty"):
            data = graphs.generate(random.Random(527), 2, 3, 3)
            s = data["samples"][0]
            if change == "root":
                s["left"]["root"] = True
            elif change == "edge":
                s["right"]["nodes"][0]["next"] = 300
            elif change == "orphan":
                s["left"]["nodes"].append({"value": I, "next": 1, "optional": False})
            elif change == "id":
                s["id"] = "s0"
            elif change == "repeat":
                data["samples"][1]["id"] = "s1"
            elif change == "source":
                s["left"]["nodes"][0]["value"] = "untrusted()"
            else:
                data["samples"] = []
            with self.subTest(change=change), patch.object(graphs, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("GRAPH-07", graphs, data)
            host.assert_not_called()
        data = deepcopy(graphs.fixed()["GRAPH-01"])
        data["samples"][0]["source"] += "extra()"
        with patch.object(graphs, "check_source") as host, self.assertRaises(ValueError):
            replay.observe("GRAPH-01", graphs, data)
        host.assert_not_called()

    def test_wrong_payload_order_or_dropped_observation(self):
        data = graphs.fixed()["GRAPH-06"]
        request = graphs.request(data)
        self.assertEqual(len(request["sessions"]), 8)
        for fault in ("short", "missing", "readback", "order", "first", "waiting", "payload",
                      "identity", "stale", "shortcut", "empty"):
            actual = simulate(request)
            sample = actual[1]["strict"]
            if fault == "short":
                actual.pop()
            elif fault == "missing":
                sample["queries"].pop()
            elif fault == "readback":
                del sample["left"]["nodes"][0]["next"]
            elif fault == "order":
                sample["queries"].reverse()
            elif fault == "first":
                sample["first"] = "include"
            elif fault == "waiting":
                sample["queries"][0]["cache"] = None
            elif fault == "payload":
                sample["queries"][0]["payload"] = "right"
            elif fault == "identity":
                actual[0]["period"]["same"] = True
            elif fault == "stale":
                sample["queries"][2]["cache"] = "="
            elif fault == "shortcut":
                actual[0]["deep"]["queries"][0]["include"] = True
            else:
                actual[0]["deep"]["queries"][0]["overlap"] = False
            with self.subTest(fault=fault), patch.object(graphs, "run_lua", return_value=actual):
                if fault in ("short", "missing", "readback", "order", "first", "waiting"):
                    with self.assertRaises(ValueError):
                        replay.observe("GRAPH-06", graphs, data)
                else:
                    self.assertEqual(len(replay.observe("GRAPH-06", graphs, data)["failures"]), 1)

    def test_direction_and_union_controls(self):
        for code, key, field in (("GRAPH-04", "contravariance", "fn"),
                                 ("GRAPH-03", "short", "union")):
            data = graphs.fixed()[code]
            results = simulate(graphs.request(data))
            if field == "fn":
                results[0][key]["queries"][0]["fn"] ^= True
            else:
                results[0][key]["union"] = ["left"]
            with patch.object(graphs, "run_lua", return_value=results):
                self.assertEqual(len(replay.observe(code, graphs, data)["failures"]), 1)

        # Corrupt an entire consistent-looking answer. A missing exact
        # intersection and a mandatory back edge can both hide a real table.
        data = graphs.fixed()["GRAPH-03"]
        for name, wrong in (("short", "~"), ("self", "~"), ("sibling", "=")):
            results = simulate(graphs.request(data))
            results[0][name]["queries"][0] = graphs.expected_query({"wrap": "record"}, wrong, "lr")
            if wrong == "=":
                results[0][name]["queries"][0]["payload"] = "left"
            with self.subTest(name=name), patch.object(graphs, "run_lua", return_value=results):
                failures = replay.observe("GRAPH-03", graphs, data)["failures"]
                self.assertEqual([f["id"] for f in failures], [name + "/0/0/lr"])

    def test_state_gaps_are_exact_and_rollback_is_observable(self):
        original = graphs.fixed()["GRAPH-05"]
        actual = deepcopy(graphs.STATE)
        # Recreate the historical dead producer independently of the live gap list.
        actual["failure"].update(afterFailure="pending", firstOrphan=True, directOrphan=True,
                                 reverseOrphan=True, directFinished=False, reverseFinished=False)
        gap = dict(instance=original, observed=[dict(id="failure", expected=graphs.STATE["failure"],
                                                     actual=deepcopy(actual["failure"]))])
        with patch.object(graphs, "run_lua", return_value=actual):
            bad = replay.observe("GRAPH-05", graphs, original)
            self.assertEqual(suite.classify(original, bad["failures"], None), "REGRESSION")
            self.assertEqual(suite.classify(original, bad["failures"], gap), "KNOWN_GAP")
            actual["publication"]["pending"] = "absent"
            failures = replay.observe("GRAPH-05", graphs, original)["failures"]
            self.assertEqual(suite.classify(original, failures, gap), "REGRESSION")
            actual["publication"]["pending"] = "pending"
            actual["failure"] = dict(graphs.STATE["failure"], afterFailure="absent")
            self.assertEqual(replay.observe("GRAPH-05", graphs, original)["failures"], [])
            del actual["path"]["symmetric"]
            with self.assertRaises(ValueError):
                replay.observe("GRAPH-05", graphs, original)

    def check_child_replay(self, code, original, reduced, generation=None):
        registry = suite.registry()[0]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            parent = replay.save(dict(version=1, property=code, instance=original,
                                      generation=generation, result=replay.observe(code, graphs, original)), folder)
            for item in reduced["reductions"]:
                record = dict(version=1, property=code, instance=item["instance"], result=item["result"],
                              parent=parent.name, assertion=item["assertion"], generation=generation)
                loaded = replay.load_record(replay.save(record, folder), registry)
                if generation:
                    suite.check_batch(code, loaded["instance"], generation, True)
                self.assertEqual(replay.observe(code, graphs, loaded["instance"]), loaded["result"])

    def test_independent_reduction_retains_the_two_essential_graphs(self):
        data = dict(graphs.fixed()["GRAPH-02"], family=finite_family()[:4])

        def fault(_, request):
            result = simulate(request)
            for key in ("g1-g2", "g3-g4"):
                if key in result[0]:
                    result[0][key]["queries"][0]["include"] ^= True
            return result

        with patch.object(graphs, "run_lua", side_effect=fault):
            original = replay.observe("GRAPH-02", graphs, data)
            reduced = replay.shrink("GRAPH-02", graphs, data, original, 32)
            self.check_child_replay("GRAPH-02", data, reduced)
        self.assertEqual([[r["id"] for r in c["instance"]["family"]] for c in reduced["reductions"]],
                         [["g1", "g2"], ["g3", "g4"]])

    def test_generated_controls_survive_group_shrinking(self):
        data = graphs.generate(random.Random(1729), 3, 3, 3)
        seed = pair("s2", cycle(I, I, I, end=3), cycle(I, I, I, end=3), "param", True)
        data["samples"][1] = seed

        def fault(_, request):
            result = simulate(request)
            if "s2" in result[1]:
                result[1]["s2"]["queries"][2]["fn"] ^= True
            return result

        with patch.object(graphs, "run_lua", side_effect=fault):
            original = replay.observe("GRAPH-07", graphs, data)
            reduced = replay.shrink("GRAPH-07", graphs, data, original, 40)
            self.check_child_replay("GRAPH-07", data, reduced,
                                    dict(version=1, seed=1729, count=3, depth=3, width=3))
            child, = reduced["reductions"]
        sample, = child["instance"]["samples"]
        self.assertLess(len(replay.canonical(sample)), len(replay.canonical(seed)))
        self.assertEqual(model.fingerprint(seed), model.fingerprint(sample))
        self.assertEqual(child["result"]["failures"], original["failures"])
        self.assertEqual(child["result"]["checks"], 48)

    def test_reproducibility_and_declared_graph_budget(self):
        for depth, width in product((1, 4), repeat=2):
            data = graphs.generate(random.Random(819), 12, depth, width)
            self.assertEqual(data, graphs.generate(random.Random(819), 12, depth, width))
            graphs.validate("GRAPH-07", data)
            suite.check_batch("GRAPH-07", data, dict(count=12, depth=depth, width=width), False)
        with self.assertRaisesRegex(ValueError, "bounds"):
            suite.check_batch("GRAPH-07", data, dict(count=12, depth=1, width=1), False)
        with self.assertRaisesRegex(ValueError, "history"):
            graphs.validate("GRAPH-07", dict(data, sessions=data["sessions"][1:]))

    def test_replay_cannot_invent_missing_graph_assertions(self):
        registry, fixed, _ = suite.registry()
        record = dict(version=1, property="GRAPH-05", instance=fixed["GRAPH-05"],
                      result=dict(checks=2, planned=3, failures=[], blocked="lost query"))
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(ValueError):
            replay.load_record(replay.save(record, Path(temp)), registry)
        record["result"] = dict(checks=2, planned=2, failures=[])
        with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(ValueError, "graph queries"):
            replay.load_record(replay.save(record, Path(temp)), registry)
