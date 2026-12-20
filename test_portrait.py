"""Offline tests. Intercept every RUA invocation, including previews."""
import contextlib
import io
import json
import math
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import shared_demo

SIM = Path(__file__).parent / "rua-sim"
with patch.object(sys, "path", [str(SIM), *sys.path]):
    import portrait_calibration as pc
    import timing_code as tc


class Done(Exception):
    pass


class Portrait(unittest.TestCase):
    def test_height_and_pose(self):
        height = pc.load(pc.ARM)
        self.assertAlmostEqual(height(247, -7), 73.4)
        self.assertAlmostEqual(height(249, 15), 73.6)
        for x in range(225, 321):
            for y in range(-32, 33):
                self.assertTrue(73.3 <= height(x, y) <= 78.8)
        for point in [(201, 0), (321, 0), (247, 33), (math.nan, 0)]:
            with self.assertRaises(ValueError):
                height(*point)
        with self.assertRaises(ValueError):
            pc.load("other")
        with patch.object(Path, "read_text", return_value="truncated"):
            with self.assertRaises(ValueError):
                pc.load(pc.ARM)
        pose = pc.pose(247, 0, pc.UP)
        self.assertAlmostEqual(pose["position_mm"][0], 247 - 71*math.sin(math.radians(20)))
        self.assertAlmostEqual(math.hypot(*pose["orientation"]["quaternion"]), 1)

    def test_reversals(self):
        a, b, c = (230, 2), (240, 0), (235, 5)
        self.assertEqual(list(pc.inward([a,b,c])), [[b,a], [b,c]])

    def test_decoders(self):
        self.assertEqual(tc.STOP, shared_demo.STOP)
        self.assertNotIn(tc.STOP, tc.BY_PATTERN)
        for msg in [None, "", "   "]:
            self.assertEqual(tc.message_or_default(msg), "HI")
        word = tc.symbols("Hi") + tc.symbols("Z") + "L"
        self.assertEqual(shared_demo.read_text(word), "HI")
        d = tc.Decoder(settling=0.4)
        d.pauses = [{"seconds": 0.4 + (tc.SHORT if s == "S" else tc.LONG)} for s in word]
        with patch.object(d, "_interior", return_value=True):
            result = d.read()
        self.assertEqual(result["text"], "HI")
        self.assertTrue(result["ended"])
        self.assertEqual(result["pattern"], word[:21])

    def planner(self, *args):
        self.jobs, self.waits = [], []
        def intercept(cmd, **kwargs):
            data = json.loads(kwargs["input"])
            if cmd[1] == "preview-pose":
                answer = {"status":"projected", "projection":{"outcome":{"within_tolerance":True}}}
                return SimpleNamespace(returncode=0, stdout=json.dumps(
                    {"results":[{"answer":answer} for _ in data["poses"]]}))
            self.assertEqual(cmd[1:3], ["job", "run"])
            if cmd[-1] == "Look at the drawing":
                raise Done
            self.jobs.extend(s["arms"][pc.ARM] for s in data["steps"])
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp)/"draw_strokes.py"
            shutil.copyfile(SIM/script.name, script)
            design = Path(tmp)/"lines.json"
            design.write_text(json.dumps([[[0,0],[0.15,0.1],[0,0.05]]]))
            with (patch.dict(os.environ, RUA_ARM=pc.ARM, RUA_CLI="NO_HARDWARE"),
                  patch.object(sys, "argv", [str(script),str(design),*args]),
                  patch("subprocess.run", side_effect=intercept),
                  patch("time.sleep", side_effect=self.waits.append),
                  contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
                runpy.run_path(str(script))

    def test_defaults_and_custom(self):
        for extra, msg in [([], "HI"), (["--message","A"], "A")]:
            with self.assertRaises(Done):
                self.planner("--paper", "150", "draw", *extra)
            self.assertEqual([v for v in self.waits if v], [
                tc.SHORT if s == "S" else tc.LONG for s in tc.symbols(msg)])
            self.assertEqual(self.jobs[0]["goal"]["position_mm"][2], pc.UP)
            for job in self.jobs:
                self.assertIn("quaternion", job["goal"]["orientation"])
                self.assertGreaterEqual(job["goal"]["position_mm"][2], 73.3)

    def test_no_dispatch(self):
        for args in [("--area","170","200","draw"), ("--paper","150","draw","--press","0.8"),
                     ("--paper","150","marks"), ("--profile","upright","--paper","150","draw"),
                     ("--paper","150","draw","--message","A"*100)]:
            with self.assertRaises(SystemExit) as exc:
                self.planner(*args)
            self.assertNotEqual(exc.exception.code, 0)
            self.assertFalse(self.jobs)
