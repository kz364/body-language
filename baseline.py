"""Evaluator-only baselines. Never pass these implementations to agents."""
import math


def sweep(radius):
    """Boustrophedon scan at unit speed with complete disk coverage."""
    if not 0 < radius <= 1:
        raise ValueError("Expected radius in (0, 1]")
    rows = math.ceil(1 / (2 * radius))
    points = []
    last = (.5, .5)
    for row in range(rows):
        y = (row + .5) / rows
        for x in (row % 2, 1 - row % 2):
            points.append([x, y, math.dist(last, (x, y))])
            last = (x, y)
    return points


def encode(digit_str):
    if digit_str not in tuple("0123456789"):
        raise ValueError("Level 0 expects a decimal digit")
    return [[(int(digit_str) + .5) / 10, .5, 1.]]


def decode(frame):
    """Read the rendered point's centroid relative to the workspace border."""
    mask = frame.getchannel("R").point(lambda r: 255 if r > 220 else 0)
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError("No point observed")
    x = (bounds[0] + bounds[2] - 1) / 2
    return str(max(0, min(9, int(10 * (x - 10) / (frame.width - 21)))))
