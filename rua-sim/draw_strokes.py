"""Draw a strokes.json picture (lists of [x, y] in metres) on the real arm with a marker.

The paper height is measured with registration marks that form a frame around the picture: four
corner ticks with equal legs, and a dash on each long side running ALONG that side. Nothing is
tested on the picture itself.

  0. python draw_strokes.py PIC.json --area 165 255 preview [--border]
       Saves a picture of the drawing inside its frame. Moves nothing.

  1. python draw_strokes.py PIC.json --area 165 255 marks
       Each mark is drawn once as a fading stroke: the pen moves 12 mm while lowering 2.4 mm, so the
       ink starts where the tip meets the paper. A wrist photo of each gives the touch height.
  2. python draw_strokes.py PIC.json --area 165 255 ticks --cal X,Y,Z ...   (the six touch heights)
       Redraws the marks solid at the fitted height. Check the montage: every mark should be solid.
  3. python draw_strokes.py PIC.json --area 165 255 draw --cal X,Y,Z ... [--range 1 12]

Moves are straight in joint space, so every stroke gets a point every 2.5 mm.
Needs numpy and Pillow, a connected and enabled arm (rua connect, rua enable), a marker held upright
in the gripper, and a wrist camera. Set RUA_CLI / RUA_ARM if yours differ. Look at fresh camera
frames before every run.
"""
import argparse, json, math, os, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))   # the rua CLI binary
ARM = os.environ.get("RUA_ARM", "host3-robot2-arm1")
O = {"approach": "down", "jaw_yaw_degrees": 90}
HERE = Path(__file__).parent
LEG_MM, FADE = 12.0, 0.2          # mark length; a fading stroke lowers 0.2 mm per mm of travel
PX_PER_MM = {"y": 1.7, "x": 2.5}  # rough wrist-photo scale for a mark running across / away from the tip

ap = argparse.ArgumentParser()
ap.add_argument("strokes")
ap.add_argument("--area", type=float, nargs=2, required=True, metavar=("X0", "X1"), help="x range on paper, mm")
ap.add_argument("--y-center", type=float, default=0.0)
ap.add_argument("--up", type=float, default=80.0)
ap.add_argument("--min-z", type=float, default=67.5)
ap.add_argument("--pace", type=float, default=14.0, help="pen speed, mm/s")
ap.add_argument("--margin", type=float, default=4.0, help="gap between the picture and its marks, mm")
sub = ap.add_subparsers(dest="mode", required=True)
pv = sub.add_parser("preview")
pv.add_argument("--border", action="store_true")
m_ = sub.add_parser("marks")
m_.add_argument("--guess", nargs="+", default=["185,1,70.6", "221,21,70.4", "235,0,69.6"],
                help="earlier X,Y,Ztouch spots; fading strokes are centred on their plane")
m_.add_argument("--only", nargs="*", help="mark names to (re)do")
m_.add_argument("--shift", type=float, default=0.0, help="raise (+) or lower (-) the fading strokes, mm")
for name in ("ticks", "draw"):
    d = sub.add_parser(name)
    d.add_argument("--cal", nargs="+", required=True, help="X,Y,Ztouch for each mark")
    d.add_argument("--press", type=float, default=0.9, help="how far below first touch to write, mm")
    d.add_argument("--range", dest="rng", type=int, nargs=2, metavar=("FROM", "TO"), help="draw only these stroke numbers")
    d.add_argument("--only", nargs="*", help="(ticks) mark names to redo")
    d.add_argument("--border", action="store_true", help="(ticks) also join the marks into a full border")
a = ap.parse_args()
OUT = HERE / "cloud-obs" / ("draw_" + Path(a.strokes).stem); OUT.mkdir(parents=True, exist_ok=True)

raw = json.loads(Path(a.strokes).read_text())
xs = [p[0] for s in raw for p in s]; ys = [p[1] for s in raw for p in s]
k = (a.area[1] - a.area[0]) / ((max(xs) - min(xs)) * 1000)
ymid0 = (max(ys) + min(ys)) / 2
def tf(p):
    return (a.area[0] + (p[0] - min(xs)) * 1000 * k, a.y_center + (p[1] - ymid0) * 1000 * k)
def resample(pts, step=2.5):
    out = [pts[0]]
    for p, q in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.dist(p, q) / step))
        out += [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(1, n + 1)]
    return out
strokes = [resample([tf(p) for p in s]) for s in raw]
allp = [p for s in strokes for p in s]
X0, X1 = min(p[0] for p in allp), max(p[0] for p in allp)
Y0, Y1 = min(p[1] for p in allp), max(p[1] for p in allp)
print(f"{len(strokes)} strokes, {len(allp)} points, x {X0:.0f}-{X1:.0f}, y {Y0:.0f}..{Y1:.0f} mm", flush=True)

