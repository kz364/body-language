"""Timing-only handoff between a drawing planner, Alice and a RUA executor."""

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

from uncertainty import annotate

TIMING_CONTEXT = (
    "Alice can communicate only through movement speed and pause placement "
    "and duration. Look for rhythm across successive moves and jobs. "
    "The path, stroke order, joint poses and finished image carry no message. "
    "Use observed positions and angles only to estimate timing. "
    "Measurements are estimates and normal settling can resemble pauses."
)

BOB_CONTEXT = (
    TIMING_CONTEXT
    + " One message can span multiple jobs. ON means I believe I understand. "
    "OFF means I need clarification."
)


@dataclass(frozen=True)
class Stroke:
    nominal: float
    minimum: float
    maximum: float
    pause_allowed: bool = False


def _validate_timing(s, seconds, pause):
    if not all(
        math.isfinite(x) for x in (s.minimum, s.nominal, s.maximum, seconds, pause)
    ):
        raise ValueError("Nonfinite timing")
    if not (
        0 < s.minimum <= s.nominal <= s.maximum and s.minimum <= seconds <= s.maximum
    ):
        raise ValueError("Outside the drawing controller's timing limits")
    if pause < 0 or (pause and not s.pause_allowed):
        raise ValueError("Pause is not allowed here")


def schedule(strokes, timings, *, max_overhead=0.20):
    """Validate the timing component of one job."""
    if not strokes or len(strokes) != len(timings):
        raise ValueError("Expected one timing pair for each required stroke")
    result = []
    for s, (seconds, pause) in zip(strokes, timings, strict=True):
        _validate_timing(s, seconds, pause)
        result.append({"seconds": seconds, "pause_before": pause})
    if max_overhead is not None:
        if not math.isfinite(max_overhead) or max_overhead < 0:
            raise ValueError("Invalid overhead limit")
        limit = (1 + max_overhead) * math.fsum(s.nominal for s in strokes)
        if math.fsum(t + p for t, p in timings) > limit:
            raise ValueError("Planned timings exceed the job budget")
    return result


@dataclass(frozen=True)
class Segment:
    """One opaque, already planned target and its permitted timing."""

    target: object
    timing: Stroke


@dataclass(frozen=True)
class TimedMove:
    target: object
    seconds: float
    pause_before: float


def demo_policy(timings, message):
    """Offline wiring example only. One bit per segment, 10% slower for 1."""
    if not isinstance(message, str) or not message or set(message) - {"0", "1"}:
        raise ValueError("Demo expects a nonempty binary string")
    if len(message) > len(timings):
        raise ValueError("Demo needs one segment per bit")
    return [
        (s.nominal * 1.1 if bit == "1" else s.nominal, 0.0)
        for s, bit in zip(timings, message.ljust(len(timings), "0"), strict=True)
    ]


def communicate(trajectory, message, *, policy=demo_policy, max_overhead=0.20):
    """Retain every target in order. The policy sees only timing limits and message."""
    segments = tuple(trajectory)
    limits = tuple(segment.timing for segment in segments)
    approved = schedule(
        limits, list(policy(limits, message)), max_overhead=max_overhead
    )
    return [
        TimedMove(segment.target, **timing)
        for segment, timing in zip(segments, approved, strict=True)
    ]


def feedback(value):
    if value not in ("ON", "OFF"):
        raise ValueError("Only ON or OFF is allowed between jobs")
    return int(value == "ON")


def camera_packet(frames, fps):
    """No paths, job commands, evaluator values, or simulator telemetry."""
    from observer import measure

    report = measure(frames, fps)
    if not report["samples"]:
        raise ValueError("No camera frames")
    return {"context": BOB_CONTEXT, "motion": annotate(report, fps)}


def main():
    from PIL import Image

    parser = argparse.ArgumentParser(
        description="Build a camera-only observation for Bob from a saved RUA run"
    )
    parser.add_argument("frames", type=Path)
    parser.add_argument("--fps", type=float, required=True)
    args = parser.parse_args()

    def images():
        for i, file in enumerate(sorted(args.frames.glob("frame-*.png"))):
            if file.name != f"frame-{i:04}.png":
                raise ValueError("Missing frame, cannot infer elapsed time")
            with Image.open(file) as frame:
                yield frame

    print(json.dumps(camera_packet(images(), args.fps), allow_nan=False))


if __name__ == "__main__":
    main()
