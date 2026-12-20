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
ap.add_argument("--down", type=float, help="commanded tool z (mm) with the tip on the paper")
ap.add_argument("--up", type=float, help="commanded tool z (mm) for pen-up travel")
ap.add_argument("--height", type=float, default=25.0)
ap.add_argument("--center", type=float, nargs=2, default=(240.0, 0.0))
ap.add_argument("--step", type=float, default=3.0, help="waypoint spacing (mm)")
ap.add_argument("--speed", type=float, default=20.0, help="max joint speed (deg/s)")
ap.add_argument("--direct", action="store_true",
                help="straight segments become one smooth move (no in-between points); curves keep sparse points")
ap.add_argument("--curve-step", type=float, default=6.0, help="point spacing on curves with --direct (mm)")
ap.add_argument("--only", type=int, nargs="*", help="draw only these stroke numbers (1-based)")
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--calibration", action="store_true",
                help="take --down/--up from calibration.json (run calib5.py, then check10.py)")
a = ap.parse_args()
if a.calibration:
    rec = json.loads((Path(__file__).parent / "calibration.json").read_text())["recommended"]
    a.down = rec["down"] if a.down is None else a.down
    a.up = rec["up"] if a.up is None else a.up
if a.down is None or a.up is None:
    ap.error("give --down and --up, or --calibration")

strokes = layout_segments(a.text, a.height / 1000, a.center[0] / 1000, a.center[1] / 1000, a.step / 1000)
if a.direct:
    import math
    def is_straight(seg):
        (x0, y0), (x1, y1) = seg[0], seg[-1]
        L = math.dist(seg[0], seg[-1])
        return L > 0 and all(abs((x1 - x0) * (y0 - py) - (x0 - px) * (y1 - y0)) / L < 2e-4 for px, py in seg)
    def thin(seg):
        if is_straight(seg):
            return [seg[0], seg[-1]]
        out, acc = [seg[0]], 0.0
        for p, q in zip(seg, seg[1:]):
            acc += math.dist(p, q)
            if acc >= a.curve_step / 1000:
                out.append(q); acc = 0.0
        if out[-1] != seg[-1]:
            out.append(seg[-1])
        return out
    strokes = [[thin(seg) for seg in segs] for segs in strokes]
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
    if a.only and n not in a.only:
        continue
    start = mm(segs[0][0])
    end = mm(segs[-1][-1])
    # Straight down / straight up through several points so pen-down and pen-up don't drag a tail.
    n_v = 4
    zs = [a.up - (a.up - a.down) * i / n_v for i in range(1, n_v + 1)]
    def vertical(xy, heights):
        *via, last = heights
        m = {"goal": pose(xy, last), "max_joint_speed_degrees_per_second": a.speed / 2}
        if via:
            m["waypoints"] = [{"at": pose(xy, h)} for h in via]
        return {"arms": {ARM: m}}
    steps = [move([start], a.up), vertical(start, zs)]
    steps += [move([mm(p) for p in seg[1:]], a.down) for seg in segs]  # stop at corners
    steps += [vertical(end, list(reversed(zs))[1:] + [a.up])]
    r = subprocess.run([R, "job", "run", "-", "--purpose", f"Write {a.text}: stroke {n}/{len(strokes)}"],
                       input=json.dumps({"steps": steps}), capture_output=True, text=True)
    status = "ok" if r.returncode == 0 else "FAILED"
    print(f"stroke {n}/{len(strokes)}: {status}", flush=True)
    if r.returncode != 0:
        print((r.stdout + r.stderr)[-800:])
        break
