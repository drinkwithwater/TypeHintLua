"""Fault controls for INST-16. All fixtures are independent of checked-in gaps."""
from copy import deepcopy
import json
import subprocess
from unittest.mock import patch
import unittest

from . import inst_recovery as recovery, replay


CODE = "INST-16"


def passing(data):
    rows = {}
    for sample in data["samples"]:
        facts = json.loads(replay.canonical(recovery.expected(sample)))
        trace = dict(first=sample["order"][::-1], callbacks=2, pending=0)
        if sample["mode"] == "main":
            trace.update(links=dict(extra=0, missing=0), ticks=2, exit=facts["exit"],
                         requests=deepcopy(facts["initial"]))
        else:
            trace.update(early=deepcopy(facts["initial"]), initial=deepcopy(facts["initial"]),
                         retry=deepcopy(facts["retry"]))
        rows[sample["id"]] = dict(facts=facts, trace=trace)
    return rows


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.data = recovery.fixed()[CODE]

    def observe(self, rows):
        with patch.object(recovery, "run_lua", return_value=rows):
            return replay.observe(CODE, recovery, self.data)

    def test_shared_failure_and_mutual_wait_have_distinct_publication_contracts(self):
        rows = passing(self.data)
        for path in ("publish", "throw", "invalid", "mutual"):
            a = rows[path + "-ab"]["facts"]
            b = rows[path + "-ba"]["facts"]
            self.assertEqual(a, b)
            self.assertEqual(a["before"]["source"]["final"], path in ("publish", "mutual"))
            self.assertEqual(a["after"]["late"]["final"], path == "publish")
            self.assertEqual(a["retry"]["b2"]["answer"], recovery.ERRORS.get(path, "String"))
            self.assertEqual(a["independent"]["fresh"], dict(answer="False", count=1))
        result = self.observe(rows)
        self.assertEqual(replay.comparisons(result), dict(checks=80, planned=80, failures=[]))

    def test_notifications_diagnostics_and_task_completion_are_independent(self):
        rows = passing(self.data)
        rows["main-publish"]["facts"]["initial"]["a"]["count"] = 2
        rows["main-cancel"]["facts"]["notifications"] = 2
        rows["main-cancel"]["facts"]["exit"] = "resolved"
        rows["main-throw"]["facts"]["diagnostics"][0]["line"] = 2
        rows["main-throw"]["facts"]["fresh"] = "String"
        self.assertEqual({f["id"] for f in self.observe(rows)["failures"]},
                         {"main-publish/initial", "main-cancel/notifications", "main-cancel/exit",
                          "main-throw/diagnostics", "main-throw/fresh"})

    def test_false_publication_and_independent_key_pollution(self):
        rows = passing(self.data)
        rows["invalid-ab"]["facts"]["before"]["a"]["members"] = True
        rows["mutual-ba"]["facts"]["after"]["late"]["result"] = "Never"
        rows["throw-ab"]["facts"]["retry"]["original"]["count"] = 0
        rows["throw-ba"]["facts"]["independent"]["prior"]["answer"] = "String"
        rows["mutual-ab"]["facts"]["links"]["missing"] = 1
        self.assertEqual({f["id"] for f in self.observe(rows)["failures"]},
                         {"invalid-ab/before", "mutual-ba/after", "throw-ab/retry",
                          "throw-ba/independent", "mutual-ab/links"})

    def test_change_of_chain_length_does_not_fix_a_dead_dependency(self):
        results = []
        for depth in (1, 4):
            rows = passing(self.data)
            row = rows["throw-ab"]
            ans = dict(answer=f"dead@{depth}", count=0)
            row["facts"]["initial"]["a"] = ans
            row["trace"]["initial"]["a"] = ans
            observation = self.observe(rows)
            self.assertEqual(observation["trace"]["throw-ab"]["initial"]["a"]["answer"], f"dead@{depth}")
            failure, = observation["failures"]
            self.assertEqual(failure["actual"]["a"]["answer"], "dead")
            results.append(observation)
        self.assertNotEqual(results[0]["trace"], results[1]["trace"])
        self.assertEqual(replay.comparisons(results[0]), replay.comparisons(results[1]))

    def test_main_failure_and_cancel_must_finish_each_request_before_notification(self):
        rows = passing(self.data)
        for path, expected in (("cancel", "cancelled"), ("throw", recovery.ERRORS["throw"])):
            facts = rows["main-" + path]["facts"]
            for reply in facts["initial"].values():
                self.assertEqual(reply, dict(answer=expected, count=1))
            facts["initial"]["a"] = dict(answer="dead@2", count=0)
            facts["finishedBeforeNotification"] = False
            facts["links"]["pending"] = 1
        rows["main-throw"]["facts"]["exit"] = "rejected"
        self.assertEqual({f["id"] for f in self.observe(rows)["failures"]},
                         {"main-throw/exit"} | {f"main-{path}/{stage}" for path in ("cancel", "throw")
                                                for stage in ("finishedBeforeNotification", "links", "initial")})

    def test_legacy_replay_retains_its_original_comparison_count(self):
        rows = passing(self.data)
        rows["main-cancel"]["facts"]["finishedBeforeNotification"] = False
        self.assertEqual(self.observe(rows)["failures"][0]["id"], "main-cancel/finishedBeforeNotification")
        prior = dict(self.data, plan="shared-instance-recovery")
        with patch.object(recovery, "run_lua", return_value=rows):
            result = replay.observe(CODE, recovery, prior)
        self.assertEqual(replay.comparisons(result), dict(checks=72, planned=72, failures=[]))

    def test_truncated_forged_or_missing_evidence_never_passes(self):
        mutations = [
            ("main-cancel", "trace", "ticks", 1),
            ("main-throw", "trace", "exit", "unknown"),
            ("main-throw", "trace", "first", "aa"),
            ("mutual-ba", "trace", "callbacks", 17),
            ("invalid-ba", "trace", "pending", False),
            ("publish-ab", "trace", "early", {}),
            ("publish-ba", "facts", "independent", {}),
            ("throw-ab", "facts", "before", {}),
            ("main-cancel", "facts", "diagnostics", [{}]),
            ("main-throw", "facts", "notifications", True),
        ]
        for key, role, stage, value in mutations:
            rows = passing(self.data)
            rows[key][role][stage] = value
            with self.subTest(stage=stage), self.assertRaises(ValueError):
                self.observe(rows)
        rows = passing(self.data)
        del rows["throw-ab"]["facts"]["retry"]["b2"]
        with self.assertRaises(ValueError):
            self.observe(rows)
        rows = passing(self.data)
        rows["mutual-ab"]["trace"]["initial"]["a"]["answer"] = "dead@0"
        with self.assertRaises(ValueError):
            self.observe(rows)

    def test_unregistered_scheduler_changes_never_reach_the_probe(self):
        samples = self.data["samples"]
        for altered in ([], samples[::-1], samples[:1] * 2, [dict(samples[0], mode="main")],
                        [dict(samples[0], order="ba")], [dict(samples[0], path="cancel")],
                        [dict(samples[0], code="external")]):
            with patch.object(recovery, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe(CODE, recovery, dict(self.data, samples=altered))
            host.assert_not_called()
        with patch.object(recovery, "run_lua", side_effect=subprocess.TimeoutExpired("probe", 30)):
            with self.assertRaises(subprocess.TimeoutExpired):
                replay.observe(CODE, recovery, self.data)

    def test_shrinking_preserves_keys_and_both_event_directions(self):
        def fault(_, data, timeout):
            self.assertEqual(timeout, 30)
            rows = passing(data)
            if "mutual-ba" in rows:
                row = rows["mutual-ba"]["facts"]
                row["initial"]["a"]["count"] = 0
                row["retry"]["late"]["answer"] = "unfinished"
                row["links"]["extra"] = 1
            return rows

        with patch.object(recovery, "run_lua", side_effect=fault):
            got = replay.observe(CODE, recovery, self.data)
            child, = replay.shrink(CODE, recovery, self.data, got, 64)["reductions"]
        self.assertEqual(child["instance"]["samples"],
                         [dict(id="mutual-ba", path="mutual", mode="late", order="ba")])
        self.assertEqual(child["result"]["failures"], got["failures"])
        self.assertEqual(child["result"]["checks"], 7)
        self.assertEqual(len(got["failures"]), 3)
        self.assertEqual(set(child["result"]["trace"]), {"mutual-ba"})