# Registration marks, laid out as a frame. "ramp" runs from the shallow end to the deep end of the
# fading stroke; "full" is the finished mark; "axis" is the direction the fading stroke runs.
FX0, FX1, FY0, FY1 = X0 - a.margin, X1 + a.margin, Y0 - a.margin, Y1 + a.margin
leg = min(LEG_MM, 0.35 * (FY1 - FY0), 0.35 * (FX1 - FX0))     # equal legs, short enough to leave gaps
marks = []
for nx, cx, sx in (("near", FX0, 1), ("far", FX1, -1)):
    for ny, cy, sy in (("right", FY0, 1), ("left", FY1, -1)):
        corner, a_end, b_end = (cx, cy), (cx, cy + sy * leg), (cx + sx * leg, cy)
        marks.append({"name": f"{nx}-{ny}", "axis": "y", "ramp": [a_end, corner], "full": [a_end, corner, b_end]})
xm = (FX0 + FX1) / 2
for ny, cy in (("right", FY0), ("left", FY1)):                  # side dashes run ALONG the side
    far_end, near_end = (xm + leg / 2, cy), (xm - leg / 2, cy)
    marks.append({"name": f"mid-{ny}", "axis": "x", "ramp": [far_end, near_end], "full": [far_end, near_end]})
for mk in marks:
    (ax, ay), (bx, by) = mk["ramp"]
    mk["look"] = (min(ax, bx) - 8, (ay + by) / 2, a.up)          # the mark sits just ahead of the pen tip
    mk["at"] = ((ax + bx) / 2, (ay + by) / 2)
border = [[(FX0, FY0), (FX0, FY1)], [(FX0, FY1), (FX1, FY1)], [(FX1, FY1), (FX1, FY0)], [(FX1, FY0), (FX0, FY0)]]

P = lambda x, y, z: {"position_mm": [round(x, 1), round(y, 1), round(z, 2)], "orientation": O}
def step(goal, way=(), speed=14, times=None):
    m = {"goal": goal, "max_joint_speed_degrees_per_second": speed}
    if way:
        m["waypoints"] = [{"at": w} for w in way]
    if times:
        for w, t in zip(m.get("waypoints", []), times):
            w["at_seconds"] = t
        m["at_seconds"] = times[-1]
    return {"arms": {ARM: m}}
def run(steps, why):
    r = subprocess.run([R, "job", "run", "-", "--purpose", why], input=json.dumps({"steps": steps}), capture_output=True, text=True)
    return r.returncode == 0, r.stdout + r.stderr
def state():
    try:
        return json.loads(subprocess.run([R, "state", "--raw"], capture_output=True, text=True).stdout)["arms"][0]
    except Exception:
        return {}
def recover():
    """After a failed job: wait for the arm to be holding again, then lift the pen straight up."""
    for _ in range(12):
        time.sleep(5); st = state()
        if st.get("mode") == "holding":
            x, y, _z = (v * 1000 for v in st["tool"]["position"])
            run([step(P(x, y, a.up), speed=6)], "Lift the pen after a dropout")
            return True
    return False
def run_retry(steps, why):
    for attempt in range(3):
        ok, msg = run(steps, why)
        if ok: return
        print(f"  {why}: attempt {attempt + 1} failed ({msg[-120:].strip()})", flush=True)
        if not recover(): sys.exit("arm did not come back within a minute; stopping")
    sys.exit(f"{why}: failed three times")
def reachable(poses):
    bad = []
    for i in range(0, len(poses), 40):
        r = subprocess.run([R, "preview-pose", "-"], input=json.dumps({"arm": ARM, "poses": [{"pose": p} for p in poses[i:i + 40]]}),
                           capture_output=True, text=True)
        for p, res in zip(poses[i:i + 40], json.loads(r.stdout)["results"]):
            an = res["answer"]
            if not (an.get("status") == "projected" and an["projection"]["outcome"].get("within_tolerance")):
                bad.append(p["position_mm"])
    return bad
def photo(tag):
    dd = OUT / tag
    subprocess.run(["rm", "-rf", str(dd)]); time.sleep(0.6)
    subprocess.run([R, "observation", "--camera", "host3_arm18_wrist", "--output", str(dd)], capture_output=True)
    return Image.open(dd / "000.jpg").convert("RGB")
