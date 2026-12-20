"""Experimental RUA-only, isolated simulation. No external endpoint or hardware mode."""

import argparse
import asyncio
import json
import math
from pathlib import Path
from uuid import uuid4

from hebbian_rua.client.contract.server_api import (
    GraspOrientation,
    JobGripper,
    JobMove,
    JobPoseGoal,
    JobRunCompleted,
    NamedApproach,
    PosePreviewCandidate,
    PreviewPose,
    PreviewRefused,
    ProjectedPoseOutcome,
    QuaternionOrientation,
)

from rua_backend import RuaBackend
from sort_camera import COLORS, locate, verify


class Sorter(RuaBackend):
    sorting = True

    async def step(self, step):
        result = await self.arm.run_job([step], purpose="Simulated tabletop sort")
        if not isinstance(result.phase, JobRunCompleted):
            raise RuntimeError(f"RUA did not complete step: {result.phase}")

    async def goto(self, xy, z):
        x, y = (float(v) / 1000 for v in xy)
        if not (0.155 <= x <= 0.26 and abs(y) <= 0.13 and 0.012 <= z <= 0.10):
            raise ValueError("Outside simulated table")
        xyz = [x, y, z]
        orient = GraspOrientation(
            approach=NamedApproach.down, jaw_yaw_radians=math.pi / 2
        )
        request = PosePreviewCandidate(
            id=str(uuid4()), pose=PreviewPose(position=xyz, orientation=orient)
        )
        reply = (await self.arm.preview_poses([request])).results[0].answer
        if isinstance(reply, PreviewRefused):
            raise RuntimeError("RUA refused preview")
        outcome = reply.projection.outcome
        if (
            not isinstance(outcome, ProjectedPoseOutcome)
            or not outcome.within_tolerance
        ):
            raise RuntimeError("RUA could not reach requested grasp pose")
        goal = JobPoseGoal(
            position=xyz,
            orientation=QuaternionOrientation(quaternion=outcome.pose.quaternion),
        )
        await self.step(JobMove(goal=goal, at_seconds=1.0))

    async def cycle(self, folder, cfg):
        folder.mkdir(parents=True, exist_ok=True)

        async def snapshot(name):
            frame = await self.frame()
            frame.save(folder / (name + ".png"))
            return frame

        await self.goto([160, 90], 0.072)
        preview = await snapshot("overview")
        if cfg is None:
            return
        for color in COLORS:
            before = await snapshot(color + "-before")
            objects = locate(before, cfg)
            source = objects[color]["xy_mm"]
            goal = cfg["goals_mm"][color]
            other = objects["green" if color == "red" else "red"]["xy_mm"]
            if math.dist(other, goal) < cfg["min_separation_mm"]:
                raise ValueError("Occupied drop zone")
            await self.step(JobGripper(gripper_opening=0.5))
            await self.goto(source, 0.064)
            await self.goto(source, 0.012)
            await self.step(JobGripper(gripper_opening=0.08))
            await self.goto(source, 0.064)
            lift = await snapshot(color + "-lift")
            from sort_camera import detect

            if (
                detect(lift, color)["center"][1]
                > objects[color]["center"][1] - cfg["min_rise_px"]
            ):
                raise RuntimeError("No visual lift evidence")
            await self.goto(goal, 0.064)
            carry = await snapshot(color + "-carry")
            await self.goto(goal, 0.018)
            await self.step(JobGripper(gripper_opening=0.5))
            await self.goto(goal, 0.064)
            await self.goto([160, 90], 0.072)
            after = await snapshot(color + "-after")
            await asyncio.sleep(0.5)
            settled = await snapshot(color + "-settled")
            print(verify(cfg, color, before, lift, carry, after, settled))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs/sort-rua"))
    args = parser.parse_args()
    cfg = json.loads(args.calibration.read_text()) if args.calibration else None
    sorter = Sorter(vision="raw")
    try:
        sorter.runner.run(sorter.cycle(args.out, cfg))
    finally:
        sorter.close()


if __name__ == "__main__":
    main()
