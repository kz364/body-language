"""Camera-only measurements for the fixed 640×480 SO-101 side view.

Angles are apparent link directions in the image, counterclockwise from
right. Positions are pixels from top left. No encoder values or file metadata.
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def axis(x, y, center):
    """Fit a major axis to the yellow middle of a link, away from joints."""
    dx, dy = x - center[0], center[1] - y
    r2 = dx**2 + dy**2
    keep = (r2 >= 40**2) & (r2 <= 117**2) & (dy >= -35)
    if center != (160, 292):
        keep &= dx > 7
    if keep.sum() < 400:
        return None
    # Median angular direction is insensitive to dark holes in the plastic.
    return float(np.median(np.arctan2(dy[keep], dx[keep])))


def project(frame):
    if frame.size != (640, 480):
        raise ValueError("Expected raw 640×480 side camera frame")
    rgb = np.asarray(frame.convert("RGB"), dtype=np.int16)
    r, g, b = rgb[:310, :385].transpose(2, 0, 1)
    y, x = np.nonzero((r > 110) & (g > 75) & (g - b > 45) & (r - b > 70))
    # Constants estimated visually on the fixed side view. The second
    # link's pivot is offset from the first link's centerline.
    lower = axis(x, y, (160, 292))
    upper = None
    if lower is not None:
        a = lower - math.radians(13)
        elbow = 160 + 140 * math.cos(a), 292 - 140 * math.sin(a)
        upper = axis(x, y, elbow)
    roi = rgb[135:350, 245:485]
    neutral = (np.ptp(roi, axis=2) < 23) & (roi.min(axis=2) > 58)
    # Lowest substantial gray patch in the workspace is the fingertip.
    rows = np.flatnonzero(neutral.sum(axis=1) >= 4)
    tx = ty = None
    if rows.size:
        bottom = int(rows[-1])
        xx = np.nonzero(neutral[max(0, bottom - 5) : bottom + 1])[1]
        tx, ty = round(float(np.median(xx)) + 245, 1), bottom + 135 - 4
    return dict(
        x=tx,
        y=ty,
        lower_deg=None if lower is None else round(math.degrees(lower), 1),
        upper_deg=None if upper is None else round(math.degrees(upper), 1),
    )


def measure(frames, fps=5):
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Expected positive finite fps")
    samples = [
        dict(t=round(i / fps, 5), **project(frame)) for i, frame in enumerate(frames)
    ]
    pauses = []
    start = 0
    for i in range(1, len(samples) + 1):
        if i < len(samples):
            a, b = samples[start], samples[i]
            if all(None not in s.values() for s in (a, b)):
                if (
                    math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= 3
                    and max(abs(a[k] - b[k]) for k in ("lower_deg", "upper_deg")) <= 1.5
                ):
                    continue
        if i - 1 - start >= 2:
            pauses.append(
                dict(
                    start=samples[start]["t"],
                    end=samples[i - 1]["t"],
                    seconds=round((i - 1 - start) / fps, 5),
                )
            )
        start = i
    return dict(samples=samples, pauses=pauses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fps", type=float, default=5)
    parser.add_argument("--csv", action="store_true", help="output samples only")
    args = parser.parse_args()

    def images():
        for file in sorted(args.folder.glob("frame-*.png")):
            with Image.open(file) as image:
                yield image

    from uncertainty import annotate

    result = annotate(measure(images(), args.fps), args.fps)
    if not result["samples"]:
        parser.error("No frame-*.png files")
    if args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(result["samples"][0]))
        writer.writeheader()
        writer.writerows(result["samples"])
    else:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
