"""Draw the arm's furthest reach on the paper: the far limit of where the pen can draw, pointing down.

  python reach_arc.py plan                      # works out the limit at each angle; moves nothing
  python reach_arc.py marks [--guess 71.0]      # three fading strokes on the limit line to find the paper
  python reach_arc.py draw --touch L,C,R        # draws the line; L,C,R = touch heights at left, centre, right

The limit is the largest distance from the base that the pen can reach at BOTH pen-down and pen-up
height, less 2 mm. It is cut off where it would leave the sheet (--half-width from the centre line).
"""
import argparse, json, math, os, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw

R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))
ARM = os.environ.get("RUA_ARM", "host3-robot2-arm1")
O = {"approach": "down", "jaw_yaw_degrees": 90}
OUT = Path(__file__).parent / "cloud-obs" / "reach_arc"; OUT.mkdir(parents=True, exist_ok=True)
ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=("plan", "marks", "draw"))
ap.add_argument("--up", type=float, default=77.0)
ap.add_argument("--min-z", type=float, default=67.5)
ap.add_argument("--half-width", type=float, default=138.0, help="how far the line may go to each side of the centre line, mm")
ap.add_argument("--guess", type=float, default=71.0, help="expected touch height out there")
ap.add_argument("--touch", help="measured touch heights LEFT,CENTRE,RIGHT")
ap.add_argument("--press", type=float, default=0.8)
ap.add_argument("--pace", type=float, default=14.0)
a = ap.parse_args()

P = lambda x, y, z: {"position_mm": [round(x, 1), round(y, 1), round(z, 2)], "orientation": O}
def preview_ok(poses):
    out = []
    for i in range(0, len(poses), 40):
        r = subprocess.run([R, "preview-pose", "-"], input=json.dumps({"arm": ARM, "poses": [{"pose": p} for p in poses[i:i + 40]]}),
                           capture_output=True, text=True)
        for res in json.loads(r.stdout)["results"]:
            an = res["answer"]
            out.append(an.get("status") == "projected" and bool(an["projection"]["outcome"].get("within_tolerance")))
    return out
def step(goal, way=(), speed=14, times=None):
    m = {"goal": goal, "max_joint_speed_degrees_per_second": speed}
    if way: m["waypoints"] = [{"at": w} for w in way]
    if times:
        for w, t in zip(m.get("waypoints", []), times): w["at_seconds"] = t
        m["at_seconds"] = times[-1]
    return {"arms": {ARM: m}}
def run(steps, why):
    r = subprocess.run([R, "job", "run", "-", "--purpose", why], input=json.dumps({"steps": steps}), capture_output=True, text=True)
    if r.returncode != 0:
        import re
        sys.exit(f"{why} failed: {[m for m in re.findall(r'\"(?:detail|reason)\":\"[^\"]*\"', r.stdout + r.stderr) if 'joint error' not in m][-3:]}")
def photo(tag):
    d = OUT / tag; subprocess.run(["rm", "-rf", str(d)]); time.sleep(0.6)
    subprocess.run([R, "observation", "--camera", "host3_arm18_wrist", "--output", str(d)], capture_output=True)
    return Image.open(d / "000.jpg").convert("RGB")

# Furthest reach at each angle, from the server's own pose check.
plan = OUT / "limit.json"
if a.mode == "plan" or not plan.exists():
    degs, radii = list(range(-60, 61, 3)), list(range(230, 291, 2))
    poses = [P(r * math.cos(math.radians(d)), r * math.sin(math.radians(d)), z) for d in degs for r in radii for z in (a.min_z, a.up)]
    ok = preview_ok(poses); limit = {}
    for i, d in enumerate(degs):
        best = None
        for j, r in enumerate(radii):
            k = (i * len(radii) + j) * 2
            if ok[k] and ok[k + 1]: best = r
            else: break
        if best: limit[d] = best - 2
    # never further than a neighbouring angle allows, so the line has no spikes
    limit = {d: min(limit[e] for e in (d - 3, d, d + 3) if e in limit) for d in limit}
    plan.write_text(json.dumps(limit))
limit = {int(d): r for d, r in json.loads(plan.read_text()).items()}
def r_at(deg):
    d0 = max(min(limit), min(max(limit) - 3, 3 * math.floor(deg / 3))); t = (deg - d0) / 3
    return limit[d0] * (1 - t) + limit[d0 + 3] * t
def pt(deg, back=0.0):
    r = r_at(deg) - back
    return (r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg)))
# the line stops where it would leave the sheet
dmax = max(d / 10 for d in range(0, 600) if abs(pt(d / 10)[1]) <= a.half_width and abs(pt(-d / 10)[1]) <= a.half_width
           and min(limit) <= -d / 10 and d / 10 <= max(limit))
print(f"furthest reach: {r_at(0):.0f} mm straight ahead, {r_at(dmax):.0f} mm at the left end, {r_at(-dmax):.0f} mm at the right end; "
      f"line spans {dmax:.0f} degrees each side, {2 * math.radians(dmax) * r_at(0):.0f} mm long", flush=True)

