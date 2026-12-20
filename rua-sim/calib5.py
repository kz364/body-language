"""5-minute marker calibration for writing on paper with the cloud SO-101.

Steps (about 5 minutes):
  1. Health snapshot: faults, interlocks, mode, marker visible in phone_side.
  2. Touch 4 points (left, right and beyond the centre, then the centre) by lowering 1 mm at a
     time and photographing the tip. Contact is when the tip stops following the
     arm in the photo. Gives the paper plane (height and tilt).
  3. Height table at the centre: commanded vs measured tool z at +10/+5/+2 mm,
     from above and from below (sag and slack in the vertical direction).
  4. Test square in the air at writing speed; tracking error, temperature and
     voltage from the controller trace.
  5. Reference photo with the tip 3 mm above the centre: tip pixel and mm/pixel
     scale, used by check10.py.

Writes calibration.json next to this script. Needs the arm connected and enabled
(mode holding), the marker in the gripper and the yellow card behind it.

Usage: python calib5.py --start-z 82 [--center X Y] [--spread 20] [--dry-run]
       python calib5.py            # reuses the last calibration's contact + 8 mm
"""
import argparse, gzip, json, math, sys, tempfile, time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from calib_common import (ARM, CALIBRATION, OUT, find_tip, health, move, observe,  # noqa: E402
                          plane_z, preview, rua, save, tool_z)

ap = argparse.ArgumentParser()
ap.add_argument("--start-z", type=float, help="tool z (mm) to start lowering from, a few mm above the paper")
ap.add_argument("--center", type=float, nargs=2, help="paper centre (mm); default: the last calibration, else where the marker is now")
ap.add_argument("--spread", type=float, default=20.0, help="distance (mm) of the outer touch points from the centre")
ap.add_argument("--max-depth", type=float, default=16.0, help="give up a touch after lowering this far (mm)")
ap.add_argument("--press", type=float, default=0.5, help="how far below contact (mm) to put the pen-down height")
ap.add_argument("--speed", type=float, default=20.0, help="test-square joint speed (deg/s), as in write_real.py")
ap.add_argument("--skip-square", action="store_true")
ap.add_argument("--dry-run", action="store_true", help="check reach and the camera, move nothing")
a = ap.parse_args()

prev = json.loads(CALIBRATION.read_text()) if CALIBRATION.exists() else None
if a.center is None:
    a.center = prev["center_mm"] if prev else [round(v, 1) for v in observe()[0][:2]]
    print(f"Centre {a.center}")
cx, cy = a.center
if a.start_z is None:
    if not prev:
        sys.exit("Give --start-z (a tool z a few mm above the paper); there is no earlier calibration.")
    a.start_z = round(plane_z(prev, cx, cy) + prev.get("z_offset_mm", 0) + 8, 1)
    print(f"Starting {a.start_z} mm (last contact + 8 mm)")

# Beside and beyond the centre: close to the base the marker cannot point down at this height.
points = [(cx, cy - a.spread), (cx, cy + a.spread), (cx + a.spread, cy), (cx, cy)]
t_start = time.time()
log = lambda msg: print(f"[{time.time() - t_start:5.0f}s] {msg}", flush=True)

# 1. Health and reach --------------------------------------------------------
xyz, arm, img = observe("start.jpg")
issues = health(arm)
tip = find_tip(img)
log(f"tool at {[round(v, 1) for v in xyz]}, tip pixel {tip}")
if tip is None:
    issues.append("marker tip not found in phone_side (is the yellow card behind it?)")
need = [(x, y, z) for x, y in points for z in (a.start_z, a.start_z - a.max_depth)]
need += [(cx - 15, cy - 15, a.start_z - 5), (cx + 15, cy + 15, a.start_z - 5)]
bad = preview(need)
if bad:
    issues.append(f"unreachable: {bad[:4]}")
if issues:
    sys.exit("Not starting:\n  " + "\n  ".join(issues))
log(f"reach OK for {len(need)} poses")
if a.dry_run:
    log("dry run: nothing moved")
    sys.exit(0)


