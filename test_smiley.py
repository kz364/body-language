import unittest
from smiley import plan, preview
from shared_demo import read_text


class Tests(unittest.TestCase):
    def test_shape(self):
        plain = plan(205, 0, 24, 82, 73, 12)
        encoded = plan(205, 0, 24, 82, 73, 12, "HI")
        self.assertEqual([s["move"] for s in plain], [s["move"] for s in encoded])
        self.assertEqual(preview(plain).tobytes(), preview(encoded).tobytes())
        holds = [s["hold_after"] for s in encoded if s["hold_after"]]
        self.assertEqual(len(holds), 14)
        self.assertAlmostEqual(sum(holds), 7.8)
        self.assertEqual(
            read_text("".join("S" if h == 0.3 else "L" for h in holds)), "HI"
        )
        for s in encoded:
            if s["phase"] != "ink":
                self.assertEqual(s["hold_after"], 0)
        self.assertEqual(encoded[-1]["phase"], "lift")
