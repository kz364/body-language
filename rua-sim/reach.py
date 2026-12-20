"""Map which (x, y) points the arm can reach at writing height. Prints a grid."""
import asyncio
from uuid import uuid4
from hebbian_rua import RuaClient
from hebbian_rua.client.contract.server_api import (PosePreviewCandidate, PreviewPose, PreviewRefused,
                                                    ProjectedPoseOutcome)
from hebbian_rua.client.environment import load_environment
from hebbian_rua.client.rua_client import WorldPositionMeters

async def main(z=0.03):
    load_environment()
    xs = [0.12 + 0.01 * i for i in range(25)]
    ys = [0.15 - 0.025 * j for j in range(13)]
    async with RuaClient() as server:
        arm = server.arm(await server.resolve_arm_name(None))
        pts = [(x, y) for x in xs for y in ys]
        ids = {str(uuid4()): p for p in pts}
        ok = {}
        items = list(ids.items())
        for i in range(0, len(items), 50):
            batch = await arm.preview_poses([PosePreviewCandidate(id=k, pose=PreviewPose(position=WorldPositionMeters([x, y, z]))) for k, (x, y) in items[i:i+50]])
            for r in batch.results:
                a = r.answer
                ok[ids[r.id]] = (not isinstance(a, PreviewRefused)) and isinstance(a.projection.outcome, ProjectedPoseOutcome) and a.projection.outcome.within_tolerance
    print("y(mm): " + " ".join(f"{round(y*1000):>4}" for y in ys))
    for x in reversed(xs):
        print(f"x={round(x*1000):>3} " + " ".join("   #" if ok[(x, y)] else "   ." for y in ys))

asyncio.run(main())
