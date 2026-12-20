"""Make the simulated SO-101 "write" text with its tool tip, then plot the traced path.

The simulation has no pen or paper, so we sample the tool position while the
arm moves and draw it as ink wherever the tip is at writing height.

Usage (from anywhere):
    uv run --project ~/rua python ~/rua-sim/draw.py --text HI
"""

import asyncio
import json
import math
import time
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from cyclopts import App, Parameter
from PIL import Image, ImageDraw

from hebbian_rua import RuaClient
from hebbian_rua.client.contract.server_api import (
    ArmMode,
    JobMove,
    JobPoseGoal,
    JobRunCompleted,
    JobWaypoint,
    PosePreviewCandidate,
    PreviewPose,
    PreviewRefused,
    ProjectedPoseOutcome,
    QuaternionOrientation,
    UnavailableProjection,
)
from hebbian_rua.client.environment import load_environment
from hebbian_rua.client.rua_client import (
    JointSpeedRadiansPerSecond,
    WorldPositionMeters,
)

from font import FONT  # noqa: E402  (single-stroke A-Z, a-z)

GAP = 0.3  # space between letters, in letter heights
LINE_PITCH = 1.6  # baseline to baseline, in letter heights


def densify(stroke, step):
    out = [stroke[0]]
    for (x0, y0), (x1, y1) in zip(stroke, stroke[1:]):
        n = max(1, math.ceil(math.dist((x0, y0), (x1, y1)) / step))
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(1, n + 1)]
    return out


CORNER_DEGREES = 30  # a turn sharper than this is a corner where the pen stops


def split_at_corners(stroke):
    """Split a stroke's outline points into pieces that meet at sharp corners."""
    pieces, current = [], [stroke[0]]
    for i in range(1, len(stroke)):
        current.append(stroke[i])
        if i < len(stroke) - 1:
            (ax, ay), (bx, by), (cx, cy) = stroke[i - 1], stroke[i], stroke[i + 1]
            turn = abs(math.degrees(math.atan2(cy - by, cx - bx) - math.atan2(by - ay, bx - ax)))
            turn = min(turn, 360 - turn)
            if turn > CORNER_DEGREES:
                pieces.append(current)
                current = [stroke[i]]
    pieces.append(current)
    return pieces


def layout_segments(text, height, center_x, center_y, step):
    """Return strokes, each a list of corner-to-corner segments of world (x, y) points.
    Page 'up' is robot +X (forward); reading left-to-right (seen from behind the
    robot) runs toward -Y."""
    lines = text.split("\n")
    v_center = (1 - (len(lines) - 1) * LINE_PITCH) / 2  # middle of the text block
    strokes = []
    for row, line in enumerate(lines):
        glyphs = [FONT[c] for c in line]
        total = sum(w for w, _ in glyphs) + GAP * (len(glyphs) - 1)
        cursor, base = -total / 2, -row * LINE_PITCH
        for width, letter in glyphs:
            for stroke in letter:
                segs = []
                for piece in split_at_corners([(cursor + u, base + v) for u, v in stroke]):
                    pts = densify(piece, step / height)
                    segs.append([(center_x + (v - v_center) * height, center_y - u * height) for u, v in pts])
                strokes.append(segs)
            cursor += width + GAP
    return strokes


def layout(text, height, center_x, center_y, step):
    """Strokes as flat lists of world (x, y) points."""
    return [[p for i, seg in enumerate(segs) for p in (seg if i == 0 else seg[1:])]
            for segs in layout_segments(text, height, center_x, center_y, step)]


command_line = App(help="Write text with the simulated SO-101 tool tip.", version_flags=())


