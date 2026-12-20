"""Measured SO-101 motion via RUA. Only starts a private MuJoCo plant."""

import asyncio
import io
import json
import math
import os
import struct
import subprocess
import sys
from contextlib import AsyncExitStack
from uuid import uuid4

import numpy as np
from hebbian_rua import RuaClient
from hebbian_rua.client.contract.server_api import (
    ArmMode,
    JobMove,
    JobPoseGoal,
    JobRunCompleted,
    PosePreviewCandidate,
    PreviewPose,
    PreviewRefused,
    ProjectedPoseOutcome,
    QuaternionOrientation,
)
from PIL import Image, ImageDraw

from rua_host import RUA, simulation
from sandbox import Sandbox, inspect_segment


def target(x, y):
    return [0.18 + 0.12 * x, 0.0, 0.10 + 0.12 * y]


def track(image, points):
    """Follow only magenta pixels from the camera."""
    r, g, b = np.asarray(image, dtype=int).transpose(2, 0, 1)
    ys, xs = np.where((r > g + 60) & (b > g + 60) & (r > 100))
    if len(ys) >= 6:
        points.append((int(xs.mean()), int(ys.mean())))
        draw = ImageDraw.Draw(image)
        if len(points) > 1:
            draw.line(points, fill="cyan", width=3)
        draw.circle(points[-1], radius=5, fill="yellow")
    return image


