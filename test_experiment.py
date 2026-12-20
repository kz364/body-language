import json
import sys
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from baseline import sweep
from experiment import main
from inspection import masked
from sandbox import Sandbox


class Tests(unittest.TestCase):
    def test_mask(self):
        s = Sandbox()
        path, problems = masked(s, sweep(0.08) + [[0.5, 0.5, 4]], 0.85)
        s.move(path)
        self.assertFalse(problems)
        self.assertAlmostEqual(s.duration, s.distance)
        self.assertTrue(0.85 <= s.coverage < 0.86)
        self.assertLess(len(path), 15)
        self.assertTrue(masked(Sandbox(), [[0.5, 0.5, 1]], 0.85)[1])
        self.assertTrue(masked(Sandbox(), [[0, 0, 1], [0.5, 0.5, 1]], 0.85)[1])

    def test_isolation(self):
        import os

        events = []

        def response(**kw):
            is_bob = "You are Bob" in kw["instructions"]
            context = json.dumps(kw["input"])
            self.assertFalse(kw["store"])
            if is_bob:
                self.assertNotIn("HIDDEN", context)
                self.assertNotIn("private action", context)
            if "text" not in kw:
                self.assertNotIn("HIDDEN", context)
                events.append("ack" if is_bob else "proposal")
                reply = events[-1]
            elif is_bob:
                events.append("read")
                self.assertIn("data:image/png;base64,", context)
                reply = json.dumps(dict(answer="HIDDEN", hypothesis="ok"))
            else:
                events.append("move")
                self.assertIn("HIDDEN", context)
                reply = json.dumps(
                    dict(points=[[0.3, 0.2, 0.4]], hypothesis="private action")
                )
            return SimpleNamespace(
                model="fake", usage=None, status="completed", output_text=reply
            )

        def secret(*args):
            events.append("secret")
            return "HIDDEN"

        with (
            TemporaryDirectory() as d,
            patch.dict(os.environ, OPENAI_API_KEY="test"),
            patch("openai.OpenAI") as api,
            patch("experiment.message", secret),
            patch("experiment.simulate", side_effect=lambda a: Sandbox()),
        ):
            api.return_value.responses.create.side_effect = response
            old = os.getcwd()
            try:
                os.chdir(d)
                for flag in ("fresh", "reuse"):
                    events.clear()
                    with patch.object(
                        sys,
                        "argv",
                        [
                            "experiment",
                            "--level",
                            "1",
                            "--message",
                            "M4",
                            "--trials",
                            "2",
                            "--coordination",
                            flag,
                        ],
                    ):
                        main()
                    prep = ["proposal", "ack"]
                    run = ["secret", "move", "read"]
                    self.assertEqual(
                        events, prep + run + (prep if flag == "fresh" else []) + run
                    )
            finally:
                os.chdir(old)
