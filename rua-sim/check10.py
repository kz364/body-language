"""10-second marker check before each drawing.

Moves the tip to 3 mm above the paper centre (by the current calibration), takes one
phone_side photo, and measures the real gap between tip and paper from the saved
reference pixel and scale. The difference becomes z_offset_mm in calibration.json,
so a marker that slid in the gripper is corrected without a full calibration.

Says to rerun calib5.py if the marker moved more than --limit mm, the tip is not
visible, or the arm reports a fault. Only valid while the phone has not moved.

Usage: python check10.py [--limit 1.5] [--no-move]
"""
import argparse, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from calib_common import find_tip, health, load, move, observe, plane_z, save, tool_z  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--limit", type=float, default=1.5, help="largest marker shift (mm) to correct without recalibrating")
ap.add_argument("--no-move", action="store_true", help="measure at the current pose (already at the reference)")
a = ap.parse_args()

t0 = time.time()
cal = load()
ref = cal["reference"]
x, y = ref["x"], ref["y"]
old = cal.get("z_offset_mm", 0.0)
target = plane_z(cal, x, y) + old + ref["hover_above_mm"]
if not a.no_move:
    ok, detail = move(x, y, target, speed=15, purpose="Check: marker 3 mm above paper")
    if not ok:
        sys.exit(f"FAIL: could not reach the check pose: {detail}")
xyz, arm, img = observe("check.jpg")
problems = health(arm)
tip = find_tip(img)
if tip is None:
    sys.exit("FAIL: marker tip not visible. Check the marker and the yellow card, then run calib5.py.")

gap = (ref["paper_y_px"] - tip[1]) / ref["scale_px_per_mm"]
contact_now = tool_z(arm) - gap
offset = round(contact_now - plane_z(cal, x, y), 2)
shift = round(offset - old, 2)
down = round(plane_z(cal, x, y) + offset - cal.get("press_mm", 0.5), 1)

cal["z_offset_mm"] = offset
cal["recommended"] = {"down": down, "up": round(down + 8, 1)}
cal.setdefault("checks", []).append({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "gap_mm": round(gap, 2),
                                     "offset_mm": offset, "shift_mm": shift, "tip_px": [int(tip[0]), int(tip[1])]})
save(cal)

status = "OK"
if abs(shift) > a.limit:
    status = "RECALIBRATE"
    problems.append(f"marker moved {shift:+.1f} mm since the last check (limit {a.limit}); run calib5.py")
if problems:
    status = "RECALIBRATE" if status == "RECALIBRATE" else "WARN"
print(f"{status} in {time.time() - t0:.1f}s: tip {gap:.1f} mm above paper (expected {ref['hover_above_mm']}), "
      f"marker shift {shift:+.2f} mm, offset now {offset:+.2f} mm")
for p in problems:
    print("  " + p)
print(f"write_real.py --calibration  (= --down {down} --up {down + 8:.1f})")
sys.exit(0 if status == "OK" else 1)
