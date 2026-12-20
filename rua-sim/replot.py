"""Redraw a saved run as lines: uv run --project ~/rua python ~/rua-sim/replot.py HELLO 30"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from draw import layout

text, height_mm = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 40.0
out = Path.home() / "rua-sim" / "out"
samples = json.loads((out / f"{text}_samples.json").read_text())
stats = json.loads((out / f"{text}_result.json").read_text())
z_down = 0.03
strokes = layout(text, height_mm / 1000, 0.2, 0.0, 0.005)
ink = [(x, y) for _, x, y, z in samples if z < z_down + 0.004]
allpts = [p for s in strokes for p in s] + ink
xs, ys = [p[0] for p in allpts], [p[1] for p in allpts]
pad, scale = 0.01, 8000
W = int((max(ys) - min(ys) + 2 * pad) * scale); H = int((max(xs) - min(xs) + 2 * pad) * scale)
to_px = lambda x, y: ((max(ys) + pad - y) * scale, (max(xs) + pad - x) * scale)
img = Image.new("RGB", (W, H + 40), "white"); d = ImageDraw.Draw(img)
for s in strokes:
    d.line([to_px(*p) for p in s], fill=(170, 200, 240), width=14)
run = []
for _, x, y, z in samples + [[0, 0, 0, 1]]:
    if z < z_down + 0.004:
        run.append(to_px(x, y))
    else:
        if len(run) > 1:
            d.line(run, fill=(20, 20, 20), width=4, joint="curve")
        run = []
d.text((10, H + 10), f"blue = intended, black = traced tip.  median err {stats['error_mm_median']:.1f} mm, "
       f"p95 {stats['error_mm_p95']:.1f} mm", fill="black")
img.save(out / f"{text}.png"); print("saved", out / f"{text}.png")
