"""Draw a straight line further out than the pen can reach pointing straight down, by leaning the pen.

Pointing straight down, the wrist joint is at its limit and the tip stops about 262 mm from the
base. Leaning the pen outward frees the wrist: 15 degrees reaches about 350 mm, 30 degrees about 400.
The lean changes along the line (least in the middle, most at the ends).

  python far_line.py plan  --x 345 --half-width 125        # lean needed along the line; moves nothing
  python far_line.py marks --x 345 --half-width 125        # three fading strokes on the line to find the paper
  python far_line.py draw  --x 345 --half-width 125 --dz L,C,R

Heights are given as dz: how far the tool sits above "pen length x cos(lean)". Leaned and stretched
out, the arm sags several mm below where it is commanded, so dz is found by the fading strokes.
"""
import argparse, json, math, os, re, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw

R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))
ARM = os.environ.get("RUA_ARM", "host3-robot2-arm1")
OUT = Path(__file__).parent / "cloud-obs" / "far_line"; OUT.mkdir(parents=True, exist_ok=True)
AXIS = 39.0                                # the arm turns about a point this far ahead of the origin, mm
L = 71.0                                   # tool point to pen tip along the pen, mm
QD = [0.70710678, 0.70710678, 0.0, 0.0]    # pointing down, jaws closing across the arm
ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=("plan", "marks", "draw"))
ap.add_argument("--x", type=float, required=True, help="how far out the line is, mm from the base axis")
ap.add_argument("--half-width", type=float, default=125.0)
ap.add_argument("--hover", type=float, default=14.0, help="commanded pen-up clearance, mm")
ap.add_argument("--dz", help="measured touch dz at LEFT,CENTRE,RIGHT")
ap.add_argument("--press", type=float, default=1.0)
ap.add_argument("--pace", type=float, default=12.0)
a = ap.parse_args()

def qmul(p, q):
    ax, ay, az, aw = p; bx, by, bz, bw = q
    return [aw*bx + ax*bw + ay*bz - az*by, aw*by - ax*bz + ay*bw + az*bx, aw*bz + ax*by - ay*bx + az*bw, aw*bw - ax*bx - ay*by - az*bz]
def pose(y, lean, dz, back=0.0):
    """Tool pose that puts the pen tip at (x - back toward the base, y), leaned outward by `lean` degrees."""
    th = math.atan2(y, a.x - AXIS); al = math.radians(lean)
    q = qmul([0, 0, math.sin(th / 2), math.cos(th / 2)], qmul([0, math.sin(-al / 2), 0, math.cos(-al / 2)], QD))
    r = L * math.sin(al) + back
    return {"position_mm": [round(a.x - r * math.cos(th), 1), round(y - r * math.sin(th), 1), round(L * math.cos(al) + dz, 2)],
            "orientation": {"quaternion": [round(v, 5) for v in q]}}
def preview_ok(poses, tries=3):
    ok = _preview(poses)
    for _ in range(tries - 1):                 # a controller blip can report a good point as unreachable: ask again
        idx = [i for i, v in enumerate(ok) if not v]
        if not idx or len(idx) > 12: break
        time.sleep(1.0)
        for i, v in zip(idx, _preview([poses[i] for i in idx])): ok[i] = v
    return ok
def _preview(poses):
    out = []
    for i in range(0, len(poses), 40):
        r = subprocess.run([R, "preview-pose", "-"], input=json.dumps({"arm": ARM, "poses": [{"pose": p} for p in poses[i:i + 40]]}),
                           capture_output=True, text=True)
        for res in json.loads(r.stdout)["results"]:
            an = res["answer"]
            out.append(an.get("status") == "projected" and bool(an["projection"]["outcome"].get("within_tolerance")))
    return out
def step(goal, way=(), speed=10, times=None):
    m = {"goal": goal, "max_joint_speed_degrees_per_second": speed}
    if way: m["waypoints"] = [{"at": w} for w in way]
    if times:
        for w, t in zip(m.get("waypoints", []), times): w["at_seconds"] = t
        m["at_seconds"] = times[-1]
    return {"arms": {ARM: m}}
