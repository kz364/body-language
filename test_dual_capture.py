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
