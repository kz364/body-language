"""Checks at RUA job boundaries for the calibrated marker. All distances in mm."""
import math

from portrait_calibration import ARM, UP

MAX_ERROR = 9.0
MIN_LIFT = 85.0
GRIP = 0.0466


def measured(arms):
    matches = [s for s in arms if s["arm"] == ARM]
    if len(matches) != 1:
        raise ValueError("expected one calibrated arm")
    state = matches[0]
    if state["mode"] != "holding" or any(state[k] for k in (
        "active_command", "fault", "active_trip", "interlocks", "recovery_issue"
    )):
        raise ValueError("arm is busy or not holding cleanly")
    if not abs(state["gripper_opening"] - GRIP) < 0.002:
        raise ValueError("marker grip differs from calibration")
    xyz = [1000 * v for v in state["tool"]["position"]]
    if len(xyz) != 3 or not all(map(math.isfinite, xyz)):
        raise ValueError("invalid tool feedback")
    return xyz


def check_position(actual, target=None):
    if target is not None:
        error = math.dist(actual, target)
        if not error < MAX_ERROR:
            raise ValueError(f"tool error {error:.2f} mm exceeds limit")
    if (target is None or target[2] == UP) and not actual[2] >= MIN_LIFT:
        raise ValueError(f"tool Z {actual[2]:.2f} mm below lift clearance")


def poses(steps):
    for step in steps:
        move = step["arms"][ARM]
        for waypoint in move.get("waypoints", ()):
            yield waypoint["at"]
        yield move["goal"]


def ink_moves(points, step):
    """Stop at short chord ends. Don't rely on RUA blending tiny/reversing waypoints."""
    start = 0
    while start + 1 < len(points):
        end = start + 1
        origin = points[start]["position_mm"]
        while end + 1 < len(points):
            q = points[end + 1]["position_mm"]
            if math.dist(origin, q) > 5.0:
                break
            # Preserve the curve within 0.2 mm, including the writing height.
            v = [b-a for a,b in zip(origin, q)]
            length2 = sum(d*d for d in v)
            if not length2:
                break
            def deviation(p):
                u = [b-a for a,b in zip(origin, p["position_mm"])]
                t = sum(a*b for a,b in zip(u, v)) / length2
                if not 0 <= t <= 1:
                    return math.inf
                return math.dist(u, [d*t for d in v])
            if any(deviation(p) > 0.2 for p in points[start+1:end+1]):
                break
            end += 1
        if points[end] != points[start]:
            yield step(points[end], speed=5)
        start = end
