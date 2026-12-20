"""Local checks. The actual RUA smoke test is python rua_backend.py."""

import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageDraw

from rua_host import simulation


class Isolation(unittest.TestCase):
    def test_refuses_non_simulator_config(self):
        with TemporaryDirectory() as d:
            config = Path(d) / "server.json"
            config.write_text(
                '{"controllers":{"main":{"deployment":{"mode":"hardware"}}}}'
            )
            with (
                patch("rua_host.CONFIG", config),
                patch("rua_host.subprocess.Popen") as launch,
            ):
                with self.assertRaises(RuntimeError), simulation():
                    pass
                launch.assert_not_called()


@unittest.skipUnless(importlib.util.find_spec("hebbian_rua"), "requires mujoco extra")
class Sim(unittest.TestCase):
    def test_marker(self):
        from rua_backend import track

        history = []
        image = Image.new("RGB", (128, 128), "#112233")
        track(image, history)
        self.assertFalse(history)
        ImageDraw.Draw(image).ellipse((20, 20, 30, 30), fill="magenta")
        track(image, history)
        self.assertEqual(history, [(25, 25)])

    def test_coverage_uses_measured_path(self):
        import struct
        import tempfile

        from rua_backend import RuaBackend
        from sandbox import Sandbox

        arm = RuaBackend.__new__(RuaBackend)
        Sandbox.__init__(arm)
        arm.path.clear()
        arm.covered.clear()
        with tempfile.TemporaryFile() as stream:
            arm.log = stream
            stream.write(struct.pack("<dddd", 10.0, 0.24, 0.0, 0.16))
            stream.flush()
            arm.sample(reset=True)
            stream.write(struct.pack("<dddd", 11.0, 0.30, 0.0, 0.16))
            stream.flush()
            stream.seek(32)
            arm.sample()
            self.assertAlmostEqual(arm.distance, 0.5)
            self.assertAlmostEqual(arm.duration, 1.0)
            self.assertGreater(arm.coverage, 0.05)


@unittest.skipUnless(importlib.util.find_spec("hebbian_rua"), "requires RUA")
class SortContracts(unittest.IsolatedAsyncioTestCase):
    async def test_refused_grasp_never_executes(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        from rua_sort import PreviewRefused, Sorter

        sim = Sorter.__new__(Sorter)
        sim.arm = AsyncMock()
        sim.arm.preview_poses.return_value = SimpleNamespace(
            results=[SimpleNamespace(answer=PreviewRefused.model_construct())]
        )
        with self.assertRaises(RuntimeError):
            await sim.goto([200, 10], 0.064)
        sim.arm.run_job.assert_not_called()

    async def test_outside_table(self):
        from rua_sort import Sorter

        sim = Sorter.__new__(Sorter)
        with self.assertRaises(ValueError):
            await sim.goto([20, 0], 0.064)

    def test_no_sandbox_fallback(self):
        from types import SimpleNamespace

        from experiment import simulate

        with self.assertRaises(ValueError):
            simulate(
                SimpleNamespace(
                    backend="sandbox", grid=40, radius=0.08, trail=False, fps=5
                )
            )
