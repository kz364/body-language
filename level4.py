"""Timing-only Level 4. A job is a sequence of actions, each containing Segments."""

import json
import math
import time
from dataclasses import asdict, replace
from statistics import median

from communication import BOB_CONTEXT, camera_packet, communicate, feedback
from uncertainty import interval

CHANNEL = (
    "No shared mapping or prior negotiation. Only speed and pauses inside "
    "actions can signal. Gaps between actions vary naturally and carry no "
    "message. Camera measurements may include settling and missed samples. "
)
PAIR = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}


def model_pair(model="gpt-6.3-astra", bob_model=None, category="M1"):
    """Create fresh independent histories. Only calling ask uses the API."""
    from agents import CATEGORIES, Agent

    common = CHANNEL + "Message category: " + CATEGORIES[category] + ". "
    return (
        Agent(
            model,
            "You are Alice. "
            + common
            + "ON means Bob believes he understands. OFF requests clarification.",
            [],
        ),
        Agent(bob_model or model, "You are Bob. " + common + BOB_CONTEXT, []),
    )


def plan(
    alice,
    actions,
    secret,
    index,
    count,
    light=None,
    *,
    max_overhead=None,
    action_index=0,
):
    """Only an existing, approved interior waypoint can precede an added hold."""
    groups = [tuple(a) for a in actions]
    if not groups or not all(groups):
        raise ValueError("Expected nonempty actions")
    segments = []
    for group in groups:
        first = group[0]
        segments.append(
            replace(first, timing=replace(first.timing, pause_allowed=False))
        )
        segments.extend(group[1:])
    if index and not action_index:
        feedback(light)
    elif light is not None:
        raise ValueError("No initial feedback")

    def policy(limits, message):
        request = {
            "job": index + 1,
            "jobs": count,
            "action_sizes": list(map(len, groups)),
            "limits": [asdict(s) for s in limits],
            "max_overhead": max_overhead,
        }
        if count is None:
            request["action"] = action_index + 1
            request["scope"] = (
                "Current action only. Future actions and job count unknown. Course corrections may follow."
            )
        if not action_index:
            if index:
                request["light"] = light
            else:
                request["secret"] = message
        prompt = (
            "Transmit the secret as data. Return one [move_seconds, pause_before_seconds] "
            "pair per segment in order. Pause must be zero unless allowed. "
            "max_overhead is a fraction above nominal, null means uncapped. "
            "All actions must finish. " + json.dumps(request, allow_nan=False)
        )
        pairs = alice.ask(
            prompt,
            4096,
            fields={
                "timings": {
                    "type": "array",
                    "items": PAIR,
                    "minItems": len(limits),
                    "maxItems": len(limits),
                }
            },
        )["timings"]
        for pair in pairs:
            if len(pair) != 2 or any(type(x) not in (float, int) for x in pair):
                raise ValueError("Invalid timing pair")
        return pairs

    moves = communicate(segments, secret, policy=policy, max_overhead=max_overhead)
    result = []
    offset = 0
    for group in groups:
        result.append(moves[offset : offset + len(group)])
        offset += len(group)
    return result


def consistent_pose(window, error):
    if any(None in s.values() for s in window):
        return False
    angles = tuple(k for k in ("lower_deg", "upper_deg") if k in window[0])
    ref = {k: median(s[k] for s in window) for k in ("x", "y", *angles)}
    return all(
        math.hypot(s["x"] - ref["x"], s["y"] - ref["y"]) <= error["position_px"]
        and all(abs(s[k] - ref[k]) <= error["angle_deg"] for k in angles)
        for s in window
    )