def touch(x, y):
    """Lower 1 mm at a time until the tip stops following. Returns a dict or None."""
    ok, detail = move(x, y, a.start_z, speed=10, purpose=f"Calibrate: above touch point {x:.0f},{y:.0f}")
    if not ok:
        log(f"could not reach start above {x},{y}: {detail}")
        return None
    rows = []  # (measured z, tip y)
    z = a.start_z
    while z >= a.start_z - a.max_depth:
        move(x, y, z, speed=5, purpose=f"Calibrate: touch test at {z:.0f} mm")
        mz_xyz, arm, img = observe()
        t = find_tip(img)
        if t is None:
            log(f"  z {z:.0f}: tip not visible, stopping this point")
            break
        rows.append((tool_z(arm), t[1]))
        if len(rows) >= 4:
            zs, ys = np.array(rows[:-1]).T
            scale = -np.polyfit(zs, ys, 1)[0]  # px per mm, tip moves down (y up) as z falls
            (zp, yp), (zn, yn) = rows[-2], rows[-1]
            expected = scale * (zp - zn)
            if scale > 0.5 and (yn - yp) < 0.35 * expected:
                contact = zp - (yn - yp) / scale
                move(x, y, contact + 6, speed=8, purpose="Calibrate: lift after touch")
                img.save(OUT / f"touch_{x:.0f}_{y:.0f}.jpg")
                log(f"  contact at z {contact:.1f} mm (tip pixel y {yn}, {scale:.2f} px/mm)")
                return {"x": x, "y": y, "contact_z_mm": round(contact, 2), "paper_y_px": int(yn),
                        "scale_px_per_mm": round(float(scale), 3), "samples": rows}
        z -= 1
    move(x, y, a.start_z, speed=8, purpose="Calibrate: lift, no contact found")
    log(f"  no contact found at {x},{y} within {a.max_depth} mm")
    return None


# 2. Touch points -------------------------------------------------------------
OUT.mkdir(parents=True, exist_ok=True)
touches = []
for x, y in points:
    log(f"touch {x:.0f},{y:.0f}")
    t = touch(x, y)
    if t is None:
        sys.exit("Calibration stopped: a touch point failed. Nothing was saved.")
    touches.append(t)
A = np.array([[1, t["x"], t["y"]] for t in touches])
zc = np.array([t["contact_z_mm"] for t in touches])
plane, *_ = np.linalg.lstsq(A, zc, rcond=None)
resid = zc - A @ plane
tilt = (math.degrees(math.atan(plane[1])), math.degrees(math.atan(plane[2])))
log(f"paper plane z = {plane[0]:.1f} + {plane[1]:.4f}x + {plane[2]:.4f}y; tilt {tilt[0]:.2f} deg along x, "
    f"{tilt[1]:.2f} deg along y; fit residual max {abs(resid).max():.2f} mm")
center = touches[-1]
c_contact = center["contact_z_mm"]

# 3. Height table -------------------------------------------------------------
heights = [h for h in (10, 5, 2) if (cx, cy, c_contact + h) not in preview([(cx, cy, c_contact + h) for h in (10, 5, 2)])]
table = {"down": {}, "up": {}}
for h in heights:  # from above
    move(cx, cy, c_contact + h, speed=8, purpose=f"Calibrate: +{h} mm from above")
    table["down"][h] = round(tool_z(observe()[1]) - (c_contact + h), 2)
move(cx, cy, c_contact + 1, speed=5, purpose="Calibrate: +1 mm")
for h in reversed(heights):  # from below
    move(cx, cy, c_contact + h, speed=8, purpose=f"Calibrate: +{h} mm from below")
    table["up"][h] = round(tool_z(observe()[1]) - (c_contact + h), 2)
slack = {h: round(table["up"][h] - table["down"][h], 2) for h in heights}
log(f"measured minus commanded z (mm), from above {table['down']}, from below {table['up']}, slack {slack}")

