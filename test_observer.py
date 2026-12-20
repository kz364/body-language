import importlib.util
import unittest

from PIL import Image, ImageDraw


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs the mujoco extra")
class Measurements(unittest.TestCase):
    @staticmethod
    def frame(x):
        im = Image.new("RGB", (640, 480), "#203f60")
        d = ImageDraw.Draw(im)
        d.line((160, 292, 90, 171), fill="#ffd000", width=23)
        d.line((119, 158, 249, 83), fill="#ffd000", width=22)
        d.ellipse((x - 5, 225, x + 5, 235), fill="gray")
        return im

    def test_geometry(self):
        from observer import project

        p = project(self.frame(315))
        self.assertAlmostEqual(p["lower_deg"], 120, delta=2)
        self.assertAlmostEqual(p["upper_deg"], 30, delta=2)
        self.assertAlmostEqual(p["x"], 315, delta=2)
        self.assertAlmostEqual(p["y"], 230, delta=2)

    def test_pause(self):
        from observer import measure

        observations = measure([self.frame(x) for x in [315, 326, 326, 326, 326, 330]])
        self.assertEqual(
            observations["pauses"], [dict(start=0.2, end=0.8, seconds=0.6)]
        )

    def test_missing_and_wrong_size(self):
        from observer import measure, project

        blank = Image.new("RGB", (640, 480))
        self.assertFalse(measure([blank] * 4)["pauses"])
        self.assertTrue(all(v is None for v in project(blank).values()))
        with self.assertRaises(ValueError):
            project(blank.resize((320, 240)))