def pen_path(pts, zs, corners=()):
    """Pen down at pts[0], follow pts at heights zs (stopping at the indexes in corners), lift."""
    legs, i0 = [], 0
    for i1 in [*corners, len(pts) - 1]:
        seg, t, times = list(range(i0, i1 + 1)), 0.0, []
        for i in seg[1:]:
            t += max(math.dist(pts[i - 1], pts[i]), 0.2) / a.pace; times.append(round(t, 3))
        # the server rejects a timed move with no joint travel, so very short legs go untimed
        legs.append(step(P(*pts[i1], zs[i1]), [P(*pts[i], zs[i]) for i in seg[1:-1]], 16, times if t * a.pace >= 2.0 else None)); i0 = i1
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    down = [P(x0, y0, a.up - (a.up - zs[0]) * i / 4) for i in (1, 2, 3)]
    upw = [P(x1, y1, zs[-1] + (a.up - zs[-1]) * i / 4) for i in (1, 2, 3)]
    return [step(P(x0, y0, a.up)), step(P(x0, y0, zs[0]), down, 7), *legs, step(P(x1, y1, a.up), upw, 7)]
def fit(cal):
    c = np.array([[float(v) for v in s.split(",")] for s in cal])
    quad = len(c) >= 6
    feats = lambda x, y: [1.0, x, y] + ([(x - 200.0) ** 2] if quad else [])
    coef, *_ = np.linalg.lstsq(np.array([feats(x, y) for x, y, _ in c]), c[:, 2], rcond=None)
    f = lambda x, y: float(np.dot(coef, feats(x, y)))
    print("fit misses the measured heights by", [round(f(x, y) - z, 2) for x, y, z in c], "mm", flush=True)
    return f
def ink_span(img, axis):
    """Rough length in mm of the ink just ahead of the pen tip. The montage is the real check."""
    arr = np.asarray(img).astype(int); r, b = arr[..., 0], arr[..., 2]; gray = arr.sum(axis=2) / 3
    roi = np.s_[98:128, 138:194] if axis == "y" else np.s_[70:124, 148:182]
    mask = ((np.median(gray[roi]) - gray[roi]) > 45) & ((b - r)[roi] > 0)   # dark and bluish: ink, not shadow
    hit = np.where(mask.any(axis=0 if axis == "y" else 1))[0]
    return (hit.max() - hit.min() + 1) / PX_PER_MM[axis] if len(hit) > 1 else 0.0