if a.mode == "plan":
    sc = 3; W, H = int(330 * sc), int(300 * sc)
    px = lambda p: (W / 2 - p[1] * sc, H - 10 - p[0] * sc)
    im = Image.new("RGB", (W, H), (252, 250, 244)); dr = ImageDraw.Draw(im)
    dr.line([px(pt(d / 2)) for d in range(int(-2 * dmax), int(2 * dmax) + 1)], fill=(40, 70, 150), width=4)
    dr.line([px(pt(d)) for d in sorted(limit)], fill=(200, 200, 210), width=1)
    dr.ellipse([px((12, 12)), px((-12, -12))], fill=(120, 110, 100)); dr.text((W / 2 + 16, H - 24), "base", fill=(90, 90, 90))
    for mm in (100, 200): dr.text(px((mm, 150)), f"{mm} mm", fill=(150, 150, 150)); dr.line([px((mm, 140)), px((mm, -140))], fill=(230, 230, 230))
    im.save(OUT / "plan.png"); print("plan:", OUT / "plan.png"); sys.exit(0)

SPOTS = {"left": dmax - 5, "centre": 0.0, "right": -(dmax - 5)}
if a.mode == "marks":
    tiles = []
    for name, dc in SPOTS.items():
        half = math.degrees(6 / r_at(dc)); n = 6
        pts = [pt(dc + half - 2 * half * i / n) for i in range(n + 1)]             # 12 mm along the limit, left to right
        top = max(a.guess + 1.6, a.min_z + 2.4); zs = [top - 2.4 * i / n for i in range(n + 1)]
        t = [round(2.0 * (i + 1) / a.pace, 3) for i in range(n)]
        look = pt(dc, back=10)
        run([step(P(*pts[0], a.up)), step(P(*pts[0], zs[0]), [P(*pts[0], (a.up + zs[0]) / 2)], 7),
             step(P(*pts[-1], zs[-1]), [P(*q, z) for q, z in zip(pts[1:-1], zs[1:-1])], 16, t),
             step(P(*pts[-1], a.up), [P(*pts[-1], (a.up + zs[-1]) / 2)], 7), step(P(*look, a.up))], f"Fading mark at the {name} of the reach line")
        im = photo("mark_" + name).crop((60, 30, 260, 160)).resize((600, 390), Image.LANCZOS)
        ImageDraw.Draw(im).text((6, 6), f"{name}: lowered {zs[0]:.1f} -> {zs[-1]:.1f} left to right over 12 mm", fill=(255, 0, 0))
        tiles.append(im); print(name, "done", flush=True)
    m = Image.new("RGB", (1800, 390), (255, 255, 255))
    for i, t_ in enumerate(tiles): m.paste(t_, (600 * i, 0))
    m.save(OUT / "marks.jpg"); print("montage:", OUT / "marks.jpg")
else:
    zl, zc, zr = (float(v) for v in a.touch.split(","))
    d1 = SPOTS["left"]
    def zf(deg):   # parabola through the three measured heights
        u = deg / d1
        return max(a.min_z, zc + (zl - zr) / 2 * u + ((zl + zr) / 2 - zc) * u * u - a.press)
    n = max(2, round(2 * math.radians(dmax) * r_at(0) / 2.5)); degs = [dmax - 2 * dmax * i / n for i in range(n + 1)]
    pts = [pt(d) for d in degs]; zs = [zf(d) for d in degs]
    bad = [p for p, ok in zip(pts, preview_ok([P(*p, z) for p, z in zip(pts, zs)])) if not ok]
    if bad: sys.exit(f"unreachable: {bad[:4]}")
    steps = [step(P(*pts[0], a.up)), step(P(*pts[0], zs[0]), [P(*pts[0], (a.up + zs[0]) / 2)], 7)]
    for i0 in range(0, n, 30):
        i1 = min(n, i0 + 30); tt, times = 0.0, []
        for i in range(i0 + 1, i1 + 1):
            tt += math.dist(pts[i - 1], pts[i]) / a.pace; times.append(round(tt, 3))
        steps.append(step(P(*pts[i1], zs[i1]), [P(*pts[i], zs[i]) for i in range(i0 + 1, i1)], 16, times))
    steps.append(step(P(*pts[-1], a.up), [P(*pts[-1], (a.up + zs[-1]) / 2)], 7))
    run(steps, "Draw the furthest-reach line")
    print(f"line drawn at heights {min(zs):.2f} to {max(zs):.2f}", flush=True)
    tiles = []
    for dc in (dmax * 0.8, dmax * 0.4, 0, -dmax * 0.4, -dmax * 0.8):
        run([step(P(*pt(dc, back=28), a.up))], "Look at the reach line")
        tiles.append(photo(f"view_{dc:.0f}").resize((400, 300), Image.LANCZOS))
    m = Image.new("RGB", (2000, 300), (255, 255, 255))
    for i, t_ in enumerate(tiles): m.paste(t_, (400 * i, 0))
    m.save(OUT / "views.jpg"); print("photos:", OUT / "views.jpg")
