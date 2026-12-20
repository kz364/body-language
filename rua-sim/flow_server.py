"""A small local page for the caricature workflow: drop a photo or take one with the webcam, then run.

  python flow_server.py [--port 8765]      then open http://127.0.0.1:8765

It runs caricature_flow.py on this machine with the photo. Listens on this computer only.
"Dry run" (on by default) makes the caricature and the layout picture without moving the arm.
"""
import argparse, base64, json, os, re, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
OBS = HERE / "cloud-obs"; OBS.mkdir(exist_ok=True)
R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))
ARM = os.environ.get("RUA_ARM", "host3-robot2-arm1")
job = {"proc": None, "log": [], "started": time.time(), "decoder": None, "message": False}
LOCK = threading.Lock()

PAGE = HERE / "flow_page.html"        # the page itself: edit it freely, it is re-read on every load
CAMS = {}                             # camera name -> (time taken, jpeg bytes)
CAM_LOCK = threading.Lock()
def camera_frame(name):
    """A recent frame from a RUA camera, at most 1.5 s old. One capture at a time."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", name): return None
    with CAM_LOCK:
        if name in CAMS and time.time() - CAMS[name][0] < 1.5: return CAMS[name][1]
        d = OBS / "live" / name
        subprocess.run(["rm", "-rf", str(d)]); subprocess.run([R, "observation", "--camera", name, "--output", str(d)], capture_output=True, timeout=20)
        f = d / "000.jpg"
        if not f.exists(): return None
        data = f.read_bytes()
        try:                                                        # phone cameras arrive lying on their side: stand them up
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            if im.height > im.width:
                buf = io.BytesIO(); im.rotate(90, expand=True).save(buf, "JPEG", quality=85); data = buf.getvalue()
        except Exception: pass
        CAMS[name] = (time.time(), data); return data

def reader(p):
    for ln in p.stdout:
        with LOCK: job["log"].append(ln.rstrip())
        if "starting the picture" in ln and job["message"] and job["decoder"] is None:
            # read the hidden message back from the arm's motion while it draws; the decoder is not told the text
            import timing_code
            job["decoder"] = timing_code.Decoder()
            threading.Thread(target=timing_code.watch, args=(job["decoder"], lambda: p.poll() is not None), daemon=True).start()
    d = job["decoder"]
    if d is not None:                                               # keep the motion record, for tuning the decoder
        try: (OBS / "decoder_samples.json").write_text(json.dumps(d.s))
        except Exception: pass

def decode_state():
    d = job["decoder"]
    if d is None:
        note = "Waiting for the drawing to start." if job["message"] and job["proc"] is not None and job["proc"].poll() is None else "Letters appear here as the arm's pauses are read during a real run."
        return {"text": "", "partial": "", "note": note}
    r = d.read()
    if r["ended"]:
        return {"text": r["text"], "partial": "", "note": "STOP received. A ? marks an unreadable character."}
    return {"text": r["text"], "partial": r["partial"], "note": f"Read from the arm's measured motion: {len(r['pattern'])} pauses so far. A ? is a group that is not a character."}

def images():
    """Pictures the run has produced so far, found from the paths it printed."""
    with LOCK: text = "\n".join(job["log"])
    out, m = [], re.search(r"photo\s+saved: (\S+)", text)
    if m:
        d = Path(m.group(1)).parent
        for name, cap in (("photo.jpg", "Photo"), ("caricature.png", "Caricature from OpenAI"), ("strokes.png", "Pen strokes")):
            if (d / name).exists(): out.append((name, cap, f"/file/{d.name}/{name}"))
    for key, cap, rel in (("layout", "Layout on the sheet", "draw_caricature/preview_frame.png"), ("marks", "Frame marks (touch heights)", "draw_frame/marks.jpg"),
                          ("ticks", "Frame marks, solid", "draw_frame/ticks.jpg")):
        f = OBS / rel
        if f.exists() and f.stat().st_mtime >= job["started"]: out.append((key, cap, f"/file/{rel}?t={int(f.stat().st_mtime)}"))
    for f in sorted((OBS / "draw_caricature").glob("views_*.jpg")):
        if f.stat().st_mtime >= job["started"]: out.append((f.name, "Finished drawing (wrist camera)", f"/file/draw_caricature/{f.name}"))
    return out

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, kind="application/json"):
        body = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/": return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if path == "/cameras":
            r = subprocess.run([R, "camera", "list"], capture_output=True, text=True)
            try: names = [c["name"] for c in json.loads(r.stdout) if c.get("available")]
            except Exception: names = []
            return self.send(200, json.dumps(names))
        if path.startswith("/cam/"):
            try: frame = camera_frame(path[5:])
            except Exception: frame = None
            return self.send(200, frame, "image/jpeg") if frame else self.send(503, "no frame", "text/plain")
        if path == "/status":
            p = job["proc"]; running = p is not None and p.poll() is None
            state = "Running" if running else "Idle" if p is None else "Finished" if p.returncode == 0 else "Stopped with an error (see progress)"
            with LOCK: log = job["log"][-400:]
            return self.send(200, json.dumps({"running": running, "state": state, "log": log, "images": images(), "decode": decode_state()}))
        if path.startswith("/file/"):
            f = (OBS / path[6:]).resolve()
            if OBS.resolve() in f.parents and f.is_file() and f.suffix in (".png", ".jpg"):
                return self.send(200, f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg")
        self.send(404, "not found", "text/plain")
    def do_POST(self):
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"): return self.send(403, "local only", "text/plain")
        if self.path == "/stop":
            p = job["proc"]
            if p is not None and p.poll() is None: p.terminate()
            subprocess.run([R, "stop", ARM], capture_output=True)
            with LOCK: job["log"].append("--- stopped from the page: the run was ended and the arm told to stop")
            return self.send(200, "{}")
        if self.path == "/run":
            if job["proc"] is not None and job["proc"].poll() is None: return self.send(409, "A run is already going.", "text/plain")
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            m = re.match(r"data:image/(png|jpeg|webp);base64,(.+)", d.get("photo") or "", re.S)
            if not m: return self.send(400, "No photo was sent.", "text/plain")
            if not d.get("dry") and not d.get("clear"): return self.send(400, "Tick the box confirming the arm is clear, or use a dry run.", "text/plain")
            up = OBS / "uploads"; up.mkdir(exist_ok=True)
            photo = up / time.strftime(f"photo_%Y%m%d_%H%M%S.{'jpg' if m[1] == 'jpeg' else m[1]}"); photo.write_bytes(base64.b64decode(m[2]))
            cmd = [sys.executable, "-u", str(HERE / "caricature_flow.py"), "--paper", str(float(d.get("paper", 150))), "--photo", str(photo)]
            cmd += ["--dry-run"] if d.get("dry") else ["--hands-clear", "--yes"]
            msg = re.sub(r"[^A-Za-z0-9 ]", "", str(d.get("message") or ""))[:24].strip()
            import timing_code
            msg = timing_code.message_or_default(msg)
            cmd += ["--message", msg]
            job["decoder"], job["message"] = None, bool(msg) and not d.get("dry")
            with LOCK: job["log"] = [f"--- {'dry run' if d.get('dry') else 'REAL RUN: the arm will move'}"]
            job["started"] = time.time()
            job["proc"] = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, cwd=HERE)
            threading.Thread(target=reader, args=(job["proc"],), daemon=True).start()
            return self.send(200, "{}")
        self.send(404, "not found", "text/plain")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765); a = ap.parse_args()
    print(f"open http://127.0.0.1:{a.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
