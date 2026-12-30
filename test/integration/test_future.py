"""ManagedCoroutine / Future contract in the embedded VM."""
from .process import IsolatedProcess, is_stage0


class FutureTests(IsolatedProcess):
    def test_future_tasks(self):
        result = self.run_fixture("future.lua")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, "unsupported\n" if is_stage0() else "future\n")
        self.observation = dict(status="PASS", expected="future", actual=result.stdout.strip())
