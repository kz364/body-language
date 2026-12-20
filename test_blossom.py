import unittest
from blossom import plan
from planned_holds import batches
from shared_demo import read_text


class Blossom(unittest.TestCase):
    def test_logo(self):
        args = (204, 0, 50, 82, 69.6)
        plain = plan(*args)
        encoded = plan(*args, "is this agi")
        self.assertEqual([m["move"] for m in encoded], [m["move"] for m in plain])
        self.assertEqual(sum(m["phase"] == "lift" for m in encoded), 6)
        jobs = batches(encoded, start_mm=[204, 0, 82], max_hold=1.2)
        self.assertEqual(len(jobs), 78)
        self.assertEqual(read_text("".join({.3:"S", 1.2:"L"}[t] for _, t in jobs if t)),
                         "IS THIS AGI")
        for m in encoded:
            x, y, z = m["move"]["goal"]["position_mm"]
            self.assertTrue(179 <= x <= 229 and abs(y) <= 26 and 69.6 <= z <= 82)

    def test_insufficient_space(self):
        with self.assertRaises(ValueError):
            plan(204, 0, 20, 82, 69.6, "IS THIS AGI")
