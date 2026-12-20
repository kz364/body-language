import unittest

from baseline import decode, encode, sweep
from sandbox import Sandbox


class SandboxTests(unittest.TestCase):
    def test_all_digits_pixels(self):
        for trail in (False, True):
            for digit in "0123456789":
                frames = Sandbox(trail=trail).move(encode(digit))
                self.assertEqual(len(frames), 5)
                self.assertEqual(decode(frames[-1]), digit)
                self.assertEqual(frames[-1].info, {})

    def test_sweep(self):
        for radius in (.05, .08, .12, .5):
            sim = Sandbox(radius=radius)
            sim.move(sweep(radius))
            self.assertEqual(sim.coverage, 1.)
            self.assertAlmostEqual(sim.duration, sim.distance)

    def test_subframe_swept_path(self):
        sim = Sandbox(grid=10, radius=.05, fps=1)
        frames = sim.move([[0, .5, .01], [1, .5, .01]])
        self.assertEqual(len(frames), 1)
        self.assertEqual(sim.covered, {(i, j) for i in range(10) for j in [4, 5]})
        self.assertEqual(sim.distance, 1.5)
        sim.move([[1, .5, 1]])
        self.assertEqual(sim.distance, 1.5)
        self.assertAlmostEqual(sim.duration, 1.02)

    def test_cadence_and_position(self):
        sim = Sandbox(fps=4, trail=False)
        frames = sim.move([[.5, 1, .5], [.5, 0, .6]])
        self.assertEqual(len(frames), 5)
        self.assertEqual(frames[1].getpixel((128, 10)), (255, 117, 52))
        self.assertEqual(frames[-1].getpixel((128, 245)), (255, 117, 52))

    def test_invalid_batch_atomic(self):
        for bad in [[-1, 0, 1], [1, 1, float("nan")], [0, 1, 0]]:
            sim = Sandbox()
            with self.assertRaises(ValueError):
                sim.move([[0, 0, 1], bad])
            self.assertEqual(sim.path, [(.5, .5)])
