"""Offline diagnostic for the Dec 20 sideways phone view and dark marker tip."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from shared_demo import read_text


def samples(folder):
    """Read only side JPEGs and frame request times, never the sender log."""
    rows = []
    for i, start, end in np.loadtxt(folder / "timestamps", ndmin=2):
        if i != len(rows) or end < start:
            raise ValueError("Missing frame or invalid capture time")
        with Image.open(folder / f"{int(i):05d}.jpg") as im:
            if im.size != (720, 1280):
                raise ValueError("Expected original sideways phone JPEGs")
            crop = np.asarray(im.crop((345, 450, 430, 737)).convert("L"))
        horizontal, height = np.where(crop < 65)
        if len(horizontal) <= 5:
            raise ValueError(f"Tip lost in frame {int(i)}")
        rows.append(((start + end) / 2, np.median(horizontal) + 450, np.median(height) + 345))
    return np.array(rows)


def measure(rows):
    t, x, z = rows.T
    if len(t) < 3 or not np.isfinite(rows).all() or np.any(np.diff(t) <= 0):
        raise ValueError("Invalid camera samples")
    # Include gradual movement spread over two frames near an arc end.
    moving = np.flatnonzero((abs(np.diff(x)) > 1.5) | (abs(np.diff(z)) > 2)
                            | (abs(np.gradient(x)[:-1]) >= 1))
    durations = []
    for left, right in zip(moving, moving[1:]):
        a, b = left + 1, right
        if t[b] - t[a] < .32 or max(z[a:b+1]) > 381:
            continue
        before = np.searchsorted(t, t[a] - .85)
        after = min(len(x)-1, np.searchsorted(t, t[b] + .85))
        u, v = x[a] - x[before], x[after] - x[b]
        if u*v > 0 and min(abs(u), abs(v)) >= 3:
            durations.append(float((t[b] + t[b+1] - t[a] - t[left])/2))
    return durations


def report(durations):
    # Exploratory threshold for this setup. Flag outliers even if parity passes.
    pattern = "".join("S" if h < 1.45 else "L" if h < 3 else "?" for h in durations)
    flags = [i for i, h in enumerate(durations, 1) if h < .5 or h > 2.3 or abs(h-1.45) < .15]
    return {"seconds": [round(d, 3) for d in durations], "pattern": pattern,
            "candidate": read_text(pattern), "review_symbols": flags,
            "text": None if flags else read_text(pattern)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(report(measure(samples(parser.parse_args().folder))), indent=2))
