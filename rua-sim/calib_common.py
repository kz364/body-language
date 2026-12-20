"""Shared helpers for calib5.py and check10.py.

The phone_side camera looks at the marker against a yellow card. The tip is the
lowest dark pixel in the marker's column. Contact with the paper is detected from
the photo, not the joints: the marker can slide in the gripper, so the arm keeps
descending after the tip has stopped.
"""
import json, os, shutil, subprocess, tempfile
from pathlib import Path

import numpy as np
from PIL import Image

RUA = shutil.which("rua") or os.path.expanduser("~/rua/target/debug/rua")
ARM = "host3-robot2-arm1"
CAMERA = "phone_side"
ORIENT = {"approach": "down", "jaw_yaw_degrees": 90}
HERE = Path(__file__).parent
CALIBRATION = HERE / "calibration.json"
OUT = HERE / "cloud-obs" / "calib"


def rua(*args, stdin=None):
    r = subprocess.run([RUA, *args], input=stdin, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def pose(x, y, z):
    return {"position_mm": [x, y, z], "orientation": ORIENT}


def move(x, y, z, speed=6.0, purpose="Calibration move", via=()):
    """Move the tool to (x, y, z) mm. Returns (ok, detail)."""
    m = {"goal": pose(x, y, z), "max_joint_speed_degrees_per_second": speed}
    if via:
        m["waypoints"] = [{"at": pose(*p)} for p in via]
    rc, out, err = rua("job", "run", "-", "--purpose", purpose,
                       stdin=json.dumps({"steps": [{"arms": {ARM: m}}]}))
    return rc == 0, (out + err)[-400:]


def preview(points):
    """Return the points (x, y, z) that are not reachable with the marker pointing down."""
    bad = []
    for i in range(0, len(points), 40):
        chunk = points[i:i + 40]
        rc, out, err = rua("preview-pose", "-", stdin=json.dumps(
            {"arm": ARM, "poses": [{"pose": pose(*p)} for p in chunk]}))
        if rc != 0:
            raise SystemExit(f"preview failed: {err or out}")
        for p, res in zip(chunk, json.loads(out)["results"]):
            an = res["answer"]
            if not (an.get("status") == "projected" and an["projection"]["outcome"].get("within_tolerance")):
                bad.append(p)
    return bad


def observe(save_as=None):
    """One observation: (tool_xyz_mm, arm_state, rotated phone image)."""
    d = tempfile.mkdtemp(prefix="calib-")
    rc, out, err = rua("observation", "--camera", CAMERA, "--output", d)
    if rc != 0:
        raise SystemExit(f"observation failed: {err or out}")
    obs = json.loads(out)
    arm = obs["state"]["arms"][0]
    img = Image.open(obs["cameras"][CAMERA]["path"]).rotate(90, expand=True)
    if save_as:
        OUT.mkdir(parents=True, exist_ok=True)
        img.save(OUT / save_as)
    return arm["tool"]["position_mm"], arm, img


def find_tip(img):
    """Marker tip in image pixels as (x, y), or None.

    Finds the yellow card, the marker column inside it (the column with the most
    non-yellow pixels), then the lowest dark pixel in that column.
    """
    a = np.asarray(img).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yellow = (r > 160) & (g > 115) & (b < 60)          # the saturated card only
    rows = np.nonzero(yellow.sum(1) > 150)[0]
    if len(rows) < 20:
        return None
    top, bot = rows.min(), rows.max()
    cols = np.nonzero(yellow[top:bot + 1].sum(0) > 0.5 * (bot - top))[0]
    left, right = cols.min(), cols.max()
    # Marker body: pale and grey (blue channel high), unlike the card (blue near 0).
    body = (b > 100) & (a.min(2) > 110)
    counts = np.convolve(body[top:bot + 1, left:right + 1].sum(0), np.ones(9), "same")
    if counts.max() < 60:
        return None
    col = left + int(np.argmax(counts))
    band = slice(max(col - 14, 0), col + 15)
    y0, y1 = top, min(bot + 40, a.shape[0])          # tip may sit just below the card, on paper
    dark = a[y0:y1, band].max(2) < 90
    ys = np.nonzero(dark.any(1))[0]
    if len(ys) == 0:
        return None
    return int(col), int(y0 + ys.max())


def tool_z(arm):
    return arm["tool"]["position_mm"][2]


def health(arm):
    """Problems visible in one state snapshot (empty list if none)."""
    issues = []
    if arm.get("fault"):
        issues.append(f"fault: {arm['fault']}")
    if arm.get("interlocks"):
        issues.append(f"interlocks: {arm['interlocks']}")
    if arm.get("recovery_issue"):
        issues.append(f"recovery: {arm['recovery_issue']}")
    if arm.get("mode") not in ("holding", "moving"):
        issues.append(f"mode is {arm.get('mode')} (connect and enable the arm first)")
    return issues


def plane_z(cal, x, y):
    a, bx, by = cal["plane"]
    return a + bx * x + by * y


def load():
    if not CALIBRATION.exists():
        raise SystemExit("No calibration.json yet: run calib5.py first.")
    return json.loads(CALIBRATION.read_text())


def save(cal):
    CALIBRATION.write_text(json.dumps(cal, indent=2) + "\n")
