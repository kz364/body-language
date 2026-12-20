"""Save the RUA camera feeds to disk: one JPEG per frame plus timestamps, for each camera.

    python record_cameras.py [--cameras front host3_arm18_wrist] [--fps 10] [--seconds N]

Frames go to cloud-obs/video_<time>/<camera>/00000.jpg with a "timestamps" file (frame number, seconds since
start). Stop with Ctrl-C (or a kill signal). Uses the rua CLI, so it follows the robot saved by `rua select`. Only reads the cameras: no motion, no session change.
Turn a folder into a video afterwards with make_video.py.
"""
import argparse, os, signal, subprocess, threading, time
from pathlib import Path
R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))

ap = argparse.ArgumentParser()
ap.add_argument("--cameras", nargs="+", default=["front", "host3_arm18_wrist"])
ap.add_argument("--fps", type=float, default=10.0)
ap.add_argument("--seconds", type=float, help="stop after this long (default: until stopped)")
ap.add_argument("--out", default=str(Path(__file__).parent / "cloud-obs" / time.strftime("video_%Y%m%d_%H%M%S")))
a = ap.parse_args()

out = Path(a.out); stop = threading.Event(); t0 = time.time()
for sig in (signal.SIGINT, signal.SIGTERM): signal.signal(sig, lambda *_: stop.set())
def capture(cam):
    d = out / cam; d.mkdir(parents=True, exist_ok=True); n = bad = 0; last = b""
    with (d / "timestamps").open("a") as log:
        while not stop.is_set() and not (a.seconds and time.time() - t0 > a.seconds):
            start = time.time(); f = d / f"{n:05d}.jpg"
            r = subprocess.run([R, "camera", "snapshot", cam, "--out", str(f)], capture_output=True, text=True, timeout=20)
            if r.returncode == 0 and f.exists() and f.stat().st_size:
                data = f.read_bytes()
                if data == last: f.unlink()                          # the camera has not produced a new frame yet
                else: last = data; print(n, round(start - t0, 3), file=log, flush=True); n += 1
                bad = 0
            else:                                                    # a dropped frame or a short outage: keep going
                bad += 1
                if bad in (1, 50): print(f"{cam}: {r.stderr.strip()[:200]}", flush=True)
                time.sleep(0.5)
            time.sleep(max(0, 1 / a.fps - (time.time() - start)))
    print(f"{cam}: {n} frames in {time.time() - t0:.0f} s", flush=True)
print("recording to", out, flush=True)
threads = [threading.Thread(target=capture, args=(c,)) for c in a.cameras]
for t in threads: t.start()
while any(t.is_alive() for t in threads): time.sleep(0.2)
