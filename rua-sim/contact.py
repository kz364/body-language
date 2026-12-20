"""Find the pencil-touch height from the phone view.

Lowers the arm 1 mm at a time at (x, y). After each step it photographs from the
phone and measures the red pencil below the gripper: its bottom edge and its
visible length. Before contact the whole pencil moves down with the arm; after
contact the bottom stops moving (and the red part shortens or the pencil bends).

Usage: python contact.py X Y Z_START Z_END
"""
import json, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw

R = "/Users/xinyichen/rua/target/debug/rua"; ARM = "host3-robot2-arm1"
OUT = "/Users/xinyichen/rua-sim/cloud-obs/contact"
x, y, z0, z1 = (float(v) for v in sys.argv[1:5])
STEP = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0


ROI = (560, 380, 860, 720)  # rotated-image box around the pencil (left, top, right, bottom)


def measure(img):
    l, t, rr, bb = ROI
    a = np.asarray(img.crop(ROI)).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    red = (r > 140) & (r > g + 70) & (r > b + 60)
    ys, xs = np.nonzero(red)
    if len(ys) < 50:
        return None
    # keep the biggest vertical run: the pencil column
    col = int(np.median(xs))
    sel = np.abs(xs - col) < 25
    ys, xs = ys[sel], xs[sel]
    return int(ys.min()) + t, int(ys.max()) + t, col + l


rows, tiles = [], []
z = z0
while z >= z1 - 1e-6:
    job = {"steps": [{"arms": {ARM: {"goal": {"position_mm": [x, y, z], "orientation": {"approach": "down", "jaw_yaw_degrees": 90}},
                                     "max_joint_speed_degrees_per_second": 5}}}]}
    subprocess.run([R, "job", "run", "-", "--purpose", f"Find paper: tip test at {z} mm"], input=json.dumps(job), capture_output=True, text=True)
    out = json.loads(subprocess.run([R, "observation", "--camera", "phone_side", "--output", OUT], capture_output=True, text=True).stdout)
    tz = out["state"]["arms"][0]["tool"]["position_mm"][2]
    img = Image.open(f"{OUT}/000.jpg").rotate(90, expand=True)
    m = measure(img)
    if m:
        top, bot, col = m
        rows.append((z, tz, top, bot, bot - top))
        print(f"cmd {z:5.1f}  achieved {tz:5.1f}  red top {top}  red bottom {bot}  red length {bot - top}px", flush=True)
        t = img.crop((col - 120, 520, col + 120, 760)).resize((270, 270))
        ImageDraw.Draw(t).text((5, 5), f"{z:.0f}", fill="yellow")
        tiles.append(t)
        # Stop once the pencil bottom has stopped following the arm for two steps (contact).
        # Contact = arm is commanded 4 mm lower over two steps but the pencil bottom
        # (in the photo) and the measured height both barely move.
        if len(rows) >= 3 and rows[-1][3] - rows[-3][3] <= 2 and rows[-3][1] - rows[-1][1] < 1.0:
            print("STALL: arm and pencil stopped moving (contact or arm limit)", flush=True); break
    else:
        print(f"cmd {z:5.1f}: pencil not found in phone image", flush=True)
    z -= STEP
if tiles:
    n = len(tiles); cols = min(n, 7); rws = (n + cols - 1) // cols
    W = Image.new("RGB", (270 * cols, 270 * rws), "white")
    for i, t in enumerate(tiles):
        W.paste(t, (270 * (i % cols), 270 * (i // cols)))
    W.save(f"{OUT}/montage.jpg")
json.dump(rows, open(f"{OUT}/rows.json", "w"))
