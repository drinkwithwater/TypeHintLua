"""Fault injection for GRAPH-10, independently of any known-gap records."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from . import graph_recovery as recovery, replay


CODE = "GRAPH-10"


def passing(data):
    return {s["id"]: recovery.expected(s) for s in data["samples"]}


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.data = recovery.fixed()[CODE]

    def observe(self, results):
        with patch.object(recovery, "run_lua", return_value=results):
            return replay.observe(CODE, recovery, self.data)

    def test_success_failure_and_cancel_have_distinct_targets(self):
        rows = passing(self.data)
        self.assertEqual(self.observe(rows), dict(checks=48, planned=48, failures=[]))
        for order in ("ab", "ba"):
            healthy, broken = rows["publish-" + order], rows["cycle-" + order]
            self.assertEqual(healthy["retries"], {"ab-include": "yes", "ba-include": "no",
                                                 "ab-overlap": "yes", "ba-overlap": "yes"})
            self.assertEqual(broken["retries"], dict.fromkeys(healthy["retries"], "cycle"))
            self.assertEqual(broken["initial"], {"owner": "cycle", "peer": "cycle"})
            self.assertEqual(broken["shared"], {"result": "cycle", "published": "none"})
            self.assertEqual(broken["independent"]["rebuilt"], ">")
        self.assertEqual(rows["cancel"]["callbacks"], 1)
        self.assertEqual(rows["cancel"]["result"], "interrupt by cancelSchedule()")

    def test_partial_or_edited_scenarios_never_reach_host(self):
        samples = self.data["samples"]
        for subset in ([], samples[::-1], samples[:1] * 2, [dict(samples[0], order="ba")],
                       [dict(samples[0], retries=["ab-include"])], [dict(samples[-1], command="run")]):
            with self.subTest(subset=subset), patch.object(recovery, "run_lua") as host:
                with self.assertRaises(ValueError):
                    replay.observe(CODE, recovery, dict(self.data, samples=subset))
                host.assert_not_called()

    def test_missing_traces_are_not_semantic_failures(self):
        for change in ("session", "stage", "request", "type", "status", "relation", "counter"):
            rows = passing(self.data)
            failed = rows["cycle-ab"]
            if change == "session":
                del rows["publish-ba"]
            elif change == "stage":
                del failed["links"]
            elif change == "request":
                del failed["retries"]["ba-include"]
            elif change == "type":
                rows["cancel"]["callbacks"] = True
            elif change == "status":
                failed["initial"]["owner"] = "unknown"
            elif change == "relation":
                failed["final"]["ab"] = "unknown"
            else:
                failed["links"]["missing"] = -1
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.observe(rows)

    def test_no_published_answer_does_not_prove_recovery(self):
        # No orphaned direct waiter is necessary for recovery to fail.
        rows = passing(self.data)
        failed = rows["cycle-ba"]
        self.assertEqual(failed["final"]["ab"], "none")
        failed["initial"]["owner"] = "unfinished"
        failed["retries"]["ba-overlap"] = "no"
        failed["shared"]["result"] = "dead@3"
        failed["links"].update(extra=1, staleSet=True)
        result = self.observe(rows)
        self.assertEqual([f["id"] for f in result["failures"]],
                         ["cycle-ba/initial", "cycle-ba/retries", "cycle-ba/shared", "cycle-ba/links"])

    def test_detect_unsafe_publication_and_dropped_controls(self):
        rows = passing(self.data)
        rows["cycle-ab"]["final"]["ab"] = "~"
        rows["cycle-ab"]["independent"]["beforePair"] = "none"
        rows["cycle-ab"]["guard"]["waiters"] = 1
        rows["publish-ba"]["enter"]["peer"] = False
        rows["publish-ba"]["dependency"] = False
        rows["cancel"]["callbacks"] = 2
        rows["cancel"]["fresh"] = False
        self.assertEqual({f["id"] for f in self.observe(rows)["failures"]}, {
            "cycle-ab/final", "cycle-ab/independent", "cycle-ab/guard", "publish-ba/enter",
            "publish-ba/dependency", "cancel/callbacks", "cancel/fresh"})

    def test_reduction_preserves_the_whole_failure_sequence(self):
        def simulate(_, data):
            rows = passing(data)
            if "cycle-ab" in rows:
                rows["cycle-ab"]["initial"]["peer"] = "dead@1"
                rows["cycle-ab"]["retries"]["ab-include"] = "dead@1"
            return rows

        before = deepcopy(self.data)
        with patch.object(recovery, "run_lua", side_effect=simulate):
            observed = replay.observe(CODE, recovery, self.data)
            reduced = replay.shrink(CODE, recovery, self.data, observed, 16)
            self.assertEqual(self.data, before)
            child, = reduced["reductions"]
            self.assertEqual(child["assertion"], "cycle-ab")
            self.assertEqual(child["instance"]["samples"], [before["samples"][2]])
            self.assertEqual(child["result"]["failures"], observed["failures"])
            self.assertEqual(replay.observe(CODE, recovery, child["instance"]), child["result"])
