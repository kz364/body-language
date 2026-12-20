"""Offline checks of the moves.json contract. Run: uv run python -m unittest test_moves"""
import json
import math
import tempfile
import unittest
from pathlib import Path

import moves

SQUARE = [[0.15, 0.0], [0.17, 0.0], [0.17, 0.02], [0.15, 0.02], [0.15, 0.0]]
TICK = [[0.2, -0.03], [0.2, -0.02]]


class MovesTest(unittest.TestCase):
    def setUp(self):
        self.moves, self.cfg = moves.plan([SQUARE, TICK])

    def test_each_stroke_is_travel_lower_draws_lift(self):
        kinds = [m["kind"] for m in self.moves]
        self.assertEqual(kinds, ["travel", "lower"] + ["draw"] * 4 + ["lift"]
                         + ["travel", "lower", "draw", "lift"])

    def test_positions_follow_strokes(self):
        draws = [m["to"][:2] for m in self.moves if m["kind"] == "draw" and m["stroke"] == 0]
        self.assertEqual(draws, SQUARE[1:])
        lift = self.cfg["lift_m"]
        for m in self.moves:
            self.assertEqual(m["to"][2], 0.0 if m["ends_on_paper"] else lift)

    def test_pauses_only_in_the_air(self):
        for m in self.moves:
            if m["starts_on_paper"]:
                self.assertFalse(m["pause_allowed"], m)
        self.assertTrue(all(m["pause_allowed"] for m in self.moves if m["kind"] in ("travel", "lower")))

    def test_timing_matches_speed_and_limits(self):
        d = next(m for m in self.moves if m["kind"] == "draw")
        self.assertAlmostEqual(d["nominal"], 0.02 / self.cfg["draw_speed"], places=3)
        for m in self.moves:
            self.assertTrue(0 < m["minimum"] <= m["nominal"] <= m["maximum"], m)

    def test_duplicate_points_and_dot_strokes_are_dropped(self):
        ms, _ = moves.plan([[[0.2, 0.0], [0.2, 0.0]], [[0.2, 0.0], [0.2, 0.0001], [0.21, 0.0]]])
        self.assertEqual([m["kind"] for m in ms], ["travel", "lower", "draw", "lift"])

    def test_export_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "moves.json"
            doc = moves.export([SQUARE, TICK], path, source="test")
            back = moves.load(path)
            self.assertEqual(back["moves"], doc["moves"])
            self.assertEqual(back["summary"]["strokes"], 2)
            self.assertAlmostEqual(back["summary"]["pen_down_m"], 0.09, places=4)
            bad = json.loads(path.read_text()); bad["moves"][-1]["pause_allowed"] = True
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                moves.load(path)

    def test_segments_for_communication(self):
        try:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from communication import schedule
        except ImportError:
            self.skipTest("communication.py not importable")
        doc = dict(moves=self.moves)
        segs = moves.to_segments(doc)
        self.assertEqual(len(segs), len(self.moves))
        nominal = schedule([s.timing for s in segs], [(s.timing.nominal, 0) for s in segs])
        self.assertEqual(len(nominal), len(segs))
        self.assertTrue(all(math.isfinite(s["seconds"]) for s in nominal))


if __name__ == "__main__":
    unittest.main()
