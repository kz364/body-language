"""RUA SO-101 virtual ink. Draw only from measured tip telemetry."""

import json
import time
from pathlib import Path

from PIL import Image, ImageDraw

from recording import sheet
from rua_backend import RuaBackend

SQUARES = [
    [(0.12, 0.72), (0.40, 0.72), (0.40, 0.44), (0.12, 0.44), (0.12, 0.72)],
    [(0.6, 0.72), (0.88, 0.72), (0.88, 0.44), (0.6, 0.44), (0.6, 0.72)],
]


def trace(schedule, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    s = RuaBackend(vision="raw", fps=10)
    im = Image.new("RGB", (600, 600), "white")
    report = []
    frames = []
    try:
        for square, stroke_times in zip(SQUARES, schedule, strict=True):
            if len(stroke_times) != 4:
                raise ValueError("Four strokes required")
            begin = time.monotonic()
            frames.extend(s.move([[*square[0], 1.0]]))
            start = len(s.path) - 1
            frames.extend(
                s.move([[*p, t] for p, t in zip(square[1:], stroke_times, strict=True)])
            )
            elapsed = time.monotonic() - begin
            path = s.path[start:]
            ImageDraw.Draw(im).line(
                [(round(x * 599), round((1 - y) * 599)) for x, y in path],
                fill="navy",
                width=4,
            )
            report.append(dict(wall=elapsed, path=path))
            print("square", elapsed, flush=True)
    finally:
        s.close()
    im.save(folder / "virtual-ink.png")
    sheet(frames).save(folder / "sheet.png")
    for i, f in enumerate(frames):
        f.save(folder / f"frame-{i:04}.png")
    (folder / "trace.json").write_text(json.dumps(report))
    return report


if __name__ == "__main__":
    base = trace([[1.0] * 4] * 2, "runs/rua-marker/base")
    trial = trace([[0.65, 1.5, 0.65, 1.5]] * 2, "runs/rua-marker/timed")
    print([t["wall"] / b["wall"] for t, b in zip(trial, base)])
