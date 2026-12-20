import unittest
from types import SimpleNamespace
from unittest.mock import patch

from assigned import command, evaluate, execute, load, nominal
from sandbox import Sandbox


class AssignedTests(unittest.TestCase):
    def setUp(self):
        self.jobs = load(["jobs/north.json", "jobs/south.json"])
        self.args = SimpleNamespace(
            jobs=self.jobs, backend="sandbox", grid=40, radius=0.08, target=0.85
        )
        self.times = [nominal(job) for job in self.jobs]
        self.clock = 0

    def delay(self, seconds):
        self.clock += seconds

    def run_jobs(self, feedback=None):
        with (
            patch("assigned.time.monotonic", side_effect=lambda: self.clock),
            patch("assigned.time.sleep", side_effect=self.delay),
        ):
            return execute(self.args, Sandbox(), self.times, feedback)[0]

    def test_cannot_change_route(self):
        with self.assertRaises(ValueError):
            command(self.jobs[0], [[1, 0]], (0.5, 0.5))
        with self.assertRaises(ValueError):
            command(self.jobs[0], [[2, 0]] * 4, (0.5, 0.5))

    def test_pause_and_timing(self):
        base = self.run_jobs()
        self.times[0][1][1] = 0.6
        actual = self.run_jobs()
        self.assertAlmostEqual(actual["wall"], 8.6)
        self.assertAlmostEqual(actual["distance"], base["distance"])
        self.assertTrue(evaluate(actual, base))
        self.times[0][1][1] = 1
        actual = self.run_jobs()
        self.assertFalse(evaluate(actual, base))
        self.assertLess(actual["ratio"], 1.2)

    def test_between_jobs_counts(self):
        base = self.run_jobs()

        def feedback(i, frames):
            self.delay(2)
            return self.times[i]

        actual = self.run_jobs(feedback)
        self.assertFalse(evaluate(actual, base))
        self.assertAlmostEqual(actual["jobs"][1]["wall"], 6)
