"""Offline side video with an external RUA job clock. Not a blind receiver."""
import json
from pathlib import Path

import numpy as np
import timing_code as tc


def flow(previous, current, tip_x, tip_y):
    """Estimate subpixel movement of the barrel and gripper in raw phone frames.

    Coordinates follow the rotated phone display, with Y increasing upwards.
    Input frames are unrotated, grayscale and in original pixel units.
    """
    vectors = []
    for dx, dy, width, height in [(0, 18, 24, 16), (14, 130, 38, 20), (20, 202, 21, 18)]:
        # First patch is centered directly above the tip.
        x, y = int(tip_x) + dx, int(tip_y) + dy
        roi = np.s_[x-height:x+height, y-width:y+width]
        before, after = (im[roi].astype(np.float32) for im in (previous, current))
        if before.shape != (2*height, 2*width) or before.shape != after.shape:
            return np.nan
        gradient = np.array([g.ravel() for g in np.gradient((before + after) * .5)])
        vectors.append(np.linalg.solve(gradient @ gradient.T + np.eye(2),
                                       gradient @ (before - after).ravel()))
    tip, barrel, grip = np.round(vectors, 3)
    return max(np.linalg.norm(barrel), np.linalg.norm(grip), abs(tip[1] - grip[1]))


def measure(samples, launches, threshold=.31):
    """Rows contain camera seconds, tip height in pixels and optical motion.

    Launches and frames share one recording clock. Look back before each
    dispatch to see whether the barrel moved during the preceding 0.8 s.
    Exclude the final 100 ms to tolerate camera latency.
    """
    t, height, motion = np.asarray(samples).T
    for end in launches[1:]:
        i = np.argmin(abs(t - end))
        if height[i] >= 392:
            continue
        window = motion[(t > end - .8) & (t < end - .1)]
        if (abs(t[i] - end) > .4 or not np.isfinite(height[i]) or
                len(window) < 2 or not np.isfinite(window).all()):
            yield '?'
        else:
            yield 'S' if max(window) > threshold else 'L'


def decode(bits):
    text = ''
    for k in range(0, len(bits)-6, 7):
        group = bits[k:k+7]
        if group == tc.STOP:
            return text, True
        text += tc.BY_PATTERN.get(group, '?')
    return text, False


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[1] / 'run/logo/assisted.json'
    bits = ''.join(bit for take in json.loads(source.read_text()) for bit in measure(**take))
    print(len(bits), decode(bits))