# 4. Test square in the air at writing speed ---------------------------------
stroke = None
if not a.skip_square:
    zs = c_contact + 5
    sq = [(cx - 15, cy - 15, zs), (cx - 15, cy + 15, zs), (cx + 15, cy + 15, zs), (cx + 15, cy - 15, zs)]
    move(*sq[0], speed=10, purpose="Calibrate: square start")
    t0 = time.time_ns()
    ok, detail = move(*sq[0], speed=a.speed, via=sq[1:], purpose="Calibrate: 30 mm square in the air")
    t1 = time.time_ns()
    stroke = {"completed": ok, "seconds": round((t1 - t0) / 1e9, 2)}
    log(f"square {'done' if ok else 'FAILED'} in {stroke['seconds']} s")
    time.sleep(2)
    rc, out, err = rua("debug", "traces", "list")
    try:
        d = tempfile.mkdtemp(prefix="trace-")
        newest = json.loads(out)[0]["id"]
        rc, out, err = rua("debug", "traces", "pull", "--output", d, newest)
        path = json.loads(out)[0]
        rows = [json.loads(l) for l in gzip.open(path, "rt")]
        win = [r for r in rows if t0 - 5e8 <= int(r["capturedUnixNano"]) <= t1 + 5e8]
        allt = [v for r in rows for v in r.get("temperaturesCelsius", [])]
        allv = [v for r in rows for v in r.get("voltagesVolts", [])]
        stroke["trace_rows"] = len(win)
        if win:
            err_deg = [max(abs(r["positions"][j] - r["command"][j]) for r in win if r.get("command")) for j in range(5)]
            stroke["max_tracking_error_deg"] = [round(math.degrees(e), 2) for e in err_deg]
        stroke["max_temperature_c"] = max(allt) if allt else None
        stroke["min_voltage_v"] = min(allv) if allv else None
        if not win:
            stroke["note"] = "trace segment for the square not uploaded yet; temperature/voltage are from the newest segment"
        log(f"trace: {stroke}")
    except Exception as e:  # trace upload lags; calibration still valid
        stroke["note"] = f"no trace: {e}"
        log(stroke["note"])

# 5. Reference photo 3 mm above the centre -----------------------------------
hover = c_contact + 3
move(cx, cy, hover + 5, speed=8, purpose="Calibrate: above reference")
move(cx, cy, hover, speed=5, purpose="Calibrate: reference 3 mm above paper")
xyz, arm, img = observe("reference.jpg")
t = find_tip(img)
if t is None:
    sys.exit("Tip not visible at the reference pose. Nothing was saved.")
zh = tool_z(arm)
scale = (center["paper_y_px"] - t[1]) / (zh - c_contact) if zh - c_contact > 0.5 else center["scale_px_per_mm"]
log(f"reference: tool z {zh:.1f}, tip pixel y {t[1]}, scale {scale:.2f} px/mm "
    f"(descent gave {center['scale_px_per_mm']:.2f})")

down = round(plane_z({"plane": plane}, cx, cy) - a.press, 1)
cal = {
    "created": time.strftime("%Y-%m-%d %H:%M:%S"),
    "arm": ARM,
    "center_mm": [cx, cy],
    "touches": touches,
    "plane": [round(float(v), 5) for v in plane],
    "plane_residual_mm": [round(float(v), 2) for v in resid],
    "tilt_deg": [round(v, 3) for v in tilt],
    "z_offset_mm": 0.0,
    "press_mm": a.press,
    "height_error_mm": table,
    "vertical_slack_mm": slack,
    "stroke": stroke,
    "reference": {"x": cx, "y": cy, "hover_above_mm": 3, "paper_y_px": center["paper_y_px"],
                  "tip_y_px": int(t[1]), "tip_x_px": int(t[0]), "scale_px_per_mm": round(float(scale), 3)},
    "recommended": {"down": down, "up": round(down + 8, 1)},
    "checks": [],
}
save(cal)
log(f"saved {CALIBRATION}. For write_real.py: --down {down} --up {down + 8:.1f}  (or --calibration)")
