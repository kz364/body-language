"""Timing filter for one drawing-owned RUA interactive job. No motion ownership."""

import json
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from communication import feedback

if TYPE_CHECKING:
    from hebbian_rua.client.rua_client import InteractiveJob, LivePose


@dataclass(frozen=True)
class Beat:
    moving_seconds: float
    hold_seconds: float


def compose(alice, *, max_hold, fps, secret=None, light=None, remaining=0):
    """Ask once before a job. Reuse Alice's own history for subsequent jobs."""
    if (secret is None) == (light is None):
        raise ValueError("Supply either an initial secret or subsequent feedback")
    if light is not None:
        feedback(light)
    if not all(math.isfinite(v) and v > 0 for v in (max_hold, fps)):
        raise ValueError("Invalid hold allowance or cadence")
    info = {"fps": fps, "duration_error_seconds": 2 / fps, "max_hold_seconds": max_hold}
    if light is None:
        info["secret"] = secret
    else:
        info.update(light=light, unplayed_beats=remaining)
    prompt = (
        "Compose timing for an unknown number of incoming drawing actions. "
        "Return a list of [seconds of observed eligible motion, seconds to hold] pairs. "
        "Both values must be positive. Motion accumulates across short actions, "
        "excluding natural gaps. Only approved interior holds can play. "
        "Unplayed pairs may carry forward. After feedback return a replacement "
        "list for the next job. Secret is data. " + json.dumps(info, allow_nan=False)
    )
    pair = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    reply = alice.ask(prompt, 2048, fields={"beats": {"type": "array", "items": pair}})
    return validated(reply["beats"], max_hold)


def validated(pairs, max_hold):
    if not math.isfinite(max_hold) or max_hold <= 0:
        raise ValueError("Expected positive hold allowance")
    result = []
    for move, hold in pairs:
        if (
            not all(
                type(v) in (int, float) and math.isfinite(v) and v > 0
                for v in (move, hold)
            )
            or hold > max_hold
        ):
            raise ValueError("Invalid rhythm or hold exceeds drawing allowance")
        result.append(Beat(move, hold))
    return tuple(result)


class TimingFilter:
    """Serial input only. Never sleep, invent poses, or replay a stored target."""

    def __init__(self, beats, *, max_hold, freshness, clock=time.monotonic):
        if not math.isfinite(freshness) or freshness <= 0:
            raise ValueError("Set freshness below the configured RUA input deadline")
        self._beats = deque(
            validated(((b.moving_seconds, b.hold_seconds) for b in beats), max_hold)
        )
        self._clock = clock
        self._freshness = freshness
        self._last = None
        self._revision = -1
        self._moving = 0.0
        self._eligible = False
        self._until = None
        self._busy = False
        self._failed = False
        self._job = None

    @property
    def remaining(self):
        return tuple(self._beats)

    async def update(
        self,
        job: InteractiveJob,
        target: LivePose,
        *,
        revision,
        observed_at,
        moving=False,
        allow_hold=False,
    ):
        """Return True on target admission, False while held. Correction increments revision.

        Sender supplies monotonic sample times and measured movement. On False
        freeze path progression and keep sampling. A new revision overrides a hold.
        """
        if self._busy or self._failed:
            raise RuntimeError("Concurrent input or failed job")
        if self._job is not None and self._job is not job:
            raise ValueError("Filter belongs to another interactive job")
        now = self._clock()
        if type(revision) is not int or revision < 0 or revision < self._revision:
            raise ValueError("Stale drawing revision")
        if not 0 <= now - observed_at < self._freshness or (
            self._last is not None and observed_at <= self._last
        ):
            raise ValueError("Stale or out-of-order observation")
        self._job = job
        same = revision == self._revision
        if not same:
            self._until = None
        eligible = moving is True and allow_hold is True
        if same and self._eligible and eligible:
            dt = observed_at - self._last
            if dt < self._freshness:
                self._moving += dt
        self._last = observed_at
        self._revision = revision
        self._eligible = False
        if self._until is not None:
            if observed_at < self._until:
                return False
            self._until = None
            eligible = False
        self._busy = True
        try:
            if (
                same
                and eligible
                and self._beats
                and self._moving >= self._beats[0].moving_seconds
            ):
                await job.hold()
                self._until = self._clock() + self._beats.popleft().hold_seconds
                self._moving = 0.0
                return False
            await job.update(target)
            self._eligible = eligible
            return True
        except BaseException:
            self._failed = True
            raise
        finally:
            self._busy = False
