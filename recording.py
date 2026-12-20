import json
import math

from PIL import Image


def sheet(frames, limit=25):
    n = min(limit, len(frames))
    cols = math.ceil(math.sqrt(n))
    w, h = frames[0].size
    scale = min(1, 320 / max(w, h))
    w, h = int(w * scale), int(h * scale)
    out = Image.new("RGB", (cols * w, math.ceil(n / cols) * h))
    for i in range(n):
        idx = round(i * (len(frames) - 1) / (n - 1)) if n > 1 else -1
        out.paste(frames[idx].resize((w, h)), (i % cols * w, i // cols * h))
    return out


def save(folder, record, sim=None, frames=None, fps=5):
    folder.mkdir(parents=True, exist_ok=True)
    if sim:
        record.update(
            distance=sim.distance,
            duration=sim.duration,
            coverage=sim.coverage,
            path=sim.path,
            covered=sorted(sim.covered),
        )
    if frames:
        sheet(frames).save(folder / "sheet.png")
        frames[0].save(
            folder / "temp.gif",
            save_all=True,
            append_images=frames[1:],
            duration=round(1000 / fps),
            loop=0,
        )
        (folder / "temp.gif").replace(folder / "replay.gif")
    tmp = folder / "result.tmp"
    tmp.write_text(json.dumps(record, indent=2))
    tmp.replace(folder / "result.json")
