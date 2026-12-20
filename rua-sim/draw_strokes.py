"""Draw a strokes.json picture (lists of [x, y] in metres) on the real arm with a marker.

Default portrait20 uses the measured writing surface. See CALIBRATION.md.
  python draw_strokes.py PIC.json --paper 150 preview
  python draw_strokes.py PIC.json --paper 150 ticks
  python draw_strokes.py PIC.json --paper 150 draw [--message HI]
For upright work use --profile upright before marks, ticks or draw.
Ticks and draw then require explicit measured --cal X,Y,Z ... values.
Moves are straight in joint space, so every stroke gets a point every 2.5 mm.
Needs numpy and Pillow, a connected and enabled arm (rua connect, rua enable), a marker held securely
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
ap.add_argument("strokes", help="JSON drawing or openai-logo for the unframed logo")
ap.add_argument("--area", type=float, nargs=2, metavar=("X0", "X1"), help="x range of the picture on paper, mm")
ap.add_argument("--paper", type=float, metavar="NEAR_X",
                help="fit the picture as large as possible on a sheet whose near edge is NEAR_X mm from the base axis "
                     "(sheet centred on --y-center, long side across the arm). Use instead of --area.")
ap.add_argument("--paper-size", type=float, nargs=2, default=(210.0, 297.0), metavar=("ALONG_X", "ALONG_Y"), help="default A4")
ap.add_argument("--paper-margin", type=float, default=10.0, help="blank margin kept inside the sheet edges, mm")
ap.add_argument("--reach", type=float, nargs=2, metavar=("RMIN", "RMAX"),
                help="distance from the base the pen can reach pointing straight down, mm")
ap.add_argument("--rotate", choices=("auto", "0", "90"), default="auto",
                help="90 lays the picture sideways (its top toward the arm's left); auto picks the larger fit with --paper")
ap.add_argument("--box", type=float, nargs=2, metavar=("UP", "ACROSS"),
                help="treat the picture as filling a box this size (metres, file x from 0 to UP, y centred on 0) "
                     "instead of its own outline, so the frame can be marked before the picture exists")
ap.add_argument("--y-center", type=float, default=0.0)
ap.add_argument("--profile", choices=("portrait20", "upright"), default="portrait20")
ap.add_argument("--up", type=float)
ap.add_argument("--min-z", type=float, default=67.5)
ap.add_argument("--pace", type=float, default=14.0, help="spacing reference in mm/s for portrait holds, pen speed for upright")
ap.add_argument("--margin", type=float, default=4.0, help="gap between the picture and its marks, mm")
sub = ap.add_subparsers(dest="mode", required=True)
pv = sub.add_parser("preview")
pv.add_argument("--border", action="store_true")
pv.add_argument("--message", help="report whether this hidden message fits (see draw)")
m_ = sub.add_parser("marks")
m_.add_argument("--guess", nargs="+", default=["185,1,70.6", "221,21,70.4", "235,0,69.6"],
                help="earlier X,Y,Ztouch spots; fading strokes are centred on their plane")
m_.add_argument("--only", nargs="*", help="mark names to (re)do")
m_.add_argument("--shift", type=float, default=0.0, help="raise (+) or lower (-) the fading strokes, mm")
pv.add_argument("--no-message", action="store_true", help="preview an untimed control drawing")
for name in ("ticks", "draw"):
    d = sub.add_parser(name)
    d.add_argument("--cal", nargs="+", help="X,Y,Ztouch for each mark")
    d.add_argument("--press", type=float, help="how far below first touch to write, mm")
    d.add_argument("--range", dest="rng", type=int, nargs=2, metavar=("FROM", "TO"), help="draw only these stroke numbers")
    d.add_argument("--only", nargs="*", help="(ticks) mark names to redo")
    d.add_argument("--message", help="(draw) hide this text in the pen's timing: seven short or long pauses per character (see timing_code.py)")
    d.add_argument("--border", action="store_true", help="(ticks) also join the marks into a full border")
    if name == "draw":
        d.add_argument("--no-message", action="store_true", help="explicit untimed control drawing")
for mode in (pv, d):
    mode.add_argument("--dense-logo", action="store_true", help="allow closer pauses on logo curves")
    mode.add_argument("--packet-state", metavar="NAME", help="send numbered packets across drawings, with a private checkpoint")
a = ap.parse_args()
logo = a.strokes == "openai-logo"
if logo:
    if a.mode not in ("preview", "draw") or getattr(a, "border", False) or a.box or a.profile != "portrait20":
        ap.error("openai-logo uses portrait20 with no frame, box or registration marks")
    a.margin = 0
if getattr(a, "dense_logo", False) and (not logo or a.packet_state or a.no_message):
    ap.error("--dense-logo requires the unframed logo and compact message")
tx = None
if a.mode in ("preview", "draw"):
    if getattr(a, "no_message", False):
        if a.message is not None: ap.error("choose --message or --no-message")
    else:
        import timing_code
        a.message = timing_code.message_or_default(a.message)
        pause_count = len(timing_code.symbols(a.message))
portrait = a.profile == "portrait20"
if getattr(a, "packet_state", None) is not None:
    import stroke_packets as packets
    if not portrait or not a.message or not a.packet_state.replace("-", "").isalnum():
        ap.error("packet mode requires portrait20, a message and a unique alphanumeric or hyphenated name")
    location = HERE / "cloud-obs" / ("packet-" + a.packet_state + ".json")
    tx = packets.Transmission(location, a.message)
    if tx.sent == len(tx.words):
        ap.error("already sent through STOP. Choose a new name for a new transmission")
    pause_count = (len(tx.words) - tx.sent) * packets.WIDTH
if portrait:
    import portrait_calibration as pc
    import portrait_execution as pe
    if (a.mode == "marks" or getattr(a, "cal", None) or getattr(a, "press", None) not in (None, 0)
            or a.up not in (None, pc.UP) or not a.min_z <= 73.3):
        ap.error("portrait20 uses measured writing Z and lift. Use --profile upright for first-touch calibration")
    try:
        zf = pc.load(ARM)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    a.up = pc.UP
    if a.reach is None:
        a.reach = (136, 325)
    print("portrait20: measured 20 degree profile, no extra pressure. Check contact on this sheet.")
else:
    if a.reach is None: a.reach = (136, 256)
    if a.up is None: a.up = 77.0
    if a.mode in ("draw", "ticks"):
        if not a.cal: ap.error("upright requires measured --cal X,Y,Z ...")
        if a.press is None: a.press = 0.9

OUT = HERE / "cloud-obs" / ("draw_" + Path(a.strokes).stem); OUT.mkdir(parents=True, exist_ok=True)

if logo:
    import logo_path
    raw = logo_path.strokes()
else:
    raw = json.loads(Path(a.strokes).read_text())
xs = [p[0] for s in raw for p in s]; ys = [p[1] for s in raw for p in s]
U, V = (max(xs) - min(xs)) * 1000, (max(ys) - min(ys)) * 1000      # picture height and width at file scale, mm
ymid0 = (max(ys) + min(ys)) / 2
XLO = min(xs)
if a.box: XLO, ymid0, U, V = 0.0, 0.0, a.box[0] * 1000, a.box[1] * 1000
if (a.area is None) == (a.paper is None):
    ap.error("give exactly one of --area or --paper")
def fit_paper(rot):
    """Largest scale at which picture + frame stays inside the sheet's margin and the arm's reach."""
    dx, dy = (V, U) if rot else (U, V)                              # extent along x and y at scale 1
    px0, px1 = a.paper + a.paper_margin, a.paper + a.paper_size[0] - a.paper_margin
    fx0 = max(px0, a.reach[0] + 8)                                  # +8: the wrist photos are taken from just behind the frame
    half_y = a.paper_size[1] / 2 - a.paper_margin
    if portrait:
        fx0, px1 = max(fx0, pc.XMIN), min(px1, pc.XMAX)
        half_y = min(half_y, pc.YMAX - abs(a.y_center))
    if logo:
        # Preserve the supervised nominal center and scale when the sheet permits.
        fx0 = max(fx0, 270 - dx/2)
    def ok(k):
        fx1, fy = fx0 + dx * k + 2 * a.margin, dy * k / 2 + a.margin
        return fx1 <= px1 and fy <= half_y and math.hypot(fx1, abs(a.y_center) + fy) <= a.reach[1]
    lo, hi = 0.0, 1.0 if logo else 5.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
    return lo, fx0 + a.margin
if a.paper is not None:
    fits = {r: fit_paper(r) for r in ((0, 1) if a.rotate == "auto" else (int(a.rotate) // 90,))}
    ROT = max(fits, key=lambda r: fits[r][0]); k, xa = fits[ROT]
    if k <= 0: sys.exit("the picture does not fit: the sheet's usable area is outside the arm's reach")
else:
    ROT = 1 if a.rotate == "90" else 0
    k, xa = (a.area[1] - a.area[0]) / (V if ROT else U), a.area[0]
def tf(p):
    u, v = (p[0] - XLO) * 1000, (p[1] - ymid0) * 1000          # up and left within the picture
    return (xa + (V / 2 - v) * k, a.y_center + (u - U / 2) * k) if ROT else (xa + u * k, a.y_center + v * k)
def resample(pts, step=2.5):
    out = [pts[0]]
    for p, q in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.dist(p, q) / step))
        out += [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(1, n + 1)]
    return out
strokes = [resample([tf(p) for p in s]) for s in raw]
allp = [p for s in strokes for p in s]
if a.box: allp = [tf(c) for c in ((0, -a.box[1] / 2), (0, a.box[1] / 2), (a.box[0], -a.box[1] / 2), (a.box[0], a.box[1] / 2))]
X0, X1 = min(p[0] for p in allp), max(p[0] for p in allp)
Y0, Y1 = min(p[1] for p in allp), max(p[1] for p in allp)
line_m = sum(math.dist(p, q) for st in strokes for p, q in zip(st, st[1:])) / 1000
print(f"{len(strokes)} strokes, {line_m:.2f} m of line, picture {max(U, V) * k:.0f} x {min(U, V) * k:.0f} mm"
      f"{' (sideways, top toward +y)' if ROT else ''}, x {X0:.0f}-{X1:.0f}, y {Y0:.0f}..{Y1:.0f} mm", flush=True)

# Registration marks, laid out as a frame. "ramp" runs from the shallow end to the deep end of the
# fading stroke; "full" is the finished mark; "axis" is the direction the fading stroke runs.
FX0, FX1, FY0, FY1 = X0 - a.margin, X1 + a.margin, Y0 - a.margin, Y1 + a.margin
leg = min(LEG_MM, 0.35 * (FY1 - FY0), 0.35 * (FX1 - FX0))     # equal legs, short enough to leave gaps
marks = []
for nx, cx, sx in (("near", FX0, 1), ("far", FX1, -1)):
    for ny, cy, sy in (("right", FY0, 1), ("left", FY1, -1)):
        corner, a_end, b_end = (cx, cy), (cx, cy + sy * leg), (cx + sx * leg, cy)
        marks.append({"name": f"{nx}-{ny}", "axis": "y", "ramp": [a_end, corner], "full": [a_end, corner, b_end]})
xm, ym = (FX0 + FX1) / 2, (FY0 + FY1) / 2
long_x = FX1 - FX0 >= FY1 - FY0
if long_x or FX1 - FX0 > 60:                                    # side dashes run ALONG their side
    for ny, cy in (("right", FY0), ("left", FY1)):
        far_end, near_end = (xm + leg / 2, cy), (xm - leg / 2, cy)
        marks.append({"name": f"mid-{ny}", "axis": "x", "ramp": [far_end, near_end], "full": [far_end, near_end]})
if not long_x or FY1 - FY0 > 60:
    for nx, cx in (("near", FX0), ("far", FX1)):
        e0, e1 = (cx, ym + leg / 2), (cx, ym - leg / 2)
        marks.append({"name": f"mid-{nx}", "axis": "y", "ramp": [e0, e1], "full": [e0, e1]})
for mk in marks:
    (ax, ay), (bx, by) = mk["ramp"]
    mk["look"] = (min(ax, bx) - 8, (ay + by) / 2, a.up)          # the mark sits just ahead of the pen tip
    mk["at"] = ((ax + bx) / 2, (ay + by) / 2)
border = [[(FX0, FY0), (FX0, FY1)], [(FX0, FY1), (FX1, FY1)], [(FX1, FY1), (FX1, FY0)], [(FX1, FY0), (FX0, FY0)]]

if logo:
    marks, border = [], []
if portrait:
    try:
        for path in [*strokes, *border]:
            for point in path: zf(*point)
    except ValueError as exc:
        ap.error(str(exc))
    strokes = [part for path in strokes for part in pc.inward(path)]
    border = [part for path in border for part in pc.inward(path)]
    for mk in marks:
        # Each tick is an L or a dash, with at most one X direction.
        mk["full"], = pc.inward(mk["full"])
        x, y = mk["at"]
        mk["look"] = (max(214, x - 17), y, a.up)

P = pc.pose if portrait else lambda x, y, z: {"position_mm": [round(x, 1), round(y, 1), round(z, 2)], "orientation": O}
def step(goal, way=(), speed=14, times=None):
    if portrait: speed = min(speed, 5)
    m = {"goal": goal, "max_joint_speed_degrees_per_second": speed}
    if way:
        m["waypoints"] = [{"at": w} for w in way]
    if times:
        for w, t in zip(m.get("waypoints", []), times):
            w["at_seconds"] = t
        m["at_seconds"] = times[-1]
    return {"arms": {ARM: m}}
last_target = None
def feedback(target):
    try:
        r = subprocess.run([R, "state", "--raw"], capture_output=True, text=True, timeout=3)
    except subprocess.TimeoutExpired:
        sys.exit("RUA state timed out. Inspect the arm before resuming.")
    if r.returncode:
        sys.exit("Cannot verify RUA state. Inspect the arm before resuming.")
    try:
        arms = json.loads(r.stdout)["arms"]
        actual = pe.measured(arms)
        pe.check_position(actual, target, logo=logo)
    except (ValueError, TypeError, KeyError) as exc:
        sys.exit(f"Drawing stopped. {exc}. Inspect the marker before resuming.")
    return actual

def run(steps, why):
    global last_target
    if portrait:
        # Check the final ink position separately before sending the lift.
        start = 0
        for i, item in enumerate(steps):
            goal = item["arms"][ARM]["goal"]["position_mm"]
            next_up = i+1 < len(steps) and steps[i+1]["arms"][ARM]["goal"]["position_mm"][2] == pc.UP
            if goal[2] != pc.UP and not next_up and i != len(steps)-1:
                continue
            moves = steps[start:i+1]
            lifting = goal[2] == pc.UP and last_target is not None and last_target[2] != pc.UP
            if lifting:
                if start != i or goal[:2] != last_target[:2] or not item["arms"][ARM].get("waypoints"):
                    sys.exit("Lateral travel requested before a verified lift")
                # Use measured positions to detect drift, not as new command targets.
                # Changing XY or angle while the tip is loaded can drag it through the ink.
                origin = actual if i > 0 else feedback(last_target)
            else:
                feedback(last_target)
            ok, msg = dispatch(moves, why)
            if not ok: return False, msg
            last_target = goal
            actual = feedback(goal)
            if lifting and math.dist(actual[:2], origin[:2]) >= 4:
                sys.exit("Lateral tool error at clearance height. Inspect the arm before resuming.")
            print("RUA endpoint", json.dumps(dict(goal_mm=goal, tool_mm=actual)), flush=True)
            start = i+1
        return True, ""
    return dispatch(steps, why)

def dispatch(steps, why):
    r = subprocess.run([R, "job", "run", "-", "--purpose", why], input=json.dumps({"steps": steps}), capture_output=True, text=True)
    return r.returncode == 0, r.stdout + r.stderr
def why(msg):
    """The server's own words for a refusal, from a job's output."""
    import re
    found = [m for m in re.findall(r'"(?:detail|reason)":"([^"]*)"', msg) if "joint error" not in m]
    return "; ".join(found[-2:]) or msg[-120:].strip()
def state():
    try:
        return json.loads(subprocess.run([R, "state", "--raw"], capture_output=True, text=True).stdout)["arms"][0]
    except Exception:
        return {}
def recover():
    """After a failed job: wait for the arm to be holding again, then lift the pen straight up."""
    if portrait: sys.exit("portrait job failed. Inspect the arm and sheet before restarting")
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
        if r.returncode: sys.exit("RUA pose preview failed")
        for p, res in zip(poses[i:i + 40], json.loads(r.stdout)["results"], strict=True):
            an = res["answer"]
            if not (an.get("status") == "projected" and an["projection"]["outcome"].get("within_tolerance")):
                bad.append(p["position_mm"])
    return bad
def photo(tag):
    dd = OUT / tag
    subprocess.run(["rm", "-rf", str(dd)]); time.sleep(0.6)
    subprocess.run([R, "observation", "--camera", os.environ.get("RUA_WRIST_CAMERA", "host3_arm18_wrist"), "--output", str(dd)], capture_output=True)
    return Image.open(dd / "000.jpg").convert("RGB")
def pen_path(pts, zs, corners=()):
    """Pen down at pts[0], follow pts at heights zs (stopping at the indexes in corners), lift."""
    legs, i0 = [], 0
    for i1 in [*corners, len(pts) - 1]:
        if portrait:
            points = [P(*pts[j], zs[j]) for j in range(i0, i1+1)]
            legs.extend(pe.ink_moves(points, step))
            i0 = i1
            continue
        seg, t, times = list(range(i0, i1 + 1)), 0.0, []
        for i in seg[1:]:
            t += max(math.dist(pts[i - 1], pts[i]), 0.2) / a.pace; times.append(round(t, 3))
        # the server rejects a timed move with no joint travel, so very short legs go untimed
        legs.append(step(P(*pts[i1], zs[i1]), [P(*pts[i], zs[i]) for i in seg[1:-1]], 16, times if t * a.pace >= 2.0 and not os.environ.get("DRAW_UNTIMED") else None)); i0 = i1
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    down = [P(x0, y0, a.up - (a.up - zs[0]) * i / 4) for i in (1, 2, 3)]
    upw = [P(x1, y1, zs[-1] + (a.up - zs[-1]) * i / 4) for i in (1, 2, 3)]
    if portrait:
        end = P(x1, y1, zs[-1])
        lift = pe.vertical_lift(end["position_mm"], end["orientation"]["quaternion"])
        up = step(lift[-1], lift[:-1], speed=4)
    else:
        up = step(P(x1, y1, a.up), upw, 7)
    return [step(P(x0, y0, a.up)), step(P(x0, y0, zs[0]), down, 7), *legs, up]
def pen_jobs(pts, zs, corners, holds):
    """pen_path cut into separate jobs at the hold points: [(steps, seconds to wait afterwards), ...]."""
    jobs = []
    start = 0
    for end in [*sorted(holds), len(pts)-1]:
        turns = [i-start for i in corners if start < i < end]
        moves = pen_path(pts[start:end+1], zs[start:end+1], turns)
        # Preserve a single descent and lift across all holds in this stroke.
        if start: moves = moves[2:]
        if end in holds: moves = moves[:-1]
        if not moves: sys.exit("no motion between holds")
        jobs.append((moves, holds.get(end, 0.0)))
        start = end
    return jobs
def prep(s):
    """A stroke ready to draw: points under 1 mm apart dropped, and the indexes where the pen must stop (turns over 25 degrees)."""
    kept = [s[0]]
    for q in s[1:-1]:
        if math.dist(kept[-1], q) >= 1.0: kept.append(q)
    if len(kept) > 1 and math.dist(kept[-1], s[-1]) < 1.0: kept.pop()
    s = kept + [s[-1]]
    def turn(i):
        d = math.atan2(s[i + 1][1] - s[i][1], s[i + 1][0] - s[i][0]) - math.atan2(s[i][1] - s[i - 1][1], s[i][0] - s[i - 1][0])
        return abs(math.degrees((d + math.pi) % math.tau - math.pi))
    return s, [i for i in range(1, len(s) - 1) if turn(i) > 25]      # the server refuses sharp turns mid-move
def pause_points(s, corners, span=9.0, lateral=False):
    """Where a message pause may go: after half a second of drawing, where the pen runs straight on for `span` mm each side."""
    along = [0.0]
    for p0, p1 in zip(s, s[1:]): along.append(along[-1] + math.dist(p0, p1))
    def straight(i):
        b0 = max((k for k in range(i) if along[i] - along[k] >= span), default=None)
        b1 = min((k for k in range(i + 1, len(s)) if along[k] - along[i] >= span), default=None)
        if b0 is None or b1 is None or any(b0 <= c <= b1 for c in corners): return False
        d = math.atan2(s[b1][1] - s[i][1], s[b1][0] - s[i][0]) - math.atan2(s[i][1] - s[b0][1], s[i][0] - s[b0][0])
        return abs(math.degrees((d + math.pi) % math.tau - math.pi)) < 18
    out, since = [], 0.0
    for i in range(1, len(s) - 1):
        since += along[i] - along[i - 1]
        # A tiny move along camera depth can be indistinguishable from a hold.
        if lateral:
            left = out[-1] if out else 0
            if abs(s[i][1]-s[left][1]) < 4 or abs(s[i][1]-s[-1][1]) < 4:
                continue
        if since >= 0.5 * a.pace and straight(i): out.append(i); since = 0.0
    return out
def plan_message(picture, message):
    """Prefer visible lateral motion. Keep the original capacity for long messages."""
    import timing_code
    if tx:
        plan = []
        remaining = list(tx.words[tx.sent:])
        for path in [*picture, *border]:
            if not remaining and len(plan) >= len(picture):
                break
            frame = len(plan) >= len(picture)
            pts = packets.carrier(path) if remaining else None
            if pts:
                holds = {i: timing_code.SHORT if s == "S" else timing_code.LONG
                         for i,s in enumerate(remaining.pop(0), 1)}
                plan.append((pts, [], holds))
            elif not frame:
                plan.append((*prep(path), {}))
        if len(remaining) == len(tx.words) - tx.sent:
            sys.exit("No straight lateral stroke of at least 63.5 mm available for a packet")
        print(f"packet mode: {tx.sent} previously completed, {len(remaining)} deferred to later drawings")
        return plan, "".join(remaining)
    if logo and a.dense_logo:
        paths = [prep(s) for s in picture]
        pending = list(timing_code.symbols(message))
        plan = []
        for (pts, corners), slots in zip(paths, logo_path.dense_slots(paths), strict=True):
            holds = {}
            for i in sorted(slots):
                if not pending: break
                holds[i] = timing_code.LONG if pending.pop(0) == "L" else timing_code.SHORT
            plan.append((pts, corners, holds))
        print("Dense logo holds can be difficult to distinguish in the side view.")
        return plan, pending
    initial = a.pace
    for lateral in ([True, False] if portrait else [False]):
        for pace in (initial, 10.0, 7.0, 5.0):
            if pace > initial: continue
            a.pace = pace
            pending = list(timing_code.symbols(message))
            plan = []
            for st in [*picture, *(resample(side) for side in border)]:
                if len(plan) >= len(picture) and not pending: break
                pts, corners = prep(st)
                holds = {}
                for i in pause_points(pts, corners, span=5.5 if logo else 9.0, lateral=lateral):
                    if not pending: break
                    holds[i] = timing_code.LONG if pending.pop(0) == "L" else timing_code.SHORT
                plan.append((pts, corners, holds))
            if not pending:
                if portrait and not lateral:
                    print("Warning: message needs low-visibility pauses. Shorten it for the side camera.", flush=True)
                return plan, pending
    return plan, pending
def fit(cal):
    c = np.array([[float(v) for v in s.split(",")] for s in cal])
    if c.ndim != 2 or c.shape[1] != 3 or len(c) < 3 or not np.isfinite(c).all():
        ap.error("need at least three finite X,Y,Z measurements")
    if np.linalg.matrix_rank(np.c_[c[:, :2], np.ones(len(c))]) < 3:
        ap.error("calibration points must span both axes")
    quad = len(c) >= 6
    def feats(x, y):                                  # sag follows the distance from the base, so fit on that
        r = math.hypot(x, y) - 200.0
        return [1.0, r, y] + ([r * r] if quad else [])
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
    sc = 4                                                 # pixels per mm; seen from the robot: +x up, +y left
    if a.paper is not None:
        vx0, vx1 = a.paper - 8, a.paper + a.paper_size[0] + 8
        vy0, vy1 = a.y_center - a.paper_size[1] / 2 - 8, a.y_center + a.paper_size[1] / 2 + 8
    else:
        vx0, vx1, vy0, vy1 = FX0 - 10, FX1 + 10, FY0 - 10, FY1 + 10; sc = 8
    px = lambda p: ((vy1 - p[1]) * sc, (vx1 - p[0]) * sc)
    im = Image.new("RGB", (int((vy1 - vy0) * sc), int((vx1 - vx0) * sc)), (120, 110, 100) if a.paper is not None else (252, 250, 244))
    dr = ImageDraw.Draw(im)
    if a.paper is not None:
        hy, pm = a.paper_size[1] / 2, a.paper_margin
        sheet = [(a.paper, a.y_center - hy), (a.paper + a.paper_size[0], a.y_center + hy)]
        dr.rectangle([px((sheet[1][0], sheet[1][1])), px((sheet[0][0], sheet[0][1]))], fill=(252, 250, 244))
        dr.rectangle([px((sheet[1][0] - pm, sheet[1][1] - pm)), px((sheet[0][0] + pm, sheet[0][1] + pm))], outline=(200, 200, 200), width=2)
        for rr, col in ((a.reach[0], (220, 120, 90)), (a.reach[1], (220, 120, 90))):   # reach limits
            arc = [(rr * math.cos(t), rr * math.sin(t)) for t in np.linspace(-1.4, 1.4, 200)]
            dr.line([px(q) for q in arc], fill=col, width=3)
    if a.border:
        for side in border: dr.line([px(q) for q in side], fill=(150, 170, 200), width=sc)
    for st in strokes: dr.line([px(q) for q in st], fill=(30, 40, 70), width=sc, joint="curve")
    for mk in marks: dr.line([px(q) for q in mk["full"]], fill=(40, 70, 150), width=sc, joint="curve")
    if a.message:
        plan, left = plan_message(strokes, a.message)
        in_pic = sum(len(h) for _, _, h in plan[:len(strokes)]); on_frame = sum(len(h) for _, _, h in plan[len(strokes):])
        print(f"hidden message: {pause_count} pauses including STOP: {in_pic} in the picture, {on_frame} on {len(plan) - len(strokes)} frame sides, pause spacing based on {a.pace:g} mm/s"
              + (f"; {len(left)} do NOT fit" if left else "; all fit"))
        for i_path, (pts, _, holds) in enumerate(plan):
            if i_path >= len(strokes): dr.line([px(q) for q in pts], fill=(30, 40, 70), width=sc)
            for i in holds: dr.ellipse([px(pts[i])[0] - 5, px(pts[i])[1] - 5, px(pts[i])[0] + 5, px(pts[i])[1] + 5], fill=(190, 60, 50))
    if logo:
        if not a.message:
            plan = [prep(s) + ({},) for s in strokes]
            left = []
        (OUT / "logo-plan.json").write_text(json.dumps({"paths": plan, "missing": len(left)}))
    im.save(OUT / "preview_frame.png"); print("preview:", OUT / "preview_frame.png")
    if not logo: print(f"frame {FX1 - FX0:.0f} x {FY1 - FY0:.0f} mm at x {FX0:.0f}-{FX1:.0f}, y {FY0:.0f}..{FY1:.0f}; {len(marks)} marks, legs {leg:.1f} mm")
    if a.paper is not None:
        print(f"sheet x {a.paper:.0f}-{a.paper + a.paper_size[0]:.0f}, y {a.y_center - a.paper_size[1] / 2:.0f}..{a.y_center + a.paper_size[1] / 2:.0f}; "
              f"gap to sheet edge: near {FX0 - a.paper:.0f}, far {a.paper + a.paper_size[0] - FX1:.0f}, sides {a.paper_size[1] / 2 - max(abs(FY0 - a.y_center), abs(FY1 - a.y_center)):.0f} mm")
    sys.exit(0)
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
    if not portrait:
        touch = fit(a.cal)
        def zf(x, y):
            z = touch(x, y) - a.press
            if not a.min_z <= z < a.up: ap.error("upright calibration outside height limits")
            return z
    if a.mode == "ticks":
        tiles = []
        paths = [dense(mk["full"])[0] for mk in chosen]
        if a.border: paths.extend(resample(side) for side in border)
        bad = reachable([P(*p, z) for path in paths for p in path for z in (zf(*p), a.up)]
                        + [P(*mk["look"]) for mk in chosen])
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
        plan, pending = plan_message([s for _, s in todo], a.message) if a.message else ([prep(s) + ({},) for _, s in todo], [])
        labels = [f"stroke {n}/{len(strokes)}" for n, _ in todo] + ["frame side"] * (len(plan) - len(todo))
        if a.message:
            print(f"hidden message: {len(a.message)} characters, {pause_count} pauses including STOP; pause spacing based on {a.pace:g} mm/s"
                  + (f"; {len(plan) - len(todo)} frame sides are drawn to carry part of it" if len(plan) > len(todo) else ""), flush=True)
            if pending and logo: sys.exit("Message does not fit the logo alone. Nothing was drawn.")
            if pending and not tx: sys.exit(f"hidden message: {len(pending)} pauses do not fit even with the frame. Nothing was drawn; use a shorter message.")
            bad = reachable([P(*p, z) for s, _, _ in plan[len(todo):] for p in s for z in (zf(*p), a.up)])
            if bad: sys.exit(f"frame unreachable: {bad[:6]}")
        prepared = [(label, s, corners, holds, [zf(*p) for p in s]) for label, (s, corners, holds) in zip(labels, plan, strict=True)]
        jobs = [pen_jobs(s, zs, corners, holds) for _, s, corners, holds, zs in prepared]
        if portrait:
            bad = reachable([pose for stroke in jobs for moves, _ in stroke for pose in pe.poses(moves)])
            if bad: sys.exit(f"unreachable trajectory: {bad[:6]}")
        if tx: tx.save(tx.sent)  # verify checkpoint storage before dispatch
        broken = False
        completed = 0
        for (label, s, corners, holds, zs), stroke_jobs in zip(prepared, jobs, strict=True):
            if holds:
                for k, (job, wait) in enumerate(stroke_jobs):
                    ok, msg = run(job, f"Draw {label}, part {k + 1}")
                    if not ok:
                        print(f"  {label}: part {k + 1} failed ({why(msg)}); the hidden message is broken from here", flush=True)
                        broken = True
                        if not recover(): sys.exit("arm did not come back within a minute; stopping")
                        for _s, _c, h in plan: h.clear()
                        break
                    if wait:
                        start = time.monotonic()
                        time.sleep(wait)
                        completed += 1
                        print(f"completed pause {completed} of {pause_count}, requested {wait:.2f}s, elapsed {time.monotonic()-start:.3f}s", flush=True)
                else:
                    if tx:
                        tx.save(tx.sent + 1)  # only after the final move and checked lift
                    print(f"{label}: ok, {len(holds)} pauses", flush=True)
                continue
            ok, msg = run(stroke_jobs[0][0], f"Draw {label}")
            if not ok: print(f"  {label}: failed: {why(msg)} | {msg[-400:].strip()}", flush=True)
            if portrait and not ok:
                sys.exit("Portrait job failed. No automatic redraw. Inspect the arm before resuming.")
            if not ok and "require a stop" in msg:
                print(f"  {label}: server wants more stops; redrawing with a stop at every point", flush=True)
                recover()
                run_retry(pen_path(s, zs, list(range(1, len(s) - 1))), f"Draw {label}")
            elif not ok:
                if not recover(): sys.exit("arm did not come back within a minute; stopping")
                run_retry(pen_path(s, zs, corners), f"Draw {label}")
            print(f"{label}: ok", flush=True)
        if tx:
            print(f"sender progress: {tx.sent}/{len(tx.words)} packets through verified lifts")
        elif a.message: print("hidden message: all of it was sent" if not broken and completed == pause_count else "hidden message incomplete", flush=True)
        # Wrist photos that together cover the picture: each sees about 45 mm ahead and 40 mm to each side.
        ny = max(1, math.ceil((Y1 - Y0) / 80)); nx = max(1, math.ceil((X1 - X0) / 45))
        tiles = []
        for ix in range(nx):
            for iy in range(ny):
                lx, ly = X0 - (17 if portrait else 7) + ix * 45, Y1 - (iy + 0.5) * (Y1 - Y0) / ny
                if portrait: lx = max(214, lx)
                if math.hypot(lx, ly) > a.reach[1] - 3: continue
                run_retry([step(P(lx, ly, a.up))], "Look at the drawing")
                tiles.append((ix, iy, photo(f"view_{ix}_{iy}").resize((480, 360), Image.LANCZOS)))
        sheet = Image.new("RGB", (480 * ny, 360 * nx), (255, 255, 255))
        for ix, iy, t in tiles: sheet.paste(t, (480 * iy, 360 * (nx - 1 - ix)))   # far rows on top, +y on the left
        sheet.save(OUT / f"views_{hi}.jpg"); print("photos:", OUT / f"views_{hi}.jpg")
