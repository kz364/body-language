"""Conservative timing windows based on frame cadence, not confidence intervals."""

import math


def interval(seconds, fps, edge_frames=1):
    if not (
        math.isfinite(fps)
        and fps > 0
        and math.isfinite(edge_frames)
        and edge_frames >= 0
        and math.isfinite(seconds)
        and seconds >= 0
    ):
        raise ValueError("Invalid camera timing")
    margin = 2 * edge_frames / fps
    return [round(max(0, seconds - margin), 5), round(seconds + margin, 5)]


def classify(bounds, cut):
    low, high = bounds
    if low > cut:
        return "above"
    if high < cut:
        return "below"
    return "ambiguous"


def annotate(report, fps, edge_frames=1, angle_error_deg=3, pixel_error=4):
    if not all(math.isfinite(v) and v >= 0 for v in (angle_error_deg, pixel_error)):
        raise ValueError("Negative or nonfinite error allowance")
    result = dict(report)
    result["assumed_error"] = dict(
        position_px=pixel_error,
        angle_deg=angle_error_deg,
        duration_seconds=interval(0, fps, edge_frames)[1],
        cadence_fps=fps,
    )
    result["pauses"] = []
    for p in report["pauses"]:
        limits = interval(p["seconds"], fps, edge_frames)
        result["pauses"].append(
            dict(p, duration_range=limits, unresolved=limits[0] <= 0)
        )
    result["missing_samples"] = sum(
        any(v is None for v in p.values()) for p in report["samples"]
    )
    return result
