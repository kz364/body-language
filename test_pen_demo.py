"""Offline contracts for the simulated side camera and ink."""
import unittest
from types import SimpleNamespace

import numpy as np

from pen_observer import band_center, observe, stationary_stop
from pen_scene import pen_pose


class NibTests(unittest.TestCase):
    def test_lift_and_contact_depend_on_reach(self):
        frame = SimpleNamespace(xpos=np.array([.2, 0., .067]),
                                xmat=np.diag([1., -1., -1.]))
        _, _, tip, gap = pen_pose(frame, .064)
        self.assertAlmostEqual(gap, .003)
        self.assertAlmostEqual(tip[2], .003)
        _, _, tip, gap = pen_pose(frame, .0685)
        self.assertAlmostEqual(gap, -.0015)
        self.assertAlmostEqual(tip[2], 0)

    def test_tilt_changes_contact(self):
        angle = np.radians(20)
        c, s = np.cos(angle), np.sin(angle)
        frame = SimpleNamespace(xpos=np.array([.2, 0., .067]),
                                xmat=np.array([[c, 0., s], [0., -1., 0.], [s, 0., -c]]))
        _, _, tip, gap = pen_pose(frame)
        self.assertGreater(gap, 0)
        self.assertGreater(tip[0], .2)


class PhoneTests(unittest.TestCase):
    def test_lowering_does_not_signal(self):
        coords = [(500, v) for v in range(400, 359, -4)]
        coords.extend([(500, 360)] * 7)
        coords.extend((x, 360) for x in range(504, 541, 4))
        coords.extend([(540, 360)] * 6)
        coords.extend((x, 360) for x in range(544, 581, 4))
        rows = np.array([(i / 10, x, z) for i, (x, z) in enumerate(coords)])
        result = observe(rows)
        self.assertEqual(result["pattern"], "S")
        self.assertIsNone(result["text"])
        with self.assertRaises(ValueError):
            observe(np.delete(rows, 8, axis=0))

    def test_rejects_slow_motion_on_either_side(self):
        for direction in (1, -1):
            for v in ([0, 1, 2, 3, 4, 4, 4, 4, 4, 8, 12, 16, 20],
                      [0, 4, 8, 12, 16, 16, 16, 16, 16, 17, 18, 19, 20]):
                x = np.array(v) * direction
                self.assertFalse(stationary_stop(np.c_[x, np.zeros_like(x)], 4, 8))

    def test_slow_drift_during_apparent_hold(self):
        # Identical nib pixels during both trials. Only the band moves.
        x = np.r_[np.arange(480, 500, 4), np.full(7, 500), np.arange(504, 528, 4)]
        t = 12 + np.arange(len(x)) / 10
        rows = np.c_[t, x, np.full(len(x), 360)]
        grip = rows[:, 1:] + [0, 200]
        grip[5:12, 0] += np.array([0, .1, -.1, .2, 0, -.2, 0])
        self.assertEqual(observe(rows, grip=grip)["pattern"], "S")
        grip[5:12, 0] = 500 + np.arange(7) * .45
        self.assertEqual(observe(rows, grip=grip)["pattern"], "")
        with self.assertRaises(ValueError):
            observe(rows, grip=grip[:-1])

    def test_band_center_and_lost_band(self):
        from PIL import Image, ImageDraw
        frame = Image.new("RGB", (720, 1280), "white")
        with self.assertRaises(ValueError):
            band_center(frame)
        ImageDraw.Draw(frame).rectangle((550, 590, 559, 609), fill=(10, 130, 50))
        np.testing.assert_allclose(band_center(frame), [599.5, 554.5])

    def test_unexpected_stall_stays_ambiguous(self):
        x = np.r_[np.arange(480, 500, 4), np.full(49, 500), np.arange(504, 528, 4)]
        rows = np.c_[np.arange(len(x)) / 10, x, np.full(len(x), 360)]
        self.assertEqual(observe(rows)["pattern"], "?")
