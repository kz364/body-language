"""Timing for drawing-owned, preplanned RUA Cartesian moves in mm."""

import asyncio
import math


def batches(commands, *, start_mm, max_hold):
    """Validate one complete plan before returning (moves, seconds) batches."""
    if not math.isfinite(max_hold) or max_hold < 0:
        raise ValueError("Invalid hold budget")
    commands = list(commands)
    previous = start_mm
    if len(previous) != 3 or not all(map(math.isfinite, previous)):
        raise ValueError("Supply the current XYZ in mm")
    result, moves = [], []
    for i, cmd in enumerate(commands):
        move = cmd["move"]
        via = move.get("waypoints", [])
        if cmd["phase"] == "ink" and via and (
            "at_seconds" in move or any("at_seconds" in w for w in via)
        ):
            raise ValueError("Drawing must supply separate straight ink moves")
        for pose in [*(w["at"] for w in via), move["goal"]]:
            xyz = pose["position_mm"]
            if len(xyz) != 3 or not all(map(math.isfinite, xyz)) or math.dist(previous, xyz) == 0:
                raise ValueError("Each Cartesian step needs finite, nonzero travel")
            previous = xyz
        moves.append(move)
        hold = cmd.get("hold_after", 0)
        if type(hold) not in (float, int) or not 0 <= hold <= max_hold:
            raise ValueError("Invalid hold duration")
        if hold:
            if (cmd.get("allow_hold") is not True or cmd["phase"] != "ink"
                    or i + 1 == len(commands) or commands[i + 1]["phase"] != "ink"):
                raise ValueError("Hold requires an approved interior ink point")
            result.append((tuple(moves), hold))
            moves = []
    if moves:
        result.append((tuple(moves), 0))
    return result


async def play(commands, run_checked, *, start_mm, max_hold):
    """run_checked must return True only after RUA completion and settling."""
    for moves, seconds in batches(commands, start_mm=start_mm, max_hold=max_hold):
        if await run_checked(moves) is not True:
            raise RuntimeError("Interrupted attempt: RUA completion unconfirmed")
        if seconds:
            await asyncio.sleep(seconds)
