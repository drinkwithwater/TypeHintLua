"""Hand-derived permissions and deliberately corrupted checker/store observations."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from . import graph_permissions as permissions, replay
from .graph_cases import cycle, I, S


def cases(*names):
    data = permissions.fixed()["GRAPH-09"]
    if names:
        data["samples"] = [s for s in data["samples"] if s["id"] in names]
    return data


def proof(name):
    return permissions.analyze(cases(name)["samples"][0])


def observer(script, data):
    """Only these small, manually tabulated cases participate in injection."""
    if script == "graph_permissions.lua":
        return {s["id"]: {t["name"]: permissions.simulate(s, t)[0] for t in s["traces"]}
                for s in data["samples"]}
    assert script == "graphs.lua"
    history = []
    for session in data["sessions"]:
        batch = {}
        for s in data["samples"]:
            conflict = s["id"] in ("Wn-Ri", "child-identity")
            assert conflict or s["id"] == "Wi-Rn"
            queries = []
            for direction in session["query"]:
                lr = direction == "lr"
                queries.append(dict(direction=direction, include=not conflict and not lr,
                                    overlap=not conflict, kind="empty" if conflict else "exact",
                                    payload="Never" if conflict else "left",
                                    cache="~" if conflict else "<" if lr else ">"))
            batch[s["id"]] = dict(left=s["left"], right=s["right"], cold="absent", same=False,
                                  first=session["first"], queries=queries)
        history.append(batch)
    return history


class PermissionModelTests(unittest.TestCase):
    def test_matrix_preserves_directions_and_independent_joint_contract(self):
        names = ("Wi", "Wn", "Ri", "Rn")
        # Rows are sources here. A read-only target never grants a write.
        for row, allowed, joint in zip(names, ("1011", "0101", "0011", "0001"),
                                      ("1011", "0101", "1011", "1111"), strict=True):
            for i, column in enumerate(names):
                a = proof(row + "-" + column)
                b = proof(column + "-" + row)
                self.assertEqual(a["rl"]["allowed"], allowed[i] == "1")
                self.assertEqual(a["rl"], b["lr"])
                self.assertEqual(a["joint"], joint[i] == "1")
                self.assertEqual(a["joint"], b["joint"])
                self.assertTrue(a["histories"]["same"]["equal"])
                self.assertFalse(a["histories"]["copy"]["equal"])
        self.assertEqual(proof("Ri-Wi")["rl"]["reason"], "missing-write")
        self.assertEqual(proof("Wi-Wn")["rl"]["reason"], "write")
        self.assertEqual(proof("read-cross")["relation"], "&")

    def test_forbidden_write_does_not_disprove_coexistence(self):
        safe = proof("Wi-Rn")
        self.assertTrue(safe["joint"])
        self.assertEqual(safe["histories"]["same"]["reason"], "field")
        self.assertEqual(proof("Rn-Wi")["histories"]["integer"]["reason"], "readonly")
        bad = proof("Wn-Ri")
        self.assertFalse(bad["joint"])
        self.assertTrue(bad["histories"]["same"]["permitted"])
        self.assertEqual(bad["histories"]["same"]["broken"]["right"], ["value"])
        self.assertIsNone(bad["histories"]["copy"]["broken"]["right"])
        self.assertTrue(proof("delete-ok")["joint"])
        self.assertEqual(proof("delete-forbidden")["histories"]["delete"]["reason"], "field")
        for name in ("delete-conflict", "mutable-edge"):
            self.assertEqual(proof(name)["conflicts"], {"left": ["next"]})

    def test_deep_failure_replaces_the_suffix_at_the_root(self):
        s, = cases("replace-conflict")["samples"]
        trace = next(t for t in s["traces"] if t["name"] == "conflict-left")
        self.assertEqual(trace["write"]["depth"], 0)
        self.assertEqual(trace["write"]["key"], "next")
        self.assertEqual(proof("replace-conflict")["conflicts"]["left"], ["next", "next", "value"])
        self.assertTrue(proof("replace-ok")["joint"])
        observed, evidence = permissions.simulate(s, trace)
        self.assertTrue(evidence["permitted"])
        self.assertEqual(observed["after"]["saved"], [2, 2])
        self.assertEqual(observed["after"]["cells"][0]["next"], 4)
        self.assertEqual(observed["after"]["cells"][4]["value"], 1.5)
        trace["cells"][4]["value"] = 1
        with self.assertRaisesRegex(ValueError, "separating write"):
            permissions.analyze(s)

    def test_root_identity_and_child_identity_are_separate(self):
        facts = proof("child-identity")["histories"]
        for name in ("shared", "separate"):
            self.assertFalse(facts[name]["equal"])
            self.assertTrue(facts[name]["permitted"])
        self.assertEqual(facts["shared"]["broken"]["right"], ["next", "value"])
        self.assertIsNone(facts["separate"]["broken"]["right"])

    def test_replay_rejects_changed_paths_and_unsupported_inputs(self):
        data = cases("child-identity")
        for key, value in (("depth", True), ("side", "right"), ("arg", "code()")):
            bad = deepcopy(data)
            bad["samples"][0]["traces"][3]["write"][key] = value
            with patch.object(permissions, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe("GRAPH-09", permissions, bad)
            host.assert_not_called()
        for bad in (dict(data, samples=data["samples"] * 2), dict(data, sessions=data["sessions"][:-1])):
            with self.assertRaises(ValueError):
                permissions.validate("GRAPH-09", bad)
        for graph in (cycle(S), cycle(I)):
            if graph["nodes"][0]["value"] == I:
                graph["nodes"][0]["fork"] = 1
            with self.assertRaisesRegex(ValueError, "outside numeric"):
                permissions.analyze(dict(data["samples"][0], left=graph))

    def test_lost_store_or_history_is_a_tool_error(self):
        data = cases("child-identity")
        for fault in ("snapshot", "trace", "reference", "repeat"):
            def broken(script, instance):
                result = observer(script, instance)
                if script == "graph_permissions.lua":
                    traces = result["child-identity"]
                    if fault == "snapshot":
                        del traces["shared"]["before"]["saved"]
                    elif fault == "trace":
                        del traces["separate"]
                    elif fault == "reference":
                        traces["shared"]["after"]["cells"][0]["next"] = True
                elif fault == "repeat":
                    result[1]["child-identity"]["queries"].pop()
                return result

            with self.subTest(fault=fault), patch.object(permissions, "run_lua", side_effect=broken):
                with self.assertRaises(ValueError):
                    replay.observe("GRAPH-09", permissions, data)

    def test_corruption_of_permission_and_identity_is_visible(self):
        data = cases("Wi-Rn", "Wn-Ri", "child-identity")

        def broken(script, instance):
            result = observer(script, instance)
            if script == "graph_permissions.lua":
                result["child-identity"]["shared"]["after"]["sameChild"] = False
            else:
                result[0]["Wi-Rn"]["queries"][0]["include"] = True
                result[1]["Wn-Ri"]["queries"][2]["overlap"] = True
            return result

        with patch.object(permissions, "run_lua", side_effect=broken):
            found = replay.observe("GRAPH-09", permissions, data)
        self.assertEqual({f["id"] for f in found["failures"]},
                         {"child-identity/store/shared", "Wi-Rn/0/0/lr", "Wn-Ri/1/2/lr"})

    def test_group_reduction_keeps_both_alias_controls_and_history(self):
        data = cases("Wi-Rn", "Wn-Ri", "child-identity")

        def broken(script, instance):
            result = observer(script, instance)
            if script == "graph_permissions.lua":
                if "child-identity" in result:
                    result["child-identity"]["shared"]["after"]["equal"] = True
            elif "child-identity" in result[1]:
                result[1]["child-identity"]["queries"][2]["cache"] = "="
            return result

        with patch.object(permissions, "run_lua", side_effect=broken):
            before = replay.observe("GRAPH-09", permissions, data)
            child, = replay.shrink("GRAPH-09", permissions, data, before, 32)["reductions"]
            self.assertEqual(child["instance"], cases("child-identity"))
            after = replay.observe("GRAPH-09", permissions, child["instance"])
            self.assertEqual(after["failures"], before["failures"])
            self.assertEqual(len(after["failures"]), 2)
