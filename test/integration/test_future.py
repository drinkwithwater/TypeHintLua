"""ManagedCoroutine / Future contract in the embedded VM."""
from .process import IsolatedProcess


class FutureTests(IsolatedProcess):
    def test_future_tasks(self):
        result = self.run_fixture("future.lua")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, "future\n")
        self.observation = dict(status="PASS", expected="future", actual=result.stdout.strip())
