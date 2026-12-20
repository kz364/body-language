import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw

from communication import Segment, Stroke
from level4 import RollingSession, pause_candidates
from pencil_camera import pencil_packet, shaft


def phone(y=720, other=False):
    frame = Image.new("RGB", (720, 1280), "white")
    d = ImageDraw.Draw(frame)
    d.rectangle((60, y - 9, 170, y + 9), fill="#bb1020")
    d.rectangle((50, 450, 62, 485), fill="#bb1020")
    if other:
        d.rectangle((70, 550, 180, 570), fill="#bb1020")
    return frame


class Rolling(unittest.TestCase):
    def test_course_corrections(self):
        alice, bob = Mock(), Mock()
        alice.ask.side_effect = [
            {"timings": [[0.4, 0]]},
            {"timings": [[0.5, 0], [0.6, 0.4]]},
            {"timings": [[0.5, 0]]},
        ]
        bob.ask.side_effect = [{"light": "OFF"}, {"answer": "7"}]
        session = RollingSession(alice, bob, "7", fps=10, observe=pencil_packet)
        timing = Stroke(0.5, 0.4, 0.6, True)
        first = session.next_action([Segment(object(), timing)])
        self.assertEqual(first[0].seconds, 0.4)
        corrected = object()
        second = session.next_action(
            [Segment(corrected, timing), Segment(object(), timing)]
        )
        self.assertIs(second[0].target, corrected)
        self.assertNotIn('"secret"', alice.ask.call_args.args[0])
        bob.ask.assert_not_called()
        self.assertEqual(session.finish_job([phone()] * 4, final=False), "OFF")
        session.next_action([Segment(object(), timing)])
        self.assertIn('"light": "OFF"', alice.ask.call_args.args[0])
        self.assertEqual(session.finish_job([phone()] * 4, final=True), "7")
        with self.assertRaises(RuntimeError):
            session.next_action([Segment(object(), timing)])

    def test_phone(self):
        self.assertEqual(shaft(phone()), (720, 604))
        self.assertEqual(shaft(phone(other=True)), (None, None))
        blank = Image.new("RGB", (720, 1280))
        m = pencil_packet([phone()] * 4 + [blank] + [phone()] * 4, 10)["motion"]
        self.assertEqual(m["missing_samples"], 1)
        self.assertEqual(len(pause_candidates(m)), 2)
