"""Replay the two planned pencil drawings through the local RUA fixture."""

import argparse
import math
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

import rua_backend
from recording import save

from . import moves


EXAMPLES = Path(__file__).resolve().parent / "examples" / "simple-objects"


class VirtualMarker(rua_backend.RuaBackend):
    def __init__(self, title):
        self.title = title
        self.ink = Image.new("RGB", (360, 360), "#faf7ef")
        self.cursor = 0
        self.inking = False
        self.caption = "Approach"
        super().__init__(vision="raw", fps=5)

    async def frame(self):
        camera = await super().frame()
        if self.inking:
            path = self.path[self.cursor:]
            if len(path) >= 2:
                ImageDraw.Draw(self.ink).line(
                    [(round(x * 359), round((1 - y) * 359)) for x, y in path],
                    fill="#244b47", width=4,
                )
                self.cursor = len(self.path) - 1
        frame = Image.new("RGB", (840, 420), "#112029")
        frame.paste(camera.resize((480, 360), Image.Resampling.LANCZOS), (0, 60))
        frame.paste(self.ink, (480, 60))
        label = ImageDraw.Draw(frame)
        label.text((16, 8), self.title, font=ImageFont.load_default(size=23), fill="white")
        label.text((16, 35), "MuJoCo side camera", font=ImageFont.load_default(size=15), fill="#c1d3d7")
        label.text((494, 19), f"Measured virtual ink  /  {self.caption}",
                   font=ImageFont.load_default(size=15), fill="#c1d3d7")
        return frame


def replay(source, output, title):
    doc = moves.load(source)
    sim = VirtualMarker(title)
    transform = rua_backend.target
    frames = []
    errors = []
    start = time.monotonic()
    try:
        for i, move in enumerate(doc["moves"], 1):
            x, y, lift = move["to"]
            # Paper right (-y) and forward (+x) map into the fixed side view.
            u, v = 0.5 - y * 5, 0.5 + (x - 0.195) * 5
            sim.caption = f"{move['kind']} {i}/{len(doc['moves'])}"
            sim.inking = move["kind"] == "draw"
            sim.cursor = max(0, len(sim.path) - 1)

            def target(u, v):
                px, _, pz = transform(u, v)
                return [px, -lift, pz]

            with patch.object(rua_backend, "target", target):
                frames.extend(sim.move([[u, v, move["nominal"]]]))
            errors.append(math.dist((u, v), sim.path[-1]) * 120)
            if move["kind"] == "lift":
                print(f"{title}: finished stroke {move['stroke'] + 1}", flush=True)

        sim.inking = False
        sim.caption = "complete"
        final = sim.runner.run(sim.frame())
        frames.extend([final] * (sim.fps * 3))
        wall = time.monotonic() - start
        save(output, dict(
            mode="drawing", backend="mujoco", vision="virtual ink", job_label=title,
            task_complete=True, wall_seconds=wall, moves=len(errors),
            strokes=doc["summary"]["strokes"], max_endpoint_error_mm=max(errors),
            duration=sim.duration, path=sim.path,
        ), frames=frames, fps=sim.fps)
        sim.ink.save(output / "virtual-ink.png")
        print(f"{title}: completed {len(errors)} moves in {wall:.1f}s; "
              f"maximum projected endpoint error {max(errors):.2f} mm; {output}", flush=True)
    finally:
        sim.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("objects", nargs="+", choices=("cup", "mint-tin"))
    args = parser.parse_args()
    labels = {"cup": "Paper cup", "mint-tin": "Yellow mint tin"}
    for name in args.objects:
        source = EXAMPLES / name / "moves.json"
        replay(source, args.output / name, labels[name])
