"""Generate a physical RUA drawing plan in mm. Offline only, no connection or motion."""

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

from shared_demo import encode


def face(cx, cy, radius):
    """Local right maps to -Y. Local up maps to +X, away from the base."""
    scale = radius / 28

    def xy(u, v):
        return (cx + scale * v, cy - scale * u)

    def curve(r, center, angles):
        legs = []
        for a, b in zip(angles, angles[1:]):
            n = max(1, math.ceil(r * scale * abs(b - a) / 4))
            theta = [a + (b - a) * i / n for i in range(n + 1)]
            legs.append([xy(r * math.cos(t), center + r * math.sin(t)) for t in theta])
        return legs

    upper = curve(28, 0, [math.acos(i / 3) for i in range(-3, 4)])
    lower = curve(28, 0, [-math.acos(i / 3) for i in range(3, -4, -1)])
    eyes = [[[xy(x, 11), xy(x, 6)]] for x in (-10, 10)]
    mouth = curve(21, 5, [-math.acos(i / 21) for i in (-18, -11, -4, 4, 11, 18)])
    return [upper + lower, *eyes, mouth]


def plan(cx, cy, radius, up, down, pace, message=None):
    if not all(math.isfinite(v) for v in (cx, cy, radius, up, down, pace)) or not (
        0 < radius and 0 < pace and up > down
    ):
        raise ValueError("Check geometry, heights and pace")
    if message is not None and len(message) != 2:
        raise ValueError("This drawing has room for two characters")
    beats = iter(encode(message, max_hold=1.2)) if message else None

    def pose(p, z):
        return {
            "position_mm": [round(x, 3) for x in (*p, z)],
            "orientation": {"approach": "down", "jaw_yaw_degrees": 90},
        }

    def vertical(p, a, b):
        return [pose(p, a + (b - a) * k / 4) for k in range(1, 5)]

    def step(kind, points, times=None, hold=0):
        m = {"goal": points[-1], "max_joint_speed_degrees_per_second": 8}
        via = [{"at": v} for v in points[:-1]]
        if times:
            for w, t in zip(via, times[:-1], strict=True):
                w["at_seconds"] = round(t, 4)
            m["at_seconds"] = round(times[-1], 4)
        if via:
            m["waypoints"] = via
        return {"phase": kind, "move": m, "hold_after": hold}

    commands = []
    for stroke in face(cx, cy, radius):
        start = stroke[0][0]
        commands.append(step("travel", [pose(start, up)]))
        commands.append(step("lower", vertical(start, up, down)))
        for i, leg in enumerate(stroke):
            # Keep every sampled point, with one direct RUA move per chord.
            # Only the end of an approved leg may carry a symbol.
            eligible = i < len(stroke) - 1 and not (len(stroke) == 12 and i == 5)
            for j, (a, b) in enumerate(zip(leg, leg[1:]), 1):
                allowed = eligible and j == len(leg) - 1
                hold = next(beats).hold_seconds if beats and allowed else 0
                cmd = step("ink", [pose(b, down)], [math.dist(a, b) / pace], hold)
                cmd["allow_hold"] = allowed
                commands.append(cmd)
        commands.append(step("lift", vertical(stroke[-1][-1], down, up)))
    if beats and next(beats, None) is not None:
        raise ValueError("Incomplete message")
    return commands


def preview(commands):
    canvas = Image.new("RGB", (720, 720), "#fcfbf4")
    draw = ImageDraw.Draw(canvas)
    ink = [s["move"]["goal"]["position_mm"] for s in commands if s["phase"] == "ink"]
    cx = (max(x for x, y, z in ink) + min(x for x, y, z in ink)) / 2
    cy = (max(y for x, y, z in ink) + min(y for x, y, z in ink)) / 2
    scale = 285 / max(abs(y - cy) for x, y, z in ink)
    for s in commands:
        m = s["move"]
        for pose in [*[w["at"] for w in m.get("waypoints", [])], m["goal"]]:
            x, y, _ = pose["position_mm"]
            q = (360 - (y - cy) * scale, 360 - (x - cx) * scale)
            if s["phase"] == "ink":
                draw.line([previous, q], fill="#152f57", width=10)
            previous = q
    return canvas


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["cx", "cy", "radius", "up", "down", "pace"]:
        p.add_argument("--" + key, required=True, type=float)
    p.add_argument("--message")
    p.add_argument("--out", type=Path, required=True)
    opts = vars(p.parse_args())
    out = opts.pop("out")
    commands = plan(**opts)
    out.mkdir(exist_ok=True, parents=True)
    (out / "plan.json").write_text(json.dumps(commands, indent=2))
    preview(commands).save(out / "preview.png")