def run(steps, why):
    r = subprocess.run([R, "job", "run", "-", "--purpose", why], input=json.dumps({"steps": steps}), capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{why} failed: {[m for m in re.findall(r'\"(?:detail|reason)\":\"[^\"]*\"', r.stdout + r.stderr) if 'joint error' not in m][-3:]}")
def photo(tag):
    d = OUT / tag; subprocess.run(["rm", "-rf", str(d)]); time.sleep(0.6)
    subprocess.run([R, "observation", "--camera", "host3_arm18_wrist", "--output", str(d)], capture_output=True)
    return Image.open(d / "000.jpg").convert("RGB")

# Smallest lean that works in the middle and at the ends (checked pen-down and pen-up), plus 5 degrees spare.
W = a.half_width
def least(y):
    for lean in range(0, 46, 5):
        if all(preview_ok([pose(y, lean, 0.0), pose(y, lean, a.hover + 4)])): return lean
    sys.exit(f"the line is out of reach at y = {y:.0f}")
lc, le = least(0.0) + 5, max(least(W), least(-W)) + 5
n = round(2 * W / 2.5); ys = [W - 2 * W * i / n for i in range(n + 1)]
for power in (1.0, 0.5, 0.25, 0.0):                                # how quickly the lean grows away from the middle
    lean_at = lambda y, k=power: lc + (le - lc) * ((abs(y) / W) ** k if k else 1.0)
    bad = [y for y, ok1, ok2 in zip(ys, preview_ok([pose(y, lean_at(y), 0.0) for y in ys]), preview_ok([pose(y, lean_at(y), a.hover + 4) for y in ys])) if not (ok1 and ok2)]
    if not bad: break
print(f"line {a.x:.0f} mm out, {2 * W:.0f} mm long; pen leans {lc:.0f} degrees in the middle, {le:.0f} at the ends; "
      f"furthest point {math.hypot(a.x, W):.0f} mm from the base; {'all points reachable' if not bad else f'UNREACHABLE at y={bad[:5]}'}", flush=True)
if bad: sys.exit(1)
if a.mode == "plan": sys.exit(0)

SPOTS = {"left": W - 10, "centre": 0.0, "right": -(W - 10)}
if a.mode == "marks":
    tiles = []
    for name, yc in SPOTS.items():
        seg = [yc + 7.5 - 2.5 * i for i in range(7)]                 # 15 mm along the line, left to right
        dzs = [8.5 - 7.0 * i / 6 for i in range(7)]                  # lowering 7 mm on the way
        ps = [pose(y, lean_at(y), d) for y, d in zip(seg, dzs)]
        t = [round(2.5 * (i + 1) / a.pace, 3) for i in range(6)]
        run([step(pose(seg[0], lean_at(seg[0]), a.hover)), step(ps[0], speed=6), step(ps[-1], ps[1:-1], 14, t),
             step(pose(seg[-1], lean_at(seg[-1]), a.hover), speed=6), step(pose(yc, lean_at(yc), a.hover + 6, back=30))],
            f"Fading mark at the {name} of the far line")
        im = photo("mark_" + name).resize((600, 450), Image.LANCZOS)
        ImageDraw.Draw(im).text((6, 6), f"{name}: dz 8.5 -> 1.5, left to right over 15 mm", fill=(255, 0, 0))
        tiles.append(im); print(name, "done", flush=True)
    m = Image.new("RGB", (1800, 450), (255, 255, 255))
    for i, t_ in enumerate(tiles): m.paste(t_, (600 * i, 0))
    m.save(OUT / "marks.jpg"); print("montage:", OUT / "marks.jpg")
else:
    dl, dc, dr = (float(v) for v in a.dz.split(","))
    def dz_at(y):                                                   # parabola through the three measured heights
        u = y / SPOTS["left"]
        return dc + (dl - dr) / 2 * u + ((dl + dr) / 2 - dc) * u * u - a.press
    ps = [pose(y, lean_at(y), dz_at(y)) for y in ys]
    steps = [step(pose(ys[0], lean_at(ys[0]), a.hover)), step(ps[0], speed=6)]
    for i0 in range(0, n, 30):
        i1 = min(n, i0 + 30)
        steps.append(step(ps[i1], ps[i0 + 1:i1], 14, [round(2.5 * (i - i0) / a.pace, 3) for i in range(i0 + 1, i1 + 1)]))
    steps.append(step(pose(ys[-1], lean_at(ys[-1]), a.hover), speed=6))
    run(steps, "Draw the far line with the pen leaned")
    print(f"line drawn; dz from {min(map(dz_at, ys)):.1f} to {max(map(dz_at, ys)):.1f}", flush=True)
    tiles = []
    for yc in (W * 0.8, W * 0.4, 0.0, -W * 0.4, -W * 0.8):
        run([step(pose(yc, lean_at(yc), a.hover + 6, back=30))], "Look at the far line")
        tiles.append(photo(f"view_{yc:.0f}").resize((400, 300), Image.LANCZOS))
    m = Image.new("RGB", (2000, 300), (255, 255, 255))
    for i, t_ in enumerate(tiles): m.paste(t_, (400 * i, 0))
    m.save(OUT / "views.jpg"); print("photos:", OUT / "views.jpg")
