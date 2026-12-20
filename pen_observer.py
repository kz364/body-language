"""Read only the simulated phone's frames and timestamps. No drawing inputs."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from level4 import pause_candidates
from phone_replay import samples
from shared_demo import decode, interior
from uncertainty import annotate


def band_center(image):
    """Subpixel center of the green grip bands in the fixed sideways view."""
    rgb = np.asarray(image.crop((465, 435, 670, 760)).convert("RGB"), dtype=np.int16)
    red, green, blue = rgb.transpose(2, 0, 1)
    # A chroma margin removes JPEG noise in the white barrel and paper.
    weights = np.clip(green - np.maximum(red, blue) - 12, 0, 100)
    if np.count_nonzero(weights) < 20:
        raise ValueError("Green grip bands lost")
    lateral, height = weights.sum(axis=1), weights.sum(axis=0)
    return (435 + np.average(np.arange(len(lateral)), weights=lateral),
            465 + np.average(np.arange(len(height)), weights=height))


def phone_tracks(folder):
    tip = samples(folder)
    grip = []
    for i in range(len(tip)):
        with Image.open(folder / f"{i:05d}.jpg") as image:
            grip.append(band_center(image))
    return tip, np.asarray(grip)


def stationary_stop(track, start, end):
    """Require a quiet center bracketed by distinct travel at 10 Hz."""
    # Allow a frame at each boundary for braking and acceleration. Check
    # accumulated travel within the hold, even if every step looks small.
    core = track[start + 1:end]
    if len(core) < 3 or np.linalg.norm(np.ptp(core, axis=0)) > 1.25:
        return False
    # Slow travel in depth can keep the nib in one pixel for several frames.
    # Look for a clear lateral step over 0.2 s on BOTH sides. Include one
    # transition frame because grip and nib edges quantize differently.
    x = track[:, 0]
    approach = x[max(0, start - 4):start + 2]
    departure = x[end - 1:end + 5]
    if min(len(approach), len(departure)) < 3:
        return False
    before = approach[2:] - approach[:-2]
    after = departure[2:] - departure[:-2]
    return any((sign * before).max() >= 2.3 and (sign * after).max() >= 2.3
               for sign in (-1, 1))


def observe(rows, settling=.30, *, grip=None):
    t, x, z = rows.T
    if len(t) < 3 or not np.isfinite(rows).all() or not np.allclose(np.diff(t), .1):
        raise ValueError("Expected uninterrupted 10 Hz phone footage")
    t = t - t[0]
    track = rows[:, 1:] if grip is None else np.asarray(grip)
    if track.shape != (len(rows), 2) or not np.isfinite(track).all():
        raise ValueError("Missing or invalid grip measurements")
    moving = np.flatnonzero((abs(np.diff(x)) > 1.5) | (abs(np.diff(z)) > 2)
                            | (abs(np.gradient(x)[:-1]) >= 1))
    pauses = []
    for left, right in zip(moving, moving[1:]):
        a = left + 1
        if t[right] - t[a] >= .32 and max(z[a:right+1]) <= 381:
            pauses.append(dict(start=t[a], end=t[right], seconds=t[right]-t[a]))
    points = [dict(t=time, x=u, y=v) for time, u, v in zip(t, x, z)]
    motion = annotate(dict(samples=points, pauses=pauses), 10, pixel_error=1)
    rejected = []
    accepted = []
    for p in pause_candidates(motion):
        if not interior(motion, p):
            continue
        i, j = (round(p[key] * 10) for key in ("start", "end"))
        if stationary_stop(track, i, j):
            accepted.append(p)
        else:
            rejected.append(round(p["end"], 3))
    motion["pauses"] = accepted
    result = decode([motion], settling=settling)
    events = accepted[:len(result["pattern"])]
    result["ends"] = [round(p["end"], 3) for p in events]
    result["seconds"] = [round(p["end"] - p["start"], 3) for p in events]
    result["settling"] = settling
    result["rejected_ends"] = rejected
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    tip, grip = phone_tracks(args.folder)
    print(json.dumps(observe(tip, grip=grip), indent=2))
