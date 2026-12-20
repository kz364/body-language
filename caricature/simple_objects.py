"""Export two hand-drawn object caricatures as timed pencil moves."""

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

import moves


ROOT = Path(__file__).parent
CANVAS = (800, 760)
AREA = (0.12, 0.27, -0.055, 0.055)


def curve(start, control1, control2, end, steps=5):
    points = []
    for i in range(steps + 1):
        t = i / steps
        s = 1 - t
        points.append(tuple(
            s**3 * a + 3 * s**2 * t * b + 3 * s * t**2 * c + t**3 * d
            for a, b, c, d in zip(start, control1, control2, end)
        ))
    return points


def join(*parts):
    return [*parts[0], *(point for part in parts[1:] for point in part[1:])]


def ellipse(x, y, rx, ry):
    steps = 24
    points = [
        (x + rx * math.cos(i * math.tau / steps), y + ry * math.sin(i * math.tau / steps))
        for i in range(steps)
    ]
    return [*points, points[0]]


def cup():
    rim = ellipse(398, 233, 246, 108)
    body = join(
        [(644, 233), (539, 629)],
        curve((539, 629), (488, 709), (295, 714), (247, 634), steps=8),
        [(247, 634), (152, 233)],
    )
    return [(body, "#f3eddd"), (rim, "#e2cca1")]


def mint_tin():
    lid = join(
        [(204, 205), (649, 217)],
        curve((649, 217), (705, 219), (732, 252), (726, 309)),
        [(726, 309), (701, 500)],
        curve((701, 500), (692, 556), (658, 585), (603, 583)),
        [(603, 583), (158, 567)],
        curve((158, 567), (97, 563), (72, 532), (82, 473)),
        [(82, 473), (116, 274)],
        curve((116, 274), (125, 227), (154, 202), (204, 205)),
    )
    base = join(
        curve((82, 473), (60, 548), (95, 602), (151, 606)),
        [(151, 606), (599, 621)],
        curve((599, 621), (662, 623), (700, 585), (710, 526)),
        [(710, 526), (726, 309)],
    )
    return [(base, "#c1ad6f"), (lid, "#f6ce4a")]


def on_paper(drawing, area):
    """Fit the strokes into the same paper frame as the face caricature."""
    x0, x1, y0, y1 = area
    points = [point for stroke, _ in drawing for point in stroke]
    columns, rows = zip(*points)
    left, right, top, bottom = min(columns), max(columns), min(rows), max(rows)
    scale = min((x1 - x0) / (bottom - top), (y1 - y0) / (right - left))
    paper_x, paper_y = (x0 + x1) / 2, (y0 + y1) / 2
    center_x, center_y = (left + right) / 2, (top + bottom) / 2
    return moves.clean([
        [(paper_x - (y - center_y) * scale, paper_y - (x - center_x) * scale)
         for x, y in stroke]
        for stroke, _ in drawing
    ])


def preview(drawing, output):
    image = Image.new("RGB", (CANVAS[0] * 2, CANVAS[1] * 2), "#faf7ef")
    pen = ImageDraw.Draw(image)
    for stroke, fill in drawing:
        points = [(x * 2, y * 2) for x, y in stroke]
        pen.polygon(points, fill=fill)
        pen.line(points, fill="#293e3b", width=10, joint="curve")
    image.resize(CANVAS, Image.Resampling.LANCZOS).save(output, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "simple-objects")
    parser.add_argument("--area", type=float, nargs=4, default=AREA,
                        metavar=("X0", "X1", "Y0", "Y1"), help="drawing area in metres")
    args = parser.parse_args()
    x0, x1, y0, y1 = args.area
    if not (all(math.isfinite(v) for v in args.area) and x0 < x1 and y0 < y1):
        parser.error("expected finite, increasing x and y bounds")

    for name, drawing in (("cup", cup()), ("mint-tin", mint_tin())):
        folder = args.out / name
        strokes = on_paper(drawing, args.area)
        doc = moves.export(strokes, folder / "moves.json", source=name)
        (folder / "strokes.json").write_text(json.dumps(doc["strokes"]) + "\n")
        preview(drawing, folder / "preview.png")
        summary = doc["summary"]
        print(f"{name}: {summary['strokes']} strokes, {summary['moves']} moves, "
              f"{summary['nominal_seconds']:.1f} nominal seconds")


if __name__ == "__main__":
    main()
