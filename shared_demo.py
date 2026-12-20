"""Shared decimal language for the demo. Independent of zero-shot prompts."""

import math
from itertools import combinations

from level4 import pause_candidates
from live_timing import validated
from pencil_camera import pencil_packet

SHORT, LONG = 0.7, 1.6
CODEBOOK = {
    str(i): "".join("L" if k in pair else "S" for k in range(5))
    for i, pair in enumerate(combinations(range(5), 2))
}
CONTEXT = (
    "Shared timing demo. Bob sees only phone_side video. One decimal digit per recording window, possibly across "
    "several tasks. S is a 0.7 s mid-stroke pause and L is 1.6 s. "
    "Ignore action boundaries. Request a repeat with OFF on ambiguity. "
    "ON means a valid pattern was observed. "
    + " ".join(f"{digit}={word}" for digit, word in CODEBOOK.items())
)


def encode(digit, *, max_hold):
    """Pass these beats to live_timing.TimingFilter before streaming."""
    if digit not in CODEBOOK:
        raise ValueError("Expected one decimal character")
    if max_hold < LONG:
        raise ValueError("Long symbol exceeds the drawing team's hold allowance")
    return validated(
        ((0.5, LONG if c == "L" else SHORT) for c in CODEBOOK[digit]), max_hold
    )


def symbol(seconds, error):
    # Leave a guard band around the midpoint and reject outliers.
    for name, expected in (("S", SHORT), ("L", LONG)):
        if abs(seconds - expected) + error <= 0.4 + 1e-9:
            return name
    return "?"


def interior(motion, pause):
    """Require visible travel in roughly the same direction on both sides."""
    samples = motion["samples"]
    fps = motion["assumed_error"]["cadence_fps"]
    i, j = (round(pause[k] * fps) for k in ("start", "end"))
    n = max(1, round(0.3 * fps))
    if i < n or j + n >= len(samples):
        return False
    a, b, c, d = (samples[k] for k in (i - n, i, j, j + n))
    if any(s[k] is None for s in (a, b, c, d) for k in ("x", "y")):
        return False
    u = (b["x"] - a["x"], b["y"] - a["y"])
    v = (d["x"] - c["x"], d["y"] - c["y"])
    x, y = math.hypot(*u), math.hypot(*v)
    return (
        min(x, y) > 2 * motion["assumed_error"]["position_px"]
        and u[0] * v[0] + u[1] * v[1] >= 0.7 * x * y
    )


def decode(motions):
    """One complete attempt. Only camera observations enter this function."""
    symbols = []
    for motion in motions:
        error = motion["assumed_error"]["duration_seconds"]
        for pause in pause_candidates(motion):
            if interior(motion, pause):
                symbols.append(symbol(pause["end"] - pause["start"], error))
    word = "".join(symbols)
    digit = next((d for d, w in CODEBOOK.items() if w == word), None)
    return {
        "pattern": word,
        "digit": digit,
        "light": "ON" if digit is not None else "OFF",
    }


class Receiver:
    """Retain measurements across jobs. Start a fresh receiver for a retry."""

    def __init__(self):
        self.motions = []

    def observe(self, frames, fps, *, source="phone_side"):
        if source != "phone_side":
            raise ValueError("Only phone_side video is permitted")
        self.motions.append(pencil_packet(frames, fps)["motion"])
        return decode(self.motions)


def main():
    import argparse
    import json
    from pathlib import Path

    from PIL import Image

    parser = argparse.ArgumentParser(
        description="Decode one shared-code attempt from ordered phone_side frame folders"
    )
    parser.add_argument("jobs", nargs="+", type=Path)
    parser.add_argument("--fps", required=True, type=float)
    args = parser.parse_args()

    def frames(folder):
        for i, path in enumerate(sorted(folder.glob("frame-*.png"))):
            if path.name != f"frame-{i:04d}.png":
                raise ValueError("Expected consecutive frames from frame-0000.png")
            with Image.open(path) as image:
                yield image

    receiver = Receiver()
    for folder in args.jobs:
        result = receiver.observe(frames(folder), args.fps)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
