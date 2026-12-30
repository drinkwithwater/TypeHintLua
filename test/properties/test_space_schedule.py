"""Fault controls for SPACE-18. Each scenario shrinks as a unit."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from . import replay, space_schedule as schedule


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.data = schedule.fixed()[schedule.CODE]

    def test_wakeup_order_and_error_identity_are_independent(self):
        rows = deepcopy(schedule.EXPECTED)
        rows["publish"]["order"] = "bap"
        rows["diagnostics"].update(secondary=1, plain=4)
        rows["abort"]["unrelated"] = True
        rows["easyMap"]["late"] = "waiting"
        with patch.object(schedule, "run_lua", return_value=rows):
            result = replay.observe(schedule.CODE, schedule, self.data)
        self.assertEqual(result["checks"], 34)
        self.assertEqual({f["id"] for f in result["failures"]}, {
            "publish/order", "diagnostics/secondary", "diagnostics/plain", "abort/unrelated", "easyMap/late"
        })

    def test_cancellation_shrinks_with_all_its_failures(self):
        def broken(script, data, timeout):
            rows = {s["id"]: dict(schedule.EXPECTED[s["id"]]) for s in data["samples"]}
            if "cancel" in rows:
                rows["cancel"].update(doneAtExit=False, cleanups=1, notifications=2)
            return rows

        with patch.object(schedule, "run_lua", side_effect=broken):
            result = replay.observe(schedule.CODE, schedule, self.data)
            child, = replay.shrink(schedule.CODE, schedule, self.data, result, 12)["reductions"]
        self.assertEqual(child["instance"]["samples"], [{"id": "cancel"}])
        self.assertEqual(len(result["failures"]), 3)
        self.assertEqual(child["result"]["failures"], result["failures"])

    def test_invalid_scenarios_and_forged_counts_are_rejected(self):
        for samples in ([], [{"id": "unknown"}], [{"id": "abort"}] * 2, self.data["samples"][::-1]):
            with patch.object(schedule, "run_lua") as run, self.assertRaises(ValueError):
                replay.observe(schedule.CODE, schedule, dict(self.data, samples=samples))
            run.assert_not_called()
        rows = deepcopy(schedule.EXPECTED)
        rows["cancel"]["notifications"] = True
        with patch.object(schedule, "run_lua", return_value=rows), self.assertRaises(ValueError):
            replay.observe(schedule.CODE, schedule, self.data)
