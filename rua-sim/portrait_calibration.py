"""20 degree marker setup. Inputs are nominal tip XY and commanded tool Z in mm."""
import csv
import hashlib
import math
from pathlib import Path

ARM = "host3-robot2-arm1"
UP = 90.72
XMIN, XMAX, YMAX = 225, 320, 32
# A new set of probes needs a review of the mesh, lift, tool offset and bounds.
DIGEST = "dea0fcd1688f8936c97c45ab6c129a5cac1b4165589a1fe1d8eeeb17b3e0f68c"
# Clean, constant-height lines only. Split the middle strip at the two near probes.
TRIANGLES = (
    ("h29", "h12", "v27"), ("h29", "v27", "h26"),
    ("h29", "h26", "v22"), ("h26", "v27", "v22"),
    ("v27", "v15", "v22"), ("h12", "v15", "v27"),
    ("v22", "v15", "h21"), ("v15", "h36", "h21"),
)


def load(arm):
    if arm != ARM:
        raise ValueError(f"portrait calibration requires {ARM}")
    data = Path(__file__).with_name("portrait-20deg.csv").read_text()
    if hashlib.sha256(data.encode()).hexdigest() != DIGEST:
        raise ValueError("portrait calibration changed or incomplete")
    points = {r["id"]: tuple(float(r[k]) for k in (
        "tip_center_x_mm", "tip_center_y_mm", "command_tool_z_start_mm"))
        for r in csv.DictReader(data.splitlines())
        if r["wrist_observation"] == "line"
        and r["command_tool_z_start_mm"] == r["command_tool_z_end_mm"]}
    mesh = [tuple(points[key] for key in triangle) for triangle in TRIANGLES]

    def height(x, y):
        if not (XMIN <= x <= XMAX and abs(y) <= YMAX):
            raise ValueError(f"outside portrait calibration at {x:g},{y:g} mm. Use --paper to fit")
        for (a,b,c), (d,e,f), (g,h,i) in mesh:
            det = (d-a)*(h-b) - (g-a)*(e-b)
            u = ((x-a)*(h-b) - (y-b)*(g-a)) / det
            v = ((y-b)*(d-a) - (x-a)*(e-b)) / det
            if min(u, v, 1-u-v) >= -1e-9:
                return c + u*(f-c) + v*(i-c)
        raise ValueError("outside measured triangles")
    return height


def pose(x, y, z):
    t = math.atan2(y, x - 38.8)
    a = math.pi / 4 + t / 2
    c, s = math.cos(math.radians(10)), math.sin(math.radians(10))
    offset = 71 * math.sin(math.radians(20))
    return {"position_mm": [x - offset*math.cos(t), y - offset*math.sin(t), z],
            "orientation": {"quaternion": [c*math.cos(a), c*math.sin(a), s*math.sin(a), s*math.cos(a)]}}


def inward(path):
    """Lift at X reversals. Preserve every edge and orient horizontal runs toward -Y."""
    start = direction = 0
    for j, (p, q) in enumerate(zip(path, path[1:])):
        sign = (q[0] > p[0]) - (q[0] < p[0])
        if direction * sign < 0:
            part = path[start:j+1]
            yield part[::-1] if direction > 0 else part
            start = j
        direction = sign or direction
    part = path[start:]
    yield part[::-1] if direction > 0 or (not direction and part[-1][1] > part[0][1]) else part
