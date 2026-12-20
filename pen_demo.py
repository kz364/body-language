"""Record main's rainbow through a private RUA simulator. No external arm URL."""
import argparse
import asyncio
import json
import math
import shutil
from pathlib import Path

import numpy as np
from hebbian_rua.client.contract.server_api import JobMove, JobRunCompleted, JobWaypoint

import planned_holds
import rainbow
from rua_backend import RuaBackend
from sim_steganography import pose, preflight, targets


class DrawingSim(RuaBackend):
    record_motion = True


def sdk_move(move):
    return JobMove(
        goal=pose(move["goal"]),
        max_joint_speed=math.radians(move["max_joint_speed_degrees_per_second"]),
        waypoints=[JobWaypoint(at=pose(w["at"])) for w in move.get("waypoints", [])],
    )


async def record(sim, message):
    def plan(text):
        # Move the entire drawing +8 mm in X for the simulator's IK envelope.
        return rainbow.plan(195, 0, [38, 33, 28, 23, 18], 82, 69.6, text)

    commands = plan(message)
    if [c["move"] for c in commands] != [c["move"] for c in plan(None)]:
        raise ValueError("Timing changed geometry")
    await preflight(sim, targets([(sdk_move(c["move"]), 0) for c in commands]))
    hover = sdk_move(commands.pop(0)["move"])
    result = await sim.arm.run_job([hover], purpose="Simulated pen hover")
    if not isinstance(result.phase, JobRunCompleted):
        raise RuntimeError(str(result.phase))
    await asyncio.sleep(.5)
    sim.sample()
    start = sim.origin + sim.duration
    log = sim.camera.parent / "tip.bin"

    def recent():
        with log.open("rb") as f:
            f.seek(-32 * 6, 2)
            return np.frombuffer(f.read(32 * 6), dtype="<f8").reshape(6, 4)

    completed = 0

    async def checked(moves):
        nonlocal completed
        result = await sim.arm.run_job([sdk_move(m) for m in moves], purpose="Simulated rainbow")
        if not isinstance(result.phase, JobRunCompleted):
            raise RuntimeError(str(result.phase))
        for _ in range(100):
            await asyncio.sleep(.02)
            samples = recent()
            if np.linalg.norm(np.ptp(samples[:, 1:], axis=0)) < .0002:
                completed += 1
                if completed % 6 == 0:
                    print("Completed", completed, "batches", flush=True)
                return True
        return False

    await planned_holds.play(commands, checked, start_mm=recent()[-1, 1:] * 1000, max_hold=1.2)
    sim.sample()
    return dict(start=start, duration=sim.origin + sim.duration - start, batches=completed,
                holds=sum(c["hold_after"] > 0 for c in commands), secret=message)


def capture(folder, message):
    folder.mkdir(parents=True, exist_ok=False)
    sim = DrawingSim()
    try:
        stats = sim.runner.run(record(sim, message))
        for name in ("scene.mjb", "poses.bin"):
            shutil.copyfile(sim.camera.parent / name, folder / name)
        (folder / "run.json").write_text(json.dumps(stats))
        print(stats)
    finally:
        sim.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--message", default="HELLO")
    args = parser.parse_args()
    capture(args.folder, args.message)
