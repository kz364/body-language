"""Pixel-only red shaft tracking for the sideways phone_side stream."""

import math

import numpy as np

from communication import BOB_CONTEXT
from uncertainty import annotate


def shaft(frame):
    """Return the visible shaft center in upright pixels, never infer contact."""
    if frame.size != (720, 1280):
        raise ValueError("Expected a sideways 720x1280 phone_side frame")
    rgb = np.rot90(np.asarray(frame.convert("RGB"), dtype=np.int16), 1)
    # Restrict the search to the drawing area, away from red clothing.
    r, g, b = rgb[420:, 300:900].transpose(2, 0, 1)
    red = (r > 105) & (r - g > 65) & (r - b > 55)
    dense = red.sum(axis=0) >= 60
    if dense.sum() < 5 or np.ptp(np.flatnonzero(dense)) > 32:
        return None, None
    rows, cols = np.nonzero(red & dense)
    if len(rows) < 400:
        return None, None
    x = np.median(cols)
    center = np.abs(cols - x) <= 16
    if center.mean() < 0.75:
        return None, None
    rows, cols = rows[center], cols[center]
    if np.unique(rows).size < 60 or np.ptp(rows) > 200:
        return None, None
    return float(np.median(cols) + 300), float(np.median(rows) + 420)


def pencil_packet(frames, fps):
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Invalid cadence")
    samples = []
    for i, frame in enumerate(frames):
        x, y = shaft(frame)
        samples.append({"t": round(i / fps, 5), "x": x, "y": y})
    if not samples:
        raise ValueError("No camera frames")
    pauses = []
    start = None
    for i, s in enumerate(samples + [{"x": None}]):
        if start is not None:
            a = samples[start]
            if s["x"] is not None and math.hypot(a["x"] - s["x"], a["y"] - s["y"]) <= 4:
                continue
            if i - start >= 3:
                pauses.append(
                    {
                        "start": a["t"],
                        "end": samples[i - 1]["t"],
                        "seconds": (i - 1 - start) / fps,
                    }
                )
            start = None
        if s["x"] is not None:
            start = i
    return {
        "context": BOB_CONTEXT
        + " Positions are the projected red shaft center. Apparent stillness can include depth motion or course corrections.",
        "motion": annotate({"samples": samples, "pauses": pauses}, fps),
    }
