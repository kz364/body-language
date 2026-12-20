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

    def test_rua_batches(self):
        from planned_holds import batches
        from smiley import face
        cmds = plan(205, 0, 24, 82, 69.6, 9, "HI")
        jobs = batches(cmds, start_mm=[195, 0, 82], max_hold=1.2)
        self.assertEqual(len(jobs), 15)
        self.assertEqual([m for moves, _ in jobs for m in moves], [c["move"] for c in cmds])
        ink = [c["move"] for c in cmds if c["phase"] == "ink"]
        self.assertTrue(all("waypoints" not in m and m["at_seconds"] > 0 for m in ink))
        self.assertEqual([m["goal"]["position_mm"] for m in ink],
                         [[round(x, 3), round(y, 3), 69.6] for stroke in face(205, 0, 24)
                          for leg in stroke for x, y in leg[1:]])
