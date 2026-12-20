"""Offline centerline approximation of the OpenAI Blossom for one marker."""

import cmath
import math

from shared_demo import encode


def sample(points, count):
    """Favor lateral travel, while bounding the distance along the curve."""
    distances = [max(abs((a-b).real), .36*abs(a-b)) for a, b in zip(points, points[1:])]
    for k in range(count):
        remaining = k*sum(distances)/count
        for a, b, length in zip(points, points[1:], distances):
            if remaining < length:
                yield a + (b-a)*remaining/length
                break
            remaining -= length


def strokes(cx, cy, size):
    # Each lobe has two straight sections followed by a circular return.
    curve = [complex(1.26, 5.94) + 5.28*cmath.exp(1j*math.radians(1.44*j))
             for j in range(101)]
    for i in range(6):
        rotation = cmath.exp(1j*math.pi*i/3)*size/22.44
        parts = [[-3.78j, 6.54], [6.54, curve[0]], curve]
        counts = [(7, 2, 10), (3, 5, 9), (7, 5, 8)][i % 3]
        points = [p for part, n in zip(parts, counts)
                  for p in sample([q*rotation for q in part], n)]
        points.append(curve[-1]*rotation)
        yield [(round(cx-p.imag, 3), round(cy-p.real, 3)) for p in points]


def sites(line):
    for j in range(1, len(line)-1):
        a, b, c = line[j-1:j+2]
        if math.dist(a, c) < .91*(math.dist(a, b)+math.dist(b, c)):
            continue
        u, v = b[1]-a[1], c[1]-b[1]
        if u*v > 0 and min(abs(u), abs(v)) >= 2:
            yield j


def plan(cx, cy, size, up, down, message=None):
    if not all(map(math.isfinite, (cx, cy, size, up, down))) or up <= down or size <= 0:
        raise ValueError("Check size and heights in mm")
    lines = list(strokes(cx, cy, size))
    beats = list(encode(message, max_hold=1.2)) if message is not None else []
    slots = [(i, j) for i, line in enumerate(lines) for j in sites(line)]
    if len(slots) < len(beats):
        raise ValueError("Insufficient visible hold sites")
    holds = {slots[int((k+.5)*len(slots)/len(beats))]: b.hold_seconds
             for k, b in enumerate(beats)}
    commands = []

    def pose(point, z):
        return {"position_mm": [*point, round(z, 3)],
                "orientation": {"approach": "down", "jaw_yaw_degrees": 90}}

    def add(phase, target, via=(), key=None):
        move = {"goal": target, "max_joint_speed_degrees_per_second": 6}
        if via:
            move["waypoints"] = [{"at": p} for p in via]
        commands.append({"phase": phase, "move": move, "allow_hold": key in slots,
                         "hold_after": holds.get(key, 0)})

    for i, line in enumerate(lines):
        add("travel", pose(line[0], up))
        add("lower", pose(line[0], down),
            [pose(line[0], up+(down-up)*j/5) for j in range(1, 5)])
        for j, point in enumerate(line[1:], 1):
            add("ink", pose(point, down), key=(i, j))
        add("lift", pose(line[-1], up),
            [pose(line[-1], down+(up-down)*j/5) for j in range(1, 5)])
    return commands
