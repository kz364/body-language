"""Offline tests. Intercept every RUA invocation, including previews."""
import csv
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
    import portrait_execution as pe
    import phone_frame_replay
    import stroke_packets as packets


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

    def test_phone_does_not_invent_missing_symbols(self):
        text, ended, word = phone_frame_replay.replay(sorted((SIM.parent/"run/logo").glob("phone-*.csv")))
        self.assertEqual((text, ended, len(word)), ("I? THI", False, 42))

    def test_recorded_lifts_and_contact(self):
        rejected = []
        with (SIM.parent/"run/logo/measurements.csv").open() as f:
            for row in csv.DictReader(f):
                measured = [float(row[f"tool_{k}_mm"]) for k in "xyz"]
                target = [float(row[f"goal_{k}_mm"]) for k in "xyz"]
                try:
                    pe.check_position(measured, target)
                except ValueError:
                    rejected.append((row["take"], row["batch"]))
        self.assertIn(("05", "53"), rejected)
        self.assertIn(("06", "2"), rejected)
        self.assertIn(("07", "1"), rejected)
        self.assertIn(("08", "6"), rejected)
        self.assertNotIn(("05", "1"), rejected)

    def test_lift_and_grip(self):
        pe.check_position([245, 0, 86], [245, 0, pc.UP])
        for z in [84.73, math.nan]:
            with self.assertRaises(ValueError):
                pe.check_position([245, 0, z], [245, 0, pc.UP])
        with self.assertRaises(ValueError):
            pe.measured([])
        with self.assertRaises(ValueError):
            pe.measured([dict(arm=pc.ARM, mode="holding", active_command=None,
                              fault=None, active_trip=None, interlocks=[], recovery_issue=None,
                              gripper_opening=0.02)])

    def test_drift_stops_before_pause_and_no_replay(self):
        with self.assertRaisesRegex(SystemExit, "tool error"):
            self.planner("--paper", "150", "draw", drift=True)
        self.assertFalse(self.waits)
        self.assertEqual(self.dispatches, 2)

    def planner(self, *args, drift=False):
        self.jobs, self.waits = [], []
        self.dispatches = 0
        def intercept(cmd, **kwargs):
            if cmd[1] == "state":
                xyz = self.jobs[-1]["goal"]["position_mm"] if self.jobs else [220,0,pc.UP]
                if drift and self.dispatches >= 2: xyz = [*xyz[:2], xyz[2]-9.5]
                arm = dict(arm=pc.ARM, mode="holding", active_command=None, fault=None,
                           active_trip=None, interlocks=[], recovery_issue=None,
                           gripper_opening=0.0466, tool={"position":[v/1000 for v in xyz]})
                return SimpleNamespace(returncode=0, stdout=json.dumps({"arms":[arm]}))
            data = json.loads(kwargs["input"])
            if cmd[1] == "preview-pose":
                answer = {"status":"projected", "projection":{"outcome":{"within_tolerance":True}}}
                return SimpleNamespace(returncode=0, stdout=json.dumps(
                    {"results":[{"answer":answer} for _ in data["poses"]]}))
            self.assertEqual(cmd[1:3], ["job", "run"])
            if cmd[-1] == "Look at the drawing":
                raise Done
            self.dispatches += 1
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

    def test_checkpoint_advances_only_after_verified_lift(self):
        args = ("--paper", "150", "draw", "--packet-state", "demo")
        with patch.object(packets.Transmission, "save", autospec=True) as save:
            with self.assertRaises(SystemExit):
                self.planner(*args, drift=True)
            self.assertFalse(any(c.args[1] for c in save.call_args_list))
        committed = []
        original = packets.Transmission.save
        def save(tx, count):
            original(tx, count)
            committed.append(count)
        with patch.object(packets.Transmission, "save", save):
            with self.assertRaises(Done):
                self.planner(*args)
        self.assertEqual(committed, [0, 1, 2])
        self.assertEqual(len(self.waits), 30)

    def test_defaults_and_custom(self):
        for extra, msg in [([], "HI"), (["--message","A"], "A")]:
            with self.assertRaises(Done):
                self.planner("--paper", "150", "draw", *extra)
            self.assertEqual([v for v in self.waits if v], [
                tc.SHORT if s == "S" else tc.LONG for s in tc.symbols(msg)])
            self.assertEqual(self.jobs[0]["goal"]["position_mm"][2], pc.UP)
            for job in self.jobs:
                self.assertNotIn("at_seconds", job)
                self.assertTrue(all("at_seconds" not in w for w in job.get("waypoints",[])))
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
