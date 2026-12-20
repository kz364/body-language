import unittest
from communication import Segment, Stroke, communicate, schedule, feedback


class Contract(unittest.TestCase):
    def test_drawing_control(self):
        strokes = [Stroke(1, 0.75, 1.25, True), Stroke(1, 0.9, 1.15)]
        self.assertEqual(
            schedule(strokes, [(0.8, 0.1), (1, 0)])[0],
            dict(seconds=0.8, pause_before=0.1),
        )
        for invalid in (
            [(1, 0)],
            [(1, 0), (1, 0.1)],
            [(1, 0.5), (1, 0)],
            [(0.4, 0), (1, 0)],
            [(float("nan"), 0), (1, 0)],
        ):
            with self.assertRaises(ValueError):
                schedule(strokes, invalid)

    def test_receiver_context(self):
        from types import SimpleNamespace
        from agents import context
        from communication import BOB_CONTEXT, TIMING_CONTEXT

        args = SimpleNamespace(
            message="M1", blind=False, backend="mujoco", vision="raw",
            frames=12, jobs=["drawing"], fps=10, level=2,
        )
        self.assertIn(TIMING_CONTEXT, BOB_CONTEXT)
        prompt = context(args, None, alice=False)
        self.assertIn(TIMING_CONTEXT, prompt)
        self.assertNotIn("ON means", prompt)
        self.assertIn("only through movement speed and pause", prompt)

    def test_light(self):
        self.assertEqual([feedback("ON"), feedback("OFF")], [1, 0])
        with self.assertRaises(ValueError):
            feedback("ON and a note")


class TimingHandoff(unittest.TestCase):
    def setUp(self):
        self.plan = [
            Segment(object(), Stroke(1, 0.8, 1.2, True)),
            Segment(object(), Stroke(1, 0.8, 1.2)),
        ]

    def test_only_durations_change(self):
        for message, expected in [("10", [1.1, 1]), ("01", [1, 1.1])]:
            result = communicate(self.plan, message)
            self.assertEqual([m.seconds for m in result], expected)
            for move, original in zip(result, self.plan, strict=True):
                self.assertIs(move.target, original.target)
                self.assertEqual(original.timing.nominal, 1)

    def test_policy_receives_only_timing_and_message(self):
        def policy(limits, message):
            self.assertEqual(limits, tuple(s.timing for s in self.plan))
            self.assertEqual(message, "hello")
            return [(1, 0.4), (1, 0)]

        result = communicate(self.plan, "hello", policy=policy)
        self.assertEqual(result[0].pause_before, 0.4)

    def test_invalid_policy(self):
        for proposal in [[(1, 0)], [(1, 0.41), (1, 0)], [(1, 0), (1, 0.1)]]:
            with self.assertRaises(ValueError):
                communicate(self.plan, "x", policy=lambda *_: proposal)
        for message in ("", "abc", "101"):
            with self.assertRaises(ValueError):
                communicate(self.plan, message)