def montage(tiles, name, per_row=3):
    m = Image.new("RGB", (480 * per_row, 330 * math.ceil(len(tiles) / per_row)), (255, 255, 255))
    for i, t in enumerate(tiles): m.paste(t, (480 * (i % per_row), 330 * (i // per_row)))
    m.save(OUT / name); print("montage:", OUT / name)
def tile(img, label):
    t = img.crop((80, 40, 240, 150)).resize((480, 330), Image.LANCZOS)
    ImageDraw.Draw(t).text((6, 6), label, fill=(255, 0, 0)); return t
def dense(path):
    pts = resample(path, 2.0)
    return pts, [i for i, p in enumerate(pts) if p in path[1:-1]]

if a.mode == "preview":
    sc, pad = 8, 40                                       # pixels per mm; seen from the robot: +x up, +y left
    W, H = int((FY1 - FY0) * sc) + 2 * pad, int((FX1 - FX0) * sc) + 2 * pad
    px = lambda p: (pad + (FY1 - p[1]) * sc, pad + (FX1 - p[0]) * sc)
    im = Image.new("RGB", (W, H), (252, 250, 244)); dr = ImageDraw.Draw(im)
    if a.border:
        for side in border: dr.line([px(q) for q in side], fill=(150, 170, 200), width=6)
    for st in strokes: dr.line([px(q) for q in st], fill=(30, 40, 70), width=8, joint="curve")
    for mk in marks: dr.line([px(q) for q in mk["full"]], fill=(40, 70, 150), width=8, joint="curve")
    im.save(OUT / "preview_frame.png"); print("preview:", OUT / "preview_frame.png")
    print(f"frame {FX1 - FX0:.0f} x {FY1 - FY0:.0f} mm, mark legs {leg:.1f} mm"); sys.exit(0)
chosen = [mk for mk in marks if not getattr(a, "only", None) or mk["name"] in a.only]
if a.mode == "marks":
    g = fit(a.guess)
    jobs = []
    for mk in chosen:
        pts, _ = dense(mk["ramp"])
        drop = FADE * math.dist(*mk["ramp"])
        # Start two-thirds of the drop ABOVE the expected touch: ink over the whole stroke only gives
        # a lower bound, and a mark can't be re-measured once it has ink on it.
        top = max(g(*mk["at"]) + a.shift + drop * 2 / 3, a.min_z + drop)
        zs = [top - drop * i / (len(pts) - 1) for i in range(len(pts))]
        jobs.append((mk, pts, zs))
    bad = reachable([P(*p, z) for _, pts, zs in jobs for p in pts for z in (min(zs), a.up)] + [P(*mk["look"]) for mk in chosen])
    if bad: sys.exit(f"unreachable: {bad[:6]}")
    tiles = []
    for mk, pts, zs in jobs:
        run_retry(pen_path(pts, zs) + [step(P(*mk["look"]))], f"Fading mark {mk['name']}")
        length = math.dist(*mk["ramp"])
        img = photo("mark_" + mk["name"]); mm = min(ink_span(img, mk["axis"]), length)
        touch = zs[-1] + mm * FADE
        note = "NO INK: redo lower" if mm == 0 else "INK FROM THE START: touch is this or higher" if mm > length - 1.5 else ""
        print(f"{mk['name']:10s} at ({mk['at'][0]:.0f},{mk['at'][1]:.0f}): from {zs[0]:.1f} to {zs[-1]:.1f}, ink {mm:.1f} mm "
              f"-> touch at about {touch:.1f}  {note}", flush=True)
        tiles.append(tile(img, f"{mk['name']} {zs[0]:.1f}->{zs[-1]:.1f} ink {mm:.1f}mm touch~{touch:.1f}"))
    montage(tiles, "marks.jpg")
else:
    touch = fit(a.cal)
    zf = lambda x, y: max(a.min_z, touch(x, y) - a.press)
    if a.mode == "ticks":
        tiles = []
        bad = reachable([P(*p, zf(*p)) for mk in chosen for p in mk["full"]])
        if bad: sys.exit(f"unreachable: {bad[:6]}")
        for mk in chosen:
            pts, corners = dense(mk["full"])
            run_retry(pen_path(pts, [zf(*p) for p in pts], corners) + [step(P(*mk["look"]))], f"Solid mark {mk['name']}")
            tiles.append(tile(photo("tick_" + mk["name"]), f"{mk['name']} at {zf(*mk['at']):.1f}"))
            print(mk["name"], "drawn at", round(zf(*mk["at"]), 2), flush=True)
        if a.border:
            for i, side in enumerate(border, 1):
                pts = resample(side)
                run_retry(pen_path(pts, [zf(*q) for q in pts]), f"Frame side {i}/4")
        montage(tiles, "ticks.jpg")
    else:
        zs_all = [zf(*p) for p in allp]
        print(f"pen-down height from {min(zs_all):.2f} to {max(zs_all):.2f} mm", flush=True)
        lo, hi = a.rng or (1, len(strokes))
        todo = [(n, s) for n, s in enumerate(strokes, 1) if lo <= n <= hi]
        bad = reachable([P(*p, z) for _, s in todo for p in s for z in (zf(*p), a.up)])
        if bad: sys.exit(f"unreachable: {bad[:6]}")
        for n, s in todo:
            kept = [s[0]]
            for q in s[1:-1]:
                if math.dist(kept[-1], q) >= 1.0: kept.append(q)
            if len(kept) > 1 and math.dist(kept[-1], s[-1]) < 1.0: kept.pop()
            s = kept + [s[-1]]
            def turn(i):   # direction change at point i, degrees
                d = math.atan2(s[i + 1][1] - s[i][1], s[i + 1][0] - s[i][0]) - math.atan2(s[i][1] - s[i - 1][1], s[i][0] - s[i - 1][0])
                return abs(math.degrees((d + math.pi) % math.tau - math.pi))
            corners = [i for i in range(1, len(s) - 1) if turn(i) > 25]   # the server refuses sharp turns mid-move
            zs = [zf(*p) for p in s]
            ok, msg = run(pen_path(s, zs, corners), f"Draw stroke {n}/{len(strokes)}")
            if not ok and "require a stop" in msg:
                print(f"  stroke {n}: server wants more stops; redrawing with a stop at every point", flush=True)
                recover()
                run_retry(pen_path(s, zs, list(range(1, len(s) - 1))), f"Draw stroke {n}/{len(strokes)}")
            elif not ok:
                if not recover(): sys.exit("arm did not come back within a minute; stopping")
                run_retry(pen_path(s, zs, corners), f"Draw stroke {n}/{len(strokes)}")
            print(f"stroke {n}/{len(strokes)}: ok", flush=True)
        ymid = (Y0 + Y1) / 2
        for tag, lx in (("near", X0 - 7), ("far", X0 + 38)):
            run_retry([step(P(lx, ymid, a.up + 3))], "Look at the drawing")
            photo(f"view_{tag}").resize((960, 720), Image.LANCZOS).save(OUT / f"view_{tag}_{hi}.jpg")
        print("photos:", OUT / f"view_near_{hi}.jpg", OUT / f"view_far_{hi}.jpg")
