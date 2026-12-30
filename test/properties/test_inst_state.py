"""Independent controls for INST-08 and INST-09, without importing gap records."""
from copy import deepcopy
import json
from unittest.mock import patch
import unittest

from . import inst_state as state, replay


def pretend(shape):
    if isinstance(shape, dict):
        return {key: pretend(value) for key, value in shape.items()}
    return {str: "Integer", int: 1, bool: False}[shape]


def passing(data):
    # The real host transmits independent JSON objects even for equal observations.
    return {s["id"]: dict(facts=json.loads(replay.canonical(state.expected(s))),
                          trace=pretend(state.trace_shape(s["kind"])))
            for s in data["samples"]}


class InstanceStateTests(unittest.TestCase):
    def setUp(self):
        self.histories, self.trials = state.fixed().values()

    def observe(self, data, rows):
        code = "INST-08" if data is self.histories else "INST-09"
        with patch.object(state, "run_lua", return_value=rows):
            return replay.observe(code, state, data)

    def test_creating_b_first_does_not_switch_the_projection(self):
        rows = passing(self.histories)
        for create in ("ab", "ba"):
            for order, expected in (("aba", "Integer"), ("bab", "String")):
                row = rows[create + "-" + order]["facts"]
                self.assertEqual(row["call1"]["first"], expected)
                self.assertNotEqual(row["call1"], row["call2"])
                self.assertEqual(row["swapped"], row["call2"])
                self.assertEqual(row["call3"], row["call1"])
        self.assertEqual(self.observe(self.histories, rows),
                         dict(checks=50, planned=50, failures=[],
                              trace={k: v["trace"] for k, v in rows.items()}))

    def test_observational_output_is_not_a_language_requirement(self):
        rows = passing(self.histories)
        rows["identity"]["trace"].update(identical="Integer", equivalent="String", structuralCalls=2)
        rows["ab-aba"]["trace"].update(sameRequest=True, sameResult=False)
        rows["mutable"]["trace"].update(sameKey="String", callsAfterRepeat=2, newTemplate="String")
        self.assertEqual(rows["mutable"]["facts"], dict(before=True, sameKey=True,
                                                        newKey=True, newTemplate=True))
        self.assertFalse(self.observe(self.histories, rows)["failures"])
        rows["mutable"]["facts"]["newKey"] = False
        rows["stable"]["facts"]["sameKey"] = "String"
        failures = self.observe(self.histories, rows)["failures"]
        self.assertEqual([f["id"] for f in failures], ["stable/sameKey", "mutable/newKey"])

    def test_bad_alias_argument_order_specialization_and_manager_are_visible(self):
        rows = passing(self.histories)
        rows["ba-aba"]["facts"]["call3"]["first"] = "String"
        rows["ab-bab"]["facts"]["swapped"]["second"] = "Integer"
        rows["identity"]["facts"]["equalOutputs"] = False
        rows["delayed"]["facts"]["repeatFn"]["result"] = "String"
        rows["environments"]["facts"]["result2"]["localType"] = "Integer"
        failures = self.observe(self.histories, rows)["failures"]
        self.assertEqual({f["id"] for f in failures}, {"ba-aba/call3", "ab-bab/swapped",
                         "identity/equalOutputs", "delayed/repeatFn", "environments/result2"})

    def test_callbacks_finish_or_fail_for_every_dependent(self):
        rows = passing(self.trials)
        self.assertEqual(self.observe(self.trials, rows),
                         dict(checks=44, planned=44, failures=[],
                              trace={k: v["trace"] for k, v in rows.items()}))
        for path, row in rows.items():
            facts = row["facts"]
            ok = path == "publish"
            answer = "Integer" if ok else state.ERRORS[path]
            self.assertEqual(facts["initial"], dict(first=answer, peer=answer))
            self.assertEqual(facts["retry"], dict(original=answer, direct=answer, alias=answer))
            self.assertEqual(facts["shared"], answer)
            self.assertEqual(facts["independent"], dict(stable="String", separate="Number", other="Integer"))
            self.assertEqual(facts["rebuilt"], "Integer")
            for result in facts["publication"].values():
                self.assertEqual(result, dict(members=ok, final=ok, result="Integer" if ok else "none"))

    def test_missing_terminal_results_and_false_publication_are_separate(self):
        rows = passing(self.trials)
        rows["publish"]["facts"]["initial"]["peer"] = "unfinished"
        rows["throw"]["facts"]["publication"]["first"]["result"] = "Never"
        rows["cycle"]["facts"]["links"]["extra"] = 1
        rows["invalid"]["facts"]["retry"]["direct"] = "other@1"
        rows["invalid"]["facts"]["shared"] = "unanswered"
        rows["invalid"]["facts"]["independent"]["separate"] = "dead@2"
        failures = self.observe(self.trials, rows)["failures"]
        self.assertEqual({f["id"] for f in failures}, {"publish/initial", "throw/publication", "cycle/links",
                         "invalid/retry", "invalid/shared", "invalid/independent"})

    def test_missing_or_invalid_traces_are_execution_errors(self):
        for problem in ("request", "phase", "unknown", "empty", "identity", "count", "counter", "missing"):
            rows = passing(self.trials)
            sample = rows["cycle"]
            if problem == "request":
                del sample["facts"]["retry"]["direct"]
            elif problem == "phase":
                del sample["facts"]["publication"]
            elif problem == "unknown":
                sample["facts"]["initial"]["peer"] = "dead@0"
            elif problem == "empty":
                del rows["throw"]
            elif problem == "identity":
                sample["trace"]["initial"]["owner"] = 1
            elif problem == "count":
                sample["trace"]["after"]["calls"] = -1
            elif problem == "counter":
                sample["facts"]["links"]["extra"] = False
            else:
                del sample["trace"]["after"]
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                self.observe(self.trials, rows)

    def test_altered_histories_and_foreign_control_never_reach_host(self):
        for code, original in state.fixed().items():
            samples = original["samples"]
            for tampered in ([], samples[::-1], samples[:1] * 2, [dict(samples[0], calls="BA")],
                             [dict(samples[0], path="external")], [dict(samples[0], command="anything")]):
                with self.subTest(code=code, data=tampered), patch.object(state, "run_lua") as host:
                    with self.assertRaises(ValueError):
                        replay.observe(code, state, dict(original, samples=tampered))
                    host.assert_not_called()
            with self.assertRaises(ValueError):
                state.validate(code, dict(original, plan="foreign-observation"))
        with self.assertRaises(ValueError):
            state.validate("INST-08", dict(self.histories, samples=[dict(id="mutable", kind="capture", mutate=1)]))

    def test_shrink_never_drops_a_dependent_or_an_iteration(self):
        def fault(_, data):
            rows = passing(data)
            if "cycle" in rows:
                row = rows["cycle"]["facts"]
                row["initial"]["first"] = "dead@2"
                row["retry"]["alias"] = "dead@3"
                row["links"]["extra"] = 1
            if "ab-aba" in rows:
                rows["ab-aba"]["facts"]["call3"]["first"] = "String"
            return rows

        for code, key, n in (("INST-08", "ab-aba", 6), ("INST-09", "cycle", 11)):
            data = state.fixed()[code]
            before = deepcopy(data)
            with self.subTest(code=code), patch.object(state, "run_lua", side_effect=fault):
                observation = replay.observe(code, state, data)
                child, = replay.shrink(code, state, data, observation, 20)["reductions"]
                self.assertEqual(data, before)
                self.assertEqual(child["instance"]["samples"], [s for s in data["samples"] if s["id"] == key])
                self.assertEqual(child["result"]["failures"], observation["failures"])
                self.assertEqual(child["result"]["checks"], n)
                self.assertEqual(replay.observe(code, state, child["instance"]), child["result"])
