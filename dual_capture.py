"""Capture both RUA views for editing. Only pass the phone folder to Bob."""

import asyncio
import math
from pathlib import Path
import time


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
                start = time.monotonic()
                frame = await client.camera_jpeg(camera)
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
