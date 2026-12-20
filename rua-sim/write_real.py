"""Write text on the real cloud arm with a pencil held upright in the gripper.

Usage: python write_real.py TEXT --down 73 --up 82 --height 25 --center 240 0
Uses the same stroke font and layout as the simulation (draw.py / font.py).
"""
import argparse, json, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draw import layout_segments  # noqa: E402

R = "/Users/xinyichen/rua/target/debug/rua"
ARM = "host3-robot2-arm1"
ORIENT = {"approach": "down", "jaw_yaw_degrees": 90}

ap = argparse.ArgumentParser()
ap.add_argument("text")
ap.add_argument("--down", type=float, required=True, help="commanded tool z (mm) with the tip on the paper")
ap.add_argument("--up", type=float, required=True, help="commanded tool z (mm) for pen-up travel")
ap.add_argument("--height", type=float, default=25.0)
ap.add_argument("--center", type=float, nargs=2, default=(240.0, 0.0))
ap.add_argument("--step", type=float, default=3.0, help="waypoint spacing (mm)")
ap.add_argument("--speed", type=float, default=20.0, help="max joint speed (deg/s)")
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()

strokes = layout_segments(a.text, a.height / 1000, a.center[0] / 1000, a.center[1] / 1000, a.step / 1000)
mm = lambda p: [round(p[0] * 1000, 1), round(p[1] * 1000, 1)]


def pose(xy, z):
    return {"position_mm": [*xy, z], "orientation": ORIENT}


def move(points_xy, z):
    *via, end = points_xy
    m = {"goal": pose(end, z), "max_joint_speed_degrees_per_second": a.speed}
    if via:
        m["waypoints"] = [{"at": pose(p, z)} for p in via]
    return {"arms": {ARM: m}}


# Check every point is reachable before touching the paper.
pts = {tuple(mm(p)) for segs in strokes for seg in segs for p in seg}
cands = [{"pose": pose(list(p), z)} for p in pts for z in (a.down, a.up)]
bad = []
for i in range(0, len(cands), 40):
    r = subprocess.run([R, "preview-pose", "-"], input=json.dumps({"arm": ARM, "poses": cands[i:i + 40]}),
                       capture_output=True, text=True)
    for c, res in zip(cands[i:i + 40], json.loads(r.stdout)["results"]):
        an = res["answer"]
        ok = an.get("status") == "projected" and an["projection"]["outcome"].get("within_tolerance")
        if not ok:
            bad.append(c["pose"]["position_mm"])
print(f"{len(strokes)} strokes, {len(cands)} poses checked, {len(bad)} unreachable", flush=True)
if bad:
    print("unreachable:", bad[:8]); sys.exit(1)
if a.dry_run:
    sys.exit(0)

for n, segs in enumerate(strokes, 1):
    start = mm(segs[0][0])
    end = mm(segs[-1][-1])
    steps = [move([start], a.up), move([start], a.down)]
    steps += [move([mm(p) for p in seg[1:]], a.down) for seg in segs]  # stop at corners
    steps += [move([end], a.up)]
    r = subprocess.run([R, "job", "run", "-", "--purpose", f"Write {a.text}: stroke {n}/{len(strokes)}"],
                       input=json.dumps({"steps": steps}), capture_output=True, text=True)
    status = "ok" if r.returncode == 0 else "FAILED"
    print(f"stroke {n}/{len(strokes)}: {status}", flush=True)
    if r.returncode != 0:
        print((r.stdout + r.stderr)[-800:])
        break
