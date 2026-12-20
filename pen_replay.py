"""Combine synchronized views after phone-only decoding for the local dashboard."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from recording import save
from shared_demo import read_text


def publish(folder, output):
    run, first, bob = [json.loads((folder / name).read_text())
                       for name in ("run.json", "bob.json", "second.json")]
    nib = np.loadtxt(folder / "nib.csv", delimiter=",")
    stamps = np.loadtxt(folder / "phone_side/timestamps")
    wrist = np.loadtxt(folder / "wrist/timestamps")
    if not np.array_equal(stamps, wrist) or not np.array_equal(stamps[:, 1], nib[:, 0]):
        raise ValueError("Camera timestamps do not match the take")
    touching = nib[:, 4] <= 0
    strokes = int(np.count_nonzero(np.diff(touching.astype(int), prepend=0) == 1))
    output.mkdir(parents=True, exist_ok=False)
    frames = []
    trail = Image.new("RGB", (288, 140), "#fffaf1")
    last = None
    mint, orange, muted = "#75f0de", "#ffad74", "#adbfce"
    answer = bob["text"] or "unclear"
    with (folder / "replay.mjpeg").open("wb") as stream:
        for i, (t, x, y, _, gap) in enumerate(nib):
            im = Image.new("RGB", (1280, 588), "#0d1925")
            pen = ImageDraw.Draw(im)

            def label(x, y, text, size=22, color="#f9f8f5"):
                pen.text((x, y), text, font=ImageFont.load_default(size=size), fill=color)

            label(22, 16, "01   Phone   /   Bob's view", 24, mint)
            label(658, 16, "02   Wrist camera", 24)
            label(1148, 19, f"{t:05.1f} s", 20, muted)
            with Image.open(folder / "phone_side" / f"{i:05d}.jpg") as phone:
                im.paste(phone.transpose(Image.Transpose.ROTATE_90).resize((640, 360)), (0, 60))
            with Image.open(folder / "wrist" / f"{i:05d}.jpg") as hand:
                im.paste(hand, (640, 60))
            point = (round(144+y*3050), round(126-(x-.195)*3050))
            if gap <= 0 and last is not None:
                ImageDraw.Draw(trail).line((last, point), fill="#285ea1", width=4)
            last = point if gap <= 0 else None
            im.paste(trail, (978, 434))
            label(22, 437, "MuJoCo   /   Rainbow", 20, muted)
            label(22, 473, f"Alice    {run['secret']}", 28, orange)
            count = sum(end + .3 <= t for end in bob["ends"])
            word = bob["pattern"][:count]
            text = "".join(read_text(word[j:j+7]) or "?" for j in range(0, count-6, 7))
            label(22, 516, "Bob     " + (text or "..."), 28, mint)
            label(334, 440, f"Phone pauses    {count}", 19, muted)
            for j, symbol in enumerate(word):
                left = 334 + (j // 7)*101 + (j % 7)*12
                h = 26 if symbol == "L" else 11
                pen.rounded_rectangle((left, 498-h, left+7, 498), 3, mint if symbol != "?" else orange)
            label(334, 517, "First read   " + (first["text"] or "unclear") + "     /     Direction check   " +
                  (answer if i == len(nib)-1 else "replay"), 19)
            label(840, 443, "Tip contact" if gap <= 0 else "Tip lifted", 19, mint if gap <= 0 else muted)
            label(840, 480, f"{max(gap,0)*1000:.1f} mm", 20)
            if i % 2 == 0:
                frames.append(im.resize((960, 441)))
            im.save(stream, "JPEG", quality=95)
        im.save(output / "final.png")
        for _ in range(30):
            im.save(stream, "JPEG", quality=95)
    final = im.resize((960, 441))
    frames.extend([final] * 15)
    exact = bob["text"] == run["secret"]
    record = dict(mode="drawing", backend="mujoco", vision="phone + wrist", message="Shared timing",
                  job_label="Rainbow", secret=run["secret"], answer=answer, duration=run["duration"],
                  strokes=strokes, task_complete=strokes == 5, success=exact and strokes == 5,
                  exact=exact, first_read=first, phone_observer=bob, frames=len(stamps),
                  distance=float(np.linalg.norm(np.diff(nib[:, 1:4], axis=0), axis=1).sum()))
    save(output, record, frames=frames, fps=5)
    print("Contact intervals", strokes, "Bob", answer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    publish(args.folder, args.output)