class RuaBackend(Sandbox):
    sorting = False
    record_motion = False

    def __init__(self, vision="raw", trail=True, grid=40, radius=0.08, fps=5):
        super().__init__(trail, grid, radius, fps)
        if vision not in ("oracle", "raw", "augmented"):
            raise ValueError("Expected raw, augmented or oracle")
        self.vision = vision
        self.track = []
        self.runner = asyncio.Runner()
        self.stack = AsyncExitStack()
        try:
            self.runner.run(asyncio.wait_for(self.start(), 180))
        except BaseException:
            self.close()
            raise

    async def start(self):
        url, telemetry = self.stack.enter_context(
            simulation(self.vision == "augmented", sorting=self.sorting,
                       record_motion=self.record_motion)
        )
        self.camera = telemetry.with_name("scene.camera.sock")
        self.client = await self.stack.enter_async_context(RuaClient(server=url))
        self.arm = self.client.arm("arm")
        while not (await self.arm.state()).measured_joints:
            await asyncio.sleep(0.1)
        await self.stack.enter_async_context(self.client.session(record=False))
        if (await self.arm.state()).mode != ArmMode.holding and not (
            await self.arm.enable()
        ).completed:
            raise RuntimeError("Simulated arm did not enable")
        self.stack.push_async_callback(self.arm.disable)
        await self.jobs([(0.5, 0.5, 1.0)])
        self.path.clear()
        self.covered.clear()
        self._recent.clear()
        self.log = self.stack.enter_context(telemetry.open("rb"))
        self.sample(reset=True)

    async def jobs(self, points):
        for x, y, seconds in points:
            if getattr(self, "mask_target", None):
                self.sample()
                if self.coverage >= self.mask_target:
                    break
                before = len(self.covered)
                seconds = math.dist(self.last_target, target(x, y)) / 0.12
                if seconds < 0.00001:
                    self.violations.append("hold")
                    continue
            xyz = target(x, y)
            if xyz == getattr(self, "last_target", None):
                until = self.duration + seconds
                while self.duration < until:
                    await asyncio.sleep(0.01)
                continue
            preview = PosePreviewCandidate(
                id=str(uuid4()), pose=PreviewPose(position=xyz)
            )
            answer = (await self.arm.preview_poses([preview])).results[0].answer
            if isinstance(answer, PreviewRefused):
                raise RuntimeError(f"RUA refused preview: {answer.reason}")
            outcome = answer.projection.outcome
            if (
                not isinstance(outcome, ProjectedPoseOutcome)
                or not outcome.within_tolerance
            ):
                raise RuntimeError(f"Unreachable simulated target {xyz}")
            goal = JobPoseGoal(
                position=xyz,
                orientation=QuaternionOrientation(quaternion=outcome.pose.quaternion),
            )
            result = await self.arm.run_job(
                [JobMove(goal=goal, at_seconds=float(seconds))],
                purpose="Inspection plane",
            )
            if not isinstance(result.phase, JobRunCompleted):
                raise RuntimeError(f"Simulated motion interrupted: {result.phase}")
            self.last_target = xyz
            if getattr(self, "mask_target", None):
                self.sample()
                if len(self.covered) == before:
                    self.violations.append("unproductive segment")

    def sample(self, reset=False):
        # Read complete records only, including every simulated plant update.
        size = os.fstat(self.log.fileno()).st_size
        end = size - size % 32
        if reset:
            self.log.seek(end - 32)
        for t, x, _, z in struct.iter_unpack(
            "<dddd", self.log.read(end - self.log.tell())
        ):
            if reset:
                self.origin = t - self.duration
                if self.path:
                    continue
            self.duration = t - self.origin
            xy = ((x - 0.18) / 0.12, (z - 0.10) / 0.12)
            start = self.path[-1] if self.path else xy
            self.distance += math.dist(start, xy)
            inspect_segment(self.covered, self.grid, self.radius, start, xy)
            self.path.append(xy)

    async def frame(self):
        if self.vision == "oracle":
            return self._render(self.duration, self.path[-1])
        # The official fixture serves the original JPEG via this private
        # Unix socket. No LiveKit, resampling, or camera history is involved.
        async with asyncio.timeout(6):
            reader, writer = await asyncio.open_unix_connection(self.camera)
            try:
                writer.write(b'{"camera":"overview"}\n')
                await writer.drain()
                reply = json.loads(await reader.readline())
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                jpeg = await reader.readexactly(reply["bytes"])
            finally:
                writer.close()
                await writer.wait_closed()
        image = Image.open(io.BytesIO(jpeg)).convert("RGB")
        if self.vision == "augmented":
            if not self.trail:
                self.track.clear()
            return track(image, self.track)
        return image

    async def batch(self, points):
        frames = []
        self.sample(reset=True)
        next_frame = self.duration
        async with asyncio.TaskGroup() as group:
            job = group.create_task(self.jobs(points))
            while not job.done():
                self.sample()
                now = self.duration
                if now >= next_frame:
                    frames.append(await self.frame())
                    next_frame = now + 1 / self.fps
                await asyncio.sleep(0.02)
        self.sample()
        frames.append(await self.frame())
        return frames

    def move(self, points):
        if not points or any(
            not (0 <= x <= 1 and 0 <= y <= 1 and 0 < t < math.inf) for x, y, t in points
        ):
            raise ValueError("Invalid waypoint")
        return self.runner.run(self.batch(points))

    def close(self):
        try:
            self.runner.run(self.stack.aclose())
        finally:
            self.runner.close()


if __name__ == "__main__":
    # Use only the ephemeral simulator endpoint, even if a user has configured RUA.
    with simulation() as (endpoint, _):
        env = {
            k: v for k, v in os.environ.items() if not k.startswith(("RUA_", "OPENAI_"))
        }
        env.update(RUA_API_URL=endpoint, RUA_ROBOT="", PYTHON_DOTENV_DISABLED="1")
        subprocess.run(
            [sys.executable, RUA / "examples/python/hello_robot.py", "--no-record"],
            env=env,
            check=True,
            timeout=90,
        )
    sim = RuaBackend()
    try:
        frames = sim.move(
            [[0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [1.0, 1.0, 1.0], [0.0, 1.0, 1.0]]
        )
        frames[-1].save("rua-side.jpg")
        print(len(frames), sim.path[-1], sim.distance, sim.coverage, sim.duration)
    finally:
        sim.close()
