import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from dual_capture import record_views


class Capture(unittest.IsolatedAsyncioTestCase):
    async def test_isolated_timestamps(self):
        class Client:
            async def camera_jpeg(self, camera):
                return SimpleNamespace(jpeg=camera.encode())

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "take"
            stop, ready = asyncio.Event(), asyncio.Event()
            task = asyncio.create_task(record_views(Client(), path, stop, ready,
                                                    phone="front", wrist="arm"))
            await asyncio.wait_for(ready.wait(), 1)
            stop.set()
            await task
            for folder, expected in [("phone_side", b"front"), ("wrist", b"arm")]:
                d = path / folder
                self.assertEqual((d / "00000.jpg").read_bytes(), expected)
                i, start, end = map(float, (d / "timestamps").read_text().splitlines()[0].split())
                self.assertEqual(i, 0)
                self.assertLessEqual(0, start)
                self.assertLessEqual(start, end)

    async def test_refuse_same_feed(self):
        with self.assertRaises(ValueError):
            await record_views(None, None, None, None, phone="front", wrist="front")

    async def test_warmup(self):
        from dual_capture import record_attempt

        class Camera:
            async def camera_jpeg(self, name):
                return SimpleNamespace(jpeg=b"frame")

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "take"

            async def attempt(check):
                check()
                for name in ("phone_side", "wrist"):
                    self.assertTrue((path / name / "00004.jpg").exists())
                return "done"

            result = await record_attempt(Camera(), path, attempt, phone="front",
                                          wrist="arm", fps=50)
            self.assertEqual(result, "done")

    async def test_no_dispatch_on_missing_feed(self):
        from dual_capture import record_attempt
        from unittest.mock import AsyncMock

        class Missing:
            async def camera_jpeg(self, name):
                if name == "arm":
                    raise RuntimeError("no wrist")
                return SimpleNamespace(jpeg=b"frame")

        with TemporaryDirectory() as tmp:
            attempt = AsyncMock()
            with self.assertRaises(ExceptionGroup):
                await record_attempt(Missing(), Path(tmp)/"take", attempt,
                                     phone="front", wrist="arm")
            attempt.assert_not_called()

    async def test_retry_only_brief_outage(self):
        from dual_capture import record_attempt
        from unittest.mock import patch

        class Outage(Exception):
            pass

        class Camera:
            calls = 0

            async def camera_jpeg(self, camera):
                if camera == "arm":
                    self.calls += 1
                    if self.calls <= 2:
                        raise Outage()
                return SimpleNamespace(jpeg=b"fresh")

        async def run(check):
            check()
            return True

        with TemporaryDirectory() as tmp, patch("dual_capture.CameraUnavailable", Outage):
            result = await record_attempt(Camera(), Path(tmp)/"take", run,
                                          phone="front", wrist="arm", fps=50)
            self.assertTrue(result)