@command_line.default
async def main(
    *,
    text: str = "HI",
    height_mm: Annotated[float, Parameter(help="Letter height.")] = 40.0,
    center_mm: Annotated[tuple[float, float], Parameter(help="Text centre (x, y) in mm.")] = (200.0, 0.0),
    pen_down_mm: float = 30.0,
    pen_up_mm: float = 60.0,
    step_mm: Annotated[float, Parameter(help="Waypoint spacing along strokes.")] = 2.0,
    lift_step_mm: Annotated[float, Parameter(help="Waypoint spacing on pen up/down.")] = 3.0,
    speed: Annotated[float, Parameter(help="Max joint speed, rad/s.")] = 0.6,
    out: Path = Path.home() / "rua-sim" / "out",
    name: Annotated[str | None, Parameter(help="Output file name; defaults to the text.")] = None,
    paper_near_mm: Annotated[float, Parameter(help="Distance from the robot base to the paper's near edge.")] = 140.0,
    paper_size_mm: Annotated[tuple[float, float], Parameter(help="Paper (depth, width) in mm. Default A4 landscape.")] = (210.0, 297.0),
    keep_going: Annotated[bool, Parameter(help="Log a failed move and carry on with the next stroke.")] = False,
) -> None:
    text = text.replace("\\n", "\n")  # allow a literal \n on the command line for new lines
    name = name or text.replace("\n", "_")
    load_environment()
    out.mkdir(parents=True, exist_ok=True)
    z_down, z_up = pen_down_mm / 1000, pen_up_mm / 1000
    args = (text, height_mm / 1000, center_mm[0] / 1000, center_mm[1] / 1000, step_mm / 1000)
    strokes, stroke_segments = layout(*args), layout_segments(*args)
    # Paper sits centred left-right, its near edge paper_near_mm in front of the base.
    depth, width = paper_size_mm[0] / 1000, paper_size_mm[1] / 1000
    near = paper_near_mm / 1000
    off = [(x, y) for st in strokes for x, y in st
           if not (near <= x <= near + depth and -width / 2 <= y <= width / 2)]
    if off:
        xs_, ys_ = [p[0] for st in strokes for p in st], [p[1] for st in strokes for p in st]
        raise SystemExit(f"{len(off)} points fall off the paper: text spans x {min(xs_)*1000:.0f}..{max(xs_)*1000:.0f} mm, "
                         f"y {min(ys_)*1000:.0f}..{max(ys_)*1000:.0f} mm; paper is x {near*1000:.0f}..{(near+depth)*1000:.0f}, "
                         f"y ±{width*500:.1f}. Use a smaller --height-mm or fewer letters per line.")
    n_lift = max(1, math.ceil((z_up - z_down) / (lift_step_mm / 1000)))
    lift_zs = [z_up - (z_up - z_down) * i / n_lift for i in range(n_lift + 1)]  # top to bottom

    async with RuaClient() as server, server.session(record=False):
        arm = server.arm(await server.resolve_arm_name(None))
        if (await arm.state()).mode != ArmMode.holding:
            if not (await arm.enable()).completed:
                raise SystemExit("Could not enable the arm")

        # Preview every point at once; let the solver choose orientation per point.
        targets = [(x, y, z) for s in strokes for (x, y) in s for z in (z_down,)]
        targets += [(x, y, z) for s in strokes for (x, y) in (s[0], s[-1]) for z in lift_zs]
        uniq = list(dict.fromkeys((round(x, 5), round(y, 5), round(z, 5)) for x, y, z in targets))
        ids = [str(uuid4()) for _ in uniq]
        by_id = dict(zip(ids, uniq))
        cands = [PosePreviewCandidate(id=i, pose=PreviewPose(position=WorldPositionMeters(list(p))))
                 for i, p in zip(ids, uniq)]
        quat, unreachable = {}, []
        for i in range(0, len(cands), 50):
            batch = await arm.preview_poses(cands[i:i + 50])
            for r in batch.results:
                p = by_id[r.id]
                a = r.answer
                if isinstance(a, PreviewRefused):
                    unreachable.append((p, f"refused: {a.reason}"))
                    continue
                match a.projection.outcome:
                    case ProjectedPoseOutcome(pose=pose, within_tolerance=True):
                        quat[p] = pose.quaternion
                    case ProjectedPoseOutcome(reason=reason):
                        unreachable.append((p, f"approximate: {reason}"))
                    case UnavailableProjection(reason=reason):
                        unreachable.append((p, f"unavailable: {reason}"))
        print(f"previewed {len(uniq)} points, {len(unreachable)} unreachable")
        if unreachable:
            for p, why in unreachable[:10]:
                print("  ", [round(v * 1000) for v in p], why)
            raise SystemExit("Some points are out of reach; try a smaller height or another centre.")

        def goal(x, y, z):
            p = (round(x, 5), round(y, 5), round(z, 5))
            return JobPoseGoal(position=WorldPositionMeters(list(p)),
                               orientation=QuaternionOrientation(quaternion=quat[p]))

        cap = JointSpeedRadiansPerSecond(speed)
        samples, running = [], True

        async def sampler():
            while running:
                st = await arm.state()
                samples.append((time.monotonic(), *st.tool.position))
                await asyncio.sleep(0.02)

        task = asyncio.create_task(sampler())
        results = []
        try:
            for n, s in enumerate(strokes):
                (x0, y0), (x1, y1) = s[0], s[-1]

                def line(points):
                    """A move through every point, settling at the last."""
                    *via, end = points
                    extra = {"waypoints": [JobWaypoint(at=goal(*p)) for p in via]} if via else {}
                    return JobMove(goal=goal(*end), max_joint_speed=cap, **extra)

                down = [(x0, y0, z) for z in lift_zs[1:]]          # straight down
                up = [(x1, y1, z) for z in reversed(lift_zs[:-1])]  # straight up
                jobs = [
                    ("travel", [JobMove(goal=goal(x0, y0, z_up), max_joint_speed=cap)]),
                    ("pen down", [line(down)]),
                    # One step per corner-to-corner segment: each step settles, so corners stay sharp.
                    ("stroke", [line([(x, y, z_down) for x, y in seg[1:]]) for seg in stroke_segments[n]]),
                    ("pen up", [line(up)]),
                ]
                for name, steps in jobs:
                    r = await arm.run_job(steps, purpose=f"Write {text}: stroke {n + 1} {name}")
                    ok = isinstance(r.phase, JobRunCompleted)
                    results.append({"stroke": n + 1, "step": name, "completed": ok,
                                    "phase": None if ok else str(r.phase)})
                    print(f"stroke {n + 1}/{len(strokes)} {name}: {'ok' if ok else r.phase}")
                    if not ok:
                        if keep_going:
                            break  # skip the rest of this stroke; the next travel lifts the pen
                        raise RuntimeError("job did not complete")
        finally:
            running = False
            await task

    # Error: distance from each pen-down sample to the nearest intended stroke segment.
    def seg_dist(p, a, b):
        ax, ay = a; bx, by = b; px, py = p
        dx, dy = bx - ax, by - ay
        t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.dist(p, (ax + t * dx, ay + t * dy))
    segs = [(a, b) for s in strokes for a, b in zip(s, s[1:])]
    ink = [(x, y) for _, x, y, z in samples if z < z_down + 0.004]
    errs = sorted(min(seg_dist(p, a, b) for a, b in segs) * 1000 for p in ink)
    stats = {"text": text, "failed_jobs": sum(not j["completed"] for j in results), "samples": len(samples), "ink_samples": len(ink),
             "error_mm_median": errs[len(errs) // 2] if errs else None,
             "error_mm_p95": errs[int(len(errs) * 0.95)] if errs else None,
             "error_mm_max": errs[-1] if errs else None, "jobs": results}
    (out / f"{name}_result.json").write_text(json.dumps(stats, indent=2))
    (out / f"{name}_samples.json").write_text(json.dumps(samples))
    print(json.dumps({k: v for k, v in stats.items() if k != "jobs"}, indent=2))

    # Plot as a page seen from behind the robot: page right = -Y, page up = +X.
    allpts = [p for s in strokes for p in s] + ink
    xs, ys = [p[0] for p in allpts], [p[1] for p in allpts]
    pad, scale = 0.01, 8000  # px per metre
    W = int((max(ys) - min(ys) + 2 * pad) * scale); H = int((max(xs) - min(xs) + 2 * pad) * scale)
    to_px = lambda x, y: ((max(ys) + pad - y) * scale, (max(xs) + pad - x) * scale)
    img = Image.new("RGB", (W, H + 40), "white"); d = ImageDraw.Draw(img)
    for s in strokes:
        d.line([to_px(*p) for p in s], fill=(170, 200, 240), width=14)
    # Join consecutive pen-down samples into continuous lines; break when the pen lifts.
    run = []
    for _, x, y, z in samples + [(0, 0, 0, 1)]:
        if z < z_down + 0.004:
            run.append(to_px(x, y))
        else:
            if len(run) > 1:
                d.line(run, fill=(20, 20, 20), width=4, joint="curve")
            run = []
    d.text((10, H + 10), f"blue = intended, black = traced tip.  median err {stats['error_mm_median']:.1f} mm, "
           f"p95 {stats['error_mm_p95']:.1f} mm", fill="black")
    img.save(out / f"{name}.png")
    print("saved", out / f"{name}.png")


if __name__ == "__main__":
    command_line()
