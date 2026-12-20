"""Capture both RUA views for editing. Only pass the phone folder to Bob."""

import asyncio
import math
from pathlib import Path
import time

try:
    from hebbian_rua.client.server_types import CameraUnavailable
except ImportError:
    # Recording with a test client doesn't need the SDK.
    CameraUnavailable = ()


async def record_views(client, folder, stop, ready, *, phone, wrist, fps=12):
    """Run as a monitored task beside the drawing job. No motion or session changes."""
    if not phone or not wrist or phone == wrist or not math.isfinite(fps) or fps <= 0:
        raise ValueError("Need two distinct camera names and positive cadence")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    origin = time.monotonic()
    first = set()

    async def capture(camera, label):
        out = folder / label
        out.mkdir()
        index = 0
        with (out / "timestamps").open("x") as log:
            while not stop.is_set():
                # Retry a brief RUA stream outage only. Never duplicate a stale frame.
                for retry in range(3):
                    start = time.monotonic()
                    try:
                        frame = await client.camera_jpeg(camera)
                        break
                    except CameraUnavailable:
                        if retry == 2:
                            raise
                        await asyncio.sleep(0.05)
                end = time.monotonic()
                if not frame.jpeg:
                    raise ValueError(f"Empty frame from {label}")
                (out / f"{index:05d}.jpg").write_bytes(frame.jpeg)
                print(index, start-origin, end-origin, file=log, flush=True)
                first.add(label)
                if len(first) == 2:
                    ready.set()
                index += 1
                await asyncio.sleep(max(0, 1/fps - (time.monotonic()-start)))

    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(capture(phone, "phone_side"))
        tasks.create_task(capture(wrist, "wrist"))


async def record_attempt(client, folder, run, *, phone, wrist, fps=12, timeout=6):
    """Keep both feeds active around one supervised attempt.

    The drawing owner checks clearance before dispatch. Call check_capture()
    before each batch. A capture failure must not cancel an in-flight move.
    """
    stop, ready = asyncio.Event(), asyncio.Event()
    path = Path(folder)
    recorder = asyncio.create_task(record_views(client, path, stop, ready,
                                                phone=phone, wrist=wrist, fps=fps))

    def check_capture():
        if recorder.done():
            recorder.result()
            raise RuntimeError("Capture stopped")
        for label in ("phone_side", "wrist"):
            log = path / label / "timestamps"
            if time.time() - log.stat().st_mtime > 1:
                raise RuntimeError(f"Stale {label} recording")

    try:
        deadline = time.monotonic() + timeout
        while not ready.is_set() or not all((path / label / "00004.jpg").exists()
                                            for label in ("phone_side", "wrist")):
            if recorder.done():
                recorder.result()
                raise RuntimeError("Capture stopped before first batch")
            if time.monotonic() >= deadline:
                raise TimeoutError("Both views must be recording before dispatch")
            await asyncio.sleep(.05)
        check_capture()
        result = await run(check_capture)
        await asyncio.sleep(.5)
        check_capture()
        return result
    finally:
        stop.set()
        await asyncio.wait_for(recorder, timeout)
