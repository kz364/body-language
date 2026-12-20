import importlib.util
import unittest

from uncertainty import annotate, classify, interval


class Timing(unittest.TestCase):
    def test_uncertainty(self):
        self.assertEqual(interval(0.45, 20), [0.35, 0.55])
        self.assertEqual(classify(interval(1.05, 20), 1), "ambiguous")
        report = annotate(
            dict(samples=[], pauses=[dict(seconds=0.4), dict(seconds=1.0)]), 5
        )
        self.assertTrue(report["pauses"][0]["unresolved"])
        self.assertFalse(report["pauses"][1]["unresolved"])


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs mujoco extra")
class Camera(unittest.TestCase):
    def test_crop_and_duplicates(self):
        from PIL import Image, ImageDraw

        from sort_camera import Uncertain, detect

        im = Image.new("RGB", (200, 200))
        draw = ImageDraw.Draw(im)
        draw.rectangle((20, 20, 40, 40), fill="red")
        self.assertEqual(detect(im, "red")["center"], [30, 30])
        draw.rectangle((60, 60, 80, 80), fill="red")
        with self.assertRaises(Uncertain):
            detect(im, "red")

    def test_projection(self):
        from sort_camera import Uncertain, calibrate, project

        cfg = dict(
            fit=[[0, 0, 0, 0], [100, 0, 50, 0], [0, 100, 0, 50], [100, 100, 50, 50]],
            check=[[40, 40, 20, 20], [60, 60, 30, 30]],
            max_error_mm=3,
        )
        h, _ = calibrate(cfg)
        self.assertAlmostEqual(project(h, [30, 60])[1], 30)
        cfg["check"][0][2] = 42
        with self.assertRaises(Uncertain):
            calibrate(cfg)
