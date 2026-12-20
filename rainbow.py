"""Offline five-band rainbow. The drawing owner supplies all dimensions in mm."""

import math
from shared_demo import encode


def plan(cx, cy, radii, up, down, message=None):
    if len(radii) != 5 or not all(math.isfinite(v) for v in (cx, cy, up, down, *radii)):
        raise ValueError("Expected five finite radii and finite coordinates")
    if up <= down or min(radii) <= 0 or any(a <= b for a, b in zip(radii, radii[1:])):
        raise ValueError("Check clearance and descending radii")
    if message is not None and len(message) != 5:
        raise ValueError("One character per band")
    beats = iter(encode(message, max_hold=1.2)) if message else None
    commands = []

    def pose(p, z):
        return {"position_mm": [round(v, 3) for v in (*p, z)],
                "orientation": {"approach": "down", "jaw_yaw_degrees": 90}}

    def add(phase, target, via=(), allowed=False):
        move = {"goal": target, "max_joint_speed_degrees_per_second": 6}
        if via:
            move["waypoints"] = [{"at": q} for q in via]
        commands.append({"phase": phase, "move": move, "allow_hold": allowed,
                         "hold_after": next(beats).hold_seconds if allowed and beats else 0})

    def vertical(phase, p, a, b):
        add(phase, pose(p, b), [pose(p, a + (b-a)*i/5) for i in range(1, 5)])

    for band, r in enumerate(radii):
        angles = [math.radians(12 + 19*i) for i in range(9)]
        arc = [(cx + r*math.sin(t), cy + r*math.cos(t)) for t in angles]
        if band % 2:
            arc.reverse()
        add("travel", pose(arc[0], up))
        vertical("lower", arc[0], up, down)
        for j, p in enumerate(arc[1:], 1):
            add("ink", pose(p, down), allowed=j < 8)
        vertical("lift", arc[-1], down, up)
    return commands
