"""ManagedCoroutine / Future contract in the embedded VM."""
from .process import IsolatedProcess, is_stage0


class FutureTests(IsolatedProcess):
    def test_future_tasks(self):
        result = self.run_fixture("future.lua")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, "future\n")
        self.observation = dict(status="PASS", expected="future", actual=result.stdout.strip())

    def test_stackful_builders(self):
        result = self.run_fixture("stackful.lua")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, "no withoutYield\n" if is_stage0(self.exe) else "stackful\n")
        self.observation = dict(status="PASS", expected="stackful", actual=result.stdout.strip())
