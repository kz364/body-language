"""Offline phone-only diagnostic for the ruled frame in the December logo take."""
from pathlib import Path

import numpy as np
import timing_code as tc


def track(path):
    """Read an isolated phone_side folder from dual_capture, or a saved track CSV."""
    if path.is_file():
        return np.loadtxt(path, delimiter=",", ndmin=2)
    from PIL import Image
    rows = []
    for i, start, end in np.loadtxt(path / "timestamps", ndmin=2):
        if i != len(rows) or end < start:
            raise ValueError("missing or invalid phone frame")
        with Image.open(path / f"{int(i):05d}.jpg") as frame:
            if frame.size != (720, 1280):
                raise ValueError("expected the original sideways phone feed")
            gray = np.asarray(frame.crop((330, 570, 432, 820)).convert("L"))
        x, z = np.where(gray < 64)
        mask = z >= np.max(z, initial=0) - 12
        rows.append([(start+end)/2, np.median(x[mask])+570 if len(x) else np.nan,
                     np.median(z[mask])+330 if len(x) else np.nan, len(x)])
    return np.array(rows)


def trains(rows, require_lifts=False):
    """Use only the phone track. Thresholds depend on this camera placement."""
    t, x, z, count = rows.T
    if not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
        raise ValueError("invalid sample times")
    down = np.flatnonzero((z < 395) & (count > 0) & np.isfinite(x))
    for idx in np.split(down, np.flatnonzero(np.diff(down) > 1) + 1):
        if len(idx) < 10:
            continue
        if require_lifts:
            # Reject clipped strokes and camera gaps. Never join two partial files.
            if idx[0] == 0 or idx[-1] == len(t)-1 or np.max(np.diff(t[idx])) > .6:
                continue
            if any(not (count[i] > 0 and z[i] >= 395) for i in (idx[0]-1, idx[-1]+1)):
                continue
        windows = np.lib.stride_tricks.sliding_window_view(np.pad(x[idx], 1, mode="edge"), 3)
        lateral = np.median(windows, axis=1)
        if np.ptp(lateral) < 25:
            continue
        moving = np.flatnonzero(abs(np.diff(lateral)) >= .5)
        if not len(moving):
            continue
        edges = []
        for cluster in np.split(moving, np.flatnonzero(np.diff(t[idx[moving]]) > .38) + 1):
            a, b = idx[cluster[0]], idx[cluster[-1] + 1]
            travel = abs(x[b] - x[a])
            if travel < 1.5 or abs(z[b] - z[a]) > max(2, travel * .6):
                continue
            # Ignore motion into a lift, even if the tip also moved sideways.
            if z[min(len(t)-1, np.searchsorted(t, t[b] + .25))] > z[a] + 3:
                continue
            edges.append((a, b))
        candidates = []
        for (a, b), (c, d) in zip(edges, edges[1:]):
            if (x[b] - x[a]) * (x[d] - x[c]) <= 0:
                continue
            start = (t[b-1] + t[b]) / 2
            end = (t[c] + t[c+1]) / 2
            duration = end - start
            if duration >= .48:
                symbol = "S" if duration < 1.45 else "L" if duration < 3 else "?"
                candidates.append((start, end, duration, symbol))
        # This particular layout reserves sustained trains of holds for data.
        if len(candidates) >= tc.WIDTH:
            yield candidates


def measure(rows):
    for train in trains(rows):
        yield from train


def replay(files):
    # Never count a recording break as a pause.
    word = "".join(event[3] for path in files
                   for event in measure(track(path)))
    text = ""
    for i in range(0, len(word) - tc.WIDTH + 1, tc.WIDTH):
        code = word[i:i+tc.WIDTH]
        if code == tc.STOP:
            return text, True, word[:i+tc.WIDTH]
        text += tc.BY_PATTERN.get(code, "?")
    return text, False, word


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / "run/logo"
    text, ended, word = replay(sorted(folder.glob("phone-*.csv")))
    print(f"{len(word)} candidates, {text!r}, {'STOP received' if ended else 'incomplete'}")