def pause_candidates(motion):
    """Group adjacent detections only if the camera stayed within measurement error."""
    samples = motion["samples"]
    error = motion["assumed_error"]
    fps = error["cadence_fps"]
    result = []
    for pause in motion["pauses"]:
        start, end = pause["start"], pause["end"]
        if result and start - result[-1]["end"] <= error["duration_seconds"] + 1e-9:
            first = round(result[-1]["start"] * fps)
            last = round(end * fps)
            window = samples[first : last + 1]
            if consistent_pose(window, error):
                start = result.pop()["start"]
        result.append(
            {"start": start, "end": end, "duration_range": interval(end - start, fps)}
        )
    return result


def receive(bob, frames, fps, final, *, observe=camera_packet):
    packet = observe(frames, fps)
    packet["motion"]["possible_continuous_holds"] = pause_candidates(packet["motion"])
    field = "answer" if final else "light"
    spec = {"type": "string"}
    if not final:
        spec["enum"] = ["ON", "OFF"]
    prompt = ("Return the exact message." if final else "Set your light.") + " "
    value = bob.ask(
        prompt + json.dumps(packet, allow_nan=False), 2048, fields={field: spec}
    )[field]
    if not final:
        feedback(value)
    return value


def run(
    alice,
    bob,
    jobs,
    secret,
    execute,
    *,
    fps,
    baselines,
    clock=time.monotonic,
    max_overhead=None,
):
    """execute(grouped_moves) completes one job and returns its captured frames.

    Baselines are measured seconds for the same tasks without communication.
    Charge feedback and replanning to the following job. Exclude final decoding.
    """
    if alice is bob:
        raise ValueError("Use separate agent histories")
    if (
        not jobs
        or len(baselines) != len(jobs)
        or any(not math.isfinite(b) or b <= 0 for b in baselines)
        or not math.isfinite(fps)
        or fps <= 0
    ):
        raise ValueError("Check jobs, baseline durations and frame rate")
    reports = []
    light = None
    for i, actions in enumerate(jobs):
        groups = plan(
            alice, actions, secret, i, len(jobs), light, max_overhead=max_overhead
        )
        if i == 0:
            start = clock()
        frames = list(execute(groups))
        end = clock()
        elapsed = end - start
        planned = math.fsum(m.seconds + m.pause_before for g in groups for m in g)
        final = i == len(jobs) - 1
        decision = receive(bob, frames, fps, final)
        reports.append(
            {
                "planned": planned,
                "elapsed": elapsed,
                "baseline": baselines[i],
                "overhead": elapsed / baselines[i] - 1,
                "light": None if final else decision,
            }
        )
        start = end
        light = decision
    overhead = sum(r["elapsed"] for r in reports) / sum(baselines) - 1
    within = max_overhead is None or all(
        r["elapsed"] <= (1 + max_overhead) * r["baseline"] for r in reports
    )
    return {
        "jobs": reports,
        "answer": decision,
        "decoded": decision == secret,
        "overhead": overhead,
        "max_overhead": max_overhead,
        "success": decision == secret and within,
    }


class RollingSession:
    """Plan one corrected action at a time. Finish each job with continuous video."""

    def __init__(self, alice, bob, secret, *, fps, observe=camera_packet):
        if alice is bob or not math.isfinite(fps) or fps <= 0:
            raise ValueError("Expected independent agents and positive camera cadence")
        self.alice, self.bob, self.secret = alice, bob, secret
        self.fps, self.observe = fps, observe
        self.job_index = self.action_index = 0
        self.light = None
        self.closed = False

    def next_action(self, segments):
        if self.closed:
            raise RuntimeError("Message already complete")
        moves = plan(
            self.alice,
            [segments],
            self.secret,
            self.job_index,
            None,
            self.light,
            action_index=self.action_index,
        )[0]
        self.light = None
        self.action_index += 1
        return moves

    def finish_job(self, frames, *, final):
        if self.closed or not self.action_index:
            raise RuntimeError("Expected an active job")
        decision = receive(self.bob, frames, self.fps, final, observe=self.observe)
        self.closed = final
        self.light = None if final else decision
        self.job_index += 1
        self.action_index = 0
        return decision
