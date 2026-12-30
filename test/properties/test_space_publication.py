"""Mutation controls for SPACE-16, independent of any reviewed failures."""
from copy import deepcopy
import subprocess
import unittest
from unittest.mock import patch

from . import replay, space_publication as pub


def passing(data):
    rows = {}
    for s in data["samples"]:
        facts = pub.expected(s)
        trace = {}
        for key in ("before", "during", "after", "final"):
            trace[key] = {role: dict(members=key != "before", result=value != "none")
                          for role, value in facts[key]["visible"].items()}
        rows[s["id"]] = dict(facts=facts, trace=trace)
    return rows


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.data = pub.fixed()[pub.CODE]

    def observe(self, rows):
        with patch.object(pub, "run_lua", return_value=rows):
            return replay.observe(pub.CODE, pub, self.data)

    def test_failure_is_relative_to_the_commit_boundary(self):
        rows = passing(self.data)
        for phase in pub.PHASES:
            ok, failed = (rows[phase + suffix]["facts"] for suffix in ("-ok", "-fail"))
            self.assertEqual(ok["before"], failed["before"])
            self.assertEqual(ok["during"], failed["during"])
            self.assertNotEqual(ok["outcome"], failed["outcome"])
            self.assertEqual(ok["after"] == failed["after"], phase == "notify")
            self.assertEqual(failed["after"], failed["final"])
            self.assertEqual(failed["fresh"], failed["after"]["readers"])
            self.assertEqual(failed["fresh"]["via"], failed["cached"])
            self.assertEqual(failed["independent"]["value"], "Number")
        validation = rows["validate-fail"]["facts"]
        self.assertEqual(validation["callback"], dict(calls=1, own="Integer", argument="Integer"))
        self.assertEqual(validation["during"]["visible"], dict(source="none", instance="none"))
        self.assertEqual(validation["after"]["readers"]["via"],
                         dict(state="done", entered=1, replies=1, value="failed"))
        self.assertEqual(rows["notify-fail"]["facts"]["fresh"]["one"]["value"], "Integer")
        result = self.observe(rows)
        self.assertEqual(replay.comparisons(result), dict(checks=56, planned=56, failures=[]))

    def test_each_form_of_early_publication_or_missing_wakeup_is_visible(self):
        rows = passing(self.data)
        rows["merge-ok"]["facts"]["members"]["instance"] = 1
        rows["merge-fail"]["facts"]["after"]["readers"]["two"]["state"] = "waiting"
        rows["merge-fail"]["facts"]["fresh"]["via"]["replies"] = 0
        rows["validate-ok"]["facts"]["during"]["visible"]["instance"] = "Integer"
        rows["validate-fail"]["facts"]["callback"]["own"] = "none"
        rows["validate-fail"]["facts"]["cached"]["value"] = "Integer"
        rows["notify-fail"]["facts"]["final"]["visible"]["source"] = "none"
        rows["notify-fail"]["facts"]["outcome"] = "success"
        rows["notify-ok"]["facts"]["independent"]["replies"] = 2
        result = self.observe(rows)
        self.assertEqual({e["id"] for e in result["failures"]}, {
            "merge-ok/members", "merge-fail/after", "merge-fail/fresh", "validate-ok/during",
            "validate-fail/callback", "validate-fail/cached", "notify-fail/final",
            "notify-fail/outcome", "notify-ok/independent",
        })

    def test_observations_require_all_stages_and_typed_counts(self):
        rows = passing(self.data)
        broken = deepcopy(rows)
        del broken["merge-fail"]["facts"]["before"]["readers"]["one"]
        with self.assertRaises(ValueError):
            self.observe(broken)
        broken = deepcopy(rows)
        broken["validate-ok"]["trace"]["during"]["source"]["result"] = 1
        with self.assertRaises(ValueError):
            self.observe(broken)
        rows["notify-fail"]["facts"]["fresh"]["two"]["replies"] = True
        with self.assertRaises(ValueError):
            self.observe(rows)

    def test_invalid_phase_or_reordered_batch_never_reaches_lua(self):
        samples = self.data["samples"]
        for altered in ([], samples[::-1], samples[:1]*2, [dict(samples[0], fail=0)],
                        [dict(samples[0], phase="notify")], [dict(samples[0], callback="lua")]):
            with patch.object(pub, "run_lua") as host, self.assertRaises(ValueError):
                replay.observe(pub.CODE, pub, dict(self.data, samples=altered))
            host.assert_not_called()
        with patch.object(pub, "run_lua", side_effect=subprocess.TimeoutExpired("probe", 30)):
            with self.assertRaises(subprocess.TimeoutExpired):
                replay.observe(pub.CODE, pub, self.data)

    def test_reduction_preserves_initial_and_late_readers_together(self):
        def injected(script, batch, timeout):
            self.assertEqual(script, "space_publication.lua")
            self.assertEqual(timeout, 30)
            rows = passing(batch)
            if "validate-fail" in rows:
                facts = rows["validate-fail"]["facts"]
                facts["after"]["readers"]["one"]["value"] = "Integer"
                facts["cached"]["value"] = "Integer"
            return rows

        with patch.object(pub, "run_lua", side_effect=injected):
            original = replay.observe(pub.CODE, pub, self.data)
            child, = replay.shrink(pub.CODE, pub, self.data, original, 32)["reductions"]
        self.assertEqual(child["assertion"], "validate-fail")
        self.assertEqual(child["instance"]["samples"], [
            dict(id="validate-fail", phase="validate", fail=True)])
        self.assertEqual(child["result"]["failures"], original["failures"])
        self.assertEqual(len(original["failures"]), 2)
