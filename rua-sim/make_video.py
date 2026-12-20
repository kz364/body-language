"""Turn a folder recorded by record_cameras.py into MP4 files, at real speed.

    uv run --with imageio-ffmpeg --with pillow python make_video.py cloud-obs/video_<time> [--fps 10]

Writes <camera>.mp4 for each camera, and side_by_side.mp4 (phone view left, wrist right) when there are two.
Safe to run while the recording is still going: it uses the frames saved so far.
"""
import argparse, bisect, subprocess, sys
from pathlib import Path
from PIL import Image
import imageio_ffmpeg

ap = argparse.ArgumentParser(); ap.add_argument("folder"); ap.add_argument("--fps", type=float, default=10.0); ap.add_argument("--height", type=int, default=720)
a = ap.parse_args(); root = Path(a.folder)
cams = {}
for d in sorted(p for p in root.iterdir() if (p / "timestamps").exists()):
    rows = [ln.split() for ln in (d / "timestamps").read_text().splitlines() if len(ln.split()) == 2]
    rows = [(float(t), d / f"{int(n):05d}.jpg") for n, t in rows if (d / f"{int(n):05d}.jpg").exists()]
    if rows: cams[d.name] = rows
if not cams: sys.exit("no frames found")
end = min(r[-1][0] for r in cams.values()); start = max(r[0][0] for r in cams.values())
def frame(rows, t, cache={}):
    f = rows[max(0, bisect.bisect_right([r[0] for r in rows], t) - 1)][1]
    if f not in cache:
        cache.clear(); im = Image.open(f).convert("RGB")
        if im.height > im.width: im = im.rotate(90, expand=True)     # the phone sends portrait frames
        w = round(im.width * a.height / im.height / 2) * 2; cache[f] = im.resize((w, a.height))
    return cache[f]
def write(name, parts):
    ims = [frame(cams[c], start, {}) for c in parts]; W = sum(i.width for i in ims)
    out = root / name
    p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{a.height}",
                          "-r", str(a.fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(out)], stdin=subprocess.PIPE)
    caches = [{} for _ in parts]; t = start
    while t <= end:
        canvas = Image.new("RGB", (W, a.height)); x = 0
        for c, cache in zip(parts, caches):
            im = frame(cams[c], t, cache); canvas.paste(im, (x, 0)); x += im.width
        p.stdin.write(canvas.tobytes()); t += 1 / a.fps
    p.stdin.close(); p.wait(); print(f"{out}  ({end - start:.0f} s)")
for c in cams: write(c + ".mp4", [c])
if len(cams) == 2:
    names = sorted(cams, key=lambda c: "wrist" in c)                 # phone view on the left
    write("side_by_side.mp4", names)
