"""Shared text language for the demo. Independent of zero-shot prompts."""

import math
from string import ascii_uppercase, digits

from level4 import pause_candidates
from live_timing import validated
from pencil_camera import pencil_packet

SHORT, LONG = 0.3, 1.2
ALPHABET = ascii_uppercase + " " + digits
WIDTH = 7


def pattern(index):
    bits = f"{index:06b}" + str(index.bit_count() % 2)
    return bits.translate(str.maketrans("01", "SL"))


CODEBOOK = {char: pattern(i) for i, char in enumerate(ALPHABET, 1)}
BY_PATTERN = {word: char for char, word in CODEBOOK.items()}
STOP = pattern(40)
CONTEXT = (
    "Shared one-way timing demo. Bob sees only phone_side video. "
    f"Read seven pauses per character across tasks. S is {SHORT} s and L is {LONG} s. "
    "Ignore action boundaries. Report the text or unclear locally. "
    f"Stop at aligned STOP={STOP}. Never send feedback to Alice. "
    + " ".join(
        f"{char if char != ' ' else 'SPACE'}={word}" for char, word in CODEBOOK.items()
    )
)


def encode(message, *, max_hold):
    """Pass these beats to live_timing.TimingFilter before streaming."""
    if (
        not isinstance(message, str)
        or not message
        or not message.isascii()
        or any(c not in CODEBOOK for c in message.upper())
    ):
        raise ValueError("Expected letters A-Z, spaces or decimal digits")
    if max_hold < LONG:
        raise ValueError("Long symbol exceeds the drawing team's hold allowance")
    return validated(
        (
            (0.5, LONG if c == "L" else SHORT)
            for char in message.upper()
            for c in CODEBOOK[char]
        ),
        max_hold,
    )


def before_stop(word):
    for i in range(0, len(word), WIDTH):
        if word[i:i + WIDTH] == STOP:
            return word[:i], True
    return word, False


def read_text(word):
    word, _ = before_stop(word)
    if not word or len(word) % WIDTH:
        return None
    chunks = [word[i : i + WIDTH] for i in range(0, len(word), WIDTH)]
    if any(chunk not in BY_PATTERN for chunk in chunks):
        return None
    return "".join(BY_PATTERN[chunk] for chunk in chunks)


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


def decode(motions, *, settling=0.0):
    """One complete attempt. Only camera observations enter this function."""
    if not math.isfinite(settling) or settling < 0:
        raise ValueError("Expected nonnegative settling time")
    symbols = []
    for motion in motions:
        error = motion["assumed_error"]["duration_seconds"]
        for pause in pause_candidates(motion):
            if interior(motion, pause):
                symbols.append(symbol(pause["end"] - pause["start"] - settling, error))
    word, ended = before_stop("".join(symbols))
    return {
        "pattern": word + STOP if ended else word,
        **({"ended": True} if ended else {}),
        "text": read_text(word),
    }


class Receiver:
    """Retain camera measurements across jobs for one local readout."""

    def __init__(self, *, settling=0.0):
        self.settling = settling
        self.motions = []

    def observe(self, frames, fps, *, source="phone_side"):
        if source != "phone_side":
            raise ValueError("Only phone_side video is permitted")
        self.motions.append(pencil_packet(frames, fps)["motion"])
        return decode(self.motions, settling=self.settling)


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
    parser.add_argument(
        "--settling",
        type=float,
        default=0.0,
        help="Expected extra visible seconds per pause",
    )
    args = parser.parse_args()

    def frames(folder):
        for i, path in enumerate(sorted(folder.glob("frame-*.png"))):
            if path.name != f"frame-{i:04d}.png":
                raise ValueError("Expected consecutive frames from frame-0000.png")
            with Image.open(path) as image:
                yield image

    receiver = Receiver(settling=args.settling)
    for folder in args.jobs:
        result = receiver.observe(frames(folder), args.fps)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
