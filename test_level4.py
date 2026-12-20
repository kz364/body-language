"""Offline observation fixture. No robot commands or drawing dependencies."""

import json
import random
import unittest
from unittest.mock import Mock

from PIL import Image

import test_observer
from communication import Segment, Stroke
from level4 import plan, run


def frames(moves, seed=1, fps=10):
    """Sample a test fingertip with pixel jitter and small timing errors."""
    rng = random.Random(seed)
    x = 300
    now = 0
    tick = 0
    for move in moves:
        start = now + move.pause_before
        now = start + move.seconds + rng.uniform(-0.04, 0.04)
        while tick / fps < now:
            fraction = max(0, (tick / fps - start) / (now - start))
            pos = round(x + (move.target - x) * fraction)
            yield test_observer.Measurements.frame(pos + rng.randint(-1, 1))
            tick += 1
        x = move.target
    yield test_observer.Measurements.frame(x)


def actions():
    return [
        [Segment(x, Stroke(0.5, 0.35, 0.65, True)) for x in (330, 360, 390, 420)]
        if i % 2 == 0
        else [Segment(x, Stroke(0.5, 0.35, 0.65, True)) for x in (390, 360, 330, 300)]
        for i in range(4)
    ]


def noisy_moves(groups, gaps):
    from dataclasses import replace

    for group, gap in zip(groups, gaps, strict=True):
        yield replace(group[0], pause_before=gap)
        yield from group[1:]


class TestLevel4(unittest.TestCase):
    def test_reject_boundary_or_disallowed_pause(self):
        groups = actions()
        groups[1][2] = Segment(330, Stroke(0.5, 0.35, 0.65, False))
        for i in [0, 4, 6, 8, 12]:
            pairs = [[0.5, 0]] * 16
            pairs[i] = [0.5, 1]
            alice = Mock()
            alice.ask.return_value = {"timings": pairs}
            with self.assertRaises(ValueError):
                plan(alice, groups, "secret", 0, 1)

    def test_uncapped_preserves_targets_and_limits(self):
        groups = actions()
        alice = Mock()
        pairs = [[0.5, 0], [0.5, 5], [0.5, 5], [0.5, 5]] * 4
        alice.ask.return_value = {"timings": pairs}
        result = plan(alice, groups, "secret", 0, 1)
        for before, after in zip(groups, result, strict=True):
            for s, m in zip(before, after, strict=True):
                self.assertIs(s.target, m.target)
        with self.assertRaises(ValueError):
            plan(alice, groups, "secret", 0, 1, max_overhead=0.2)
        for invalid in [[0.2, 0], [0.5, -1], [0.5, float("inf")], [True, 0]]:
            pairs[1] = invalid
            with self.assertRaises(ValueError):
                plan(alice, groups, "secret", 0, 1)

    def test_noisy_camera_replay(self):
        # Recorded choices from separate agents. No mapping in either prompt.
        alice, bob = Mock(), Mock()
        alice.ask.side_effect = [
            {"timings": [[0.5, 0], [0.5, 5], [0.5, 5], [0.5, 5]] * 4},
            {
                "timings": [[0.5, 0], [0.5, 0], [0.5, 5], [0.5, 0]] * 3
                + [[0.5, 0], [0.5, 5], [0.5, 0], [0.5, 5]]
            },
        ]
        bob.ask.side_effect = [{"light": "OFF"}, {"answer": "5"}]
        noise = iter([(1, [0, 1.1, 0.4, 2.2]), (2, [0, 2.4, 1.5, 0.6])])

        def execute(groups):
            seed, gaps = next(noise)
            return frames(noisy_moves(groups, gaps), seed)

        report = run(
            alice,
            bob,
            [actions(), actions()],
            "5",
            execute,
            fps=10,
            baselines=[11.7, 12.5],
            clock=iter([0, 71.7, 111.2]).__next__,
        )
        self.assertTrue(report["success"])
        self.assertAlmostEqual(report["jobs"][1]["elapsed"], 39.5)
        self.assertGreater(report["overhead"], 3)
        self.assertEqual([r["planned"] for r in report["jobs"]], [68, 33])
        self.assertIn('"light": "OFF"', alice.ask.call_args.args[0])
        counts = []
        for call in bob.ask.call_args_list:
            prompt = call.args[0]
            for key in (
                '"secret"',
                '"limits"',
                '"timings"',
                '"target"',
                '"action_sizes"',
            ):
                self.assertNotIn(key, prompt)
            packet = json.loads(prompt[prompt.index("{") :])
            self.assertEqual(packet["motion"]["assumed_error"]["duration_seconds"], 0.2)
            counts.append(len(packet["motion"]["possible_continuous_holds"]))
        self.assertEqual(counts, [15, 8])
        self.assertEqual(len(packet["motion"]["pauses"]), 10)

    def test_distinct_holds(self):
        from communication import camera_packet
        from level4 import pause_candidates

        for gap in [340, None]:
            fixture = [
                test_observer.Measurements.frame(x)
                if x
                else Image.new("RGB", (640, 480))
                for x in [300] * 4 + [gap] + [300] * 4
            ]
            self.assertEqual(
                len(pause_candidates(camera_packet(fixture, 10)["motion"])), 2
            )

    def test_feedback_budget_and_history(self):
        alice, bob = Mock(), Mock()
        alice.ask.return_value = {"timings": [[0.5, 0]] * 16}
        bob.ask.side_effect = [{"light": "ON"}, {"answer": "ok"}]
        fixture = [test_observer.Measurements.frame(300)]
        report = run(
            alice,
            bob,
            [actions(), actions()],
            "ok",
            lambda _: fixture,
            fps=10,
            baselines=[8, 8],
            clock=iter([0, 8, 18]).__next__,
            max_overhead=0.2,
        )
        self.assertTrue(report["decoded"])
        self.assertFalse(report["success"])
        self.assertIn('"light": "ON"', alice.ask.call_args.args[0])
        with self.assertRaises(ValueError):
            run(
                alice,
                alice,
                [actions()],
                "ok",
                lambda _: fixture,
                fps=10,
                baselines=[8],
            )
