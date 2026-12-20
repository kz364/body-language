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
job = {"proc": None, "log": [], "started": time.time()}
LOCK = threading.Lock()

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Caricature robot</title><style>
:root{--bg:#f6f3ec;--ink:#1d2433;--mute:#6b7280;--line:#d9d3c5;--card:#fffdf8;--go:#24457a;--stop:#a8322b}
*{box-sizing:border-box}body{margin:0;font:16px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--ink)}
main{max-width:1080px;margin:0 auto;padding:24px 20px 60px}h1{font-size:22px;margin:0 0 4px}p.sub{margin:0 0 20px;color:var(--mute)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}@media(max-width:800px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}h2{font-size:15px;margin:0 0 10px}
#drop{border:2px dashed var(--line);border-radius:8px;min-height:300px;display:flex;align-items:center;justify-content:center;text-align:center;color:var(--mute);overflow:hidden;position:relative;cursor:pointer}
#drop.over{border-color:var(--go);background:#eef2f9}#drop img,#drop video{max-width:100%;max-height:420px;display:block}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
button{font:inherit;padding:8px 14px;border-radius:7px;border:1px solid var(--line);background:#fff;color:var(--ink);cursor:pointer}
button.go{background:var(--go);color:#fff;border-color:var(--go)}button.stop{background:var(--stop);color:#fff;border-color:var(--stop)}
button:disabled{opacity:.45;cursor:not-allowed}label{display:flex;gap:6px;align-items:center}input[type=number]{font:inherit;width:84px;padding:6px;border:1px solid var(--line);border-radius:6px}
.warn{background:#fbf1dc;border:1px solid #e6cf99;border-radius:7px;padding:8px 10px;margin-top:12px;font-size:14px}
pre{background:#161a22;color:#d7dce5;border-radius:8px;padding:12px;height:230px;overflow:auto;font:12.5px/1.45 ui-monospace,Menlo,monospace;margin:0;white-space:pre-wrap}
.shots{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px}.shots figure{margin:0}.shots img{width:100%;border:1px solid var(--line);border-radius:6px;background:#fff}
figcaption{font-size:13px;color:var(--mute);margin-top:4px}#state{font-weight:600}
</style></head><body><main>
<h1>Caricature robot</h1><p class="sub">Drop a photo or take one, then run. The photo is sent to OpenAI to make the caricature.</p>
<div class="grid">
<section class="card"><h2>1. Photo</h2>
<div id="drop" tabindex="0">Drop a photo here, or click to choose one</div>
<input id="file" type="file" accept="image/*" hidden>
<div class="row"><button id="cam">Use camera</button><button id="snap" disabled>Take photo</button><button id="clear" disabled>Clear</button></div>
</section>
<section class="card"><h2>2. Run</h2>
<div class="row"><label>Paper near edge <input id="paper" type="number" value="150" min="100" max="250"> mm from the base</label></div>
<div class="row"><label><input id="dry" type="checkbox" checked> Dry run (make the caricature and layout only; the arm does not move)</label></div>
<div id="realbox" class="warn" hidden><label><input id="clearok" type="checkbox"> I have looked at the arm: nobody is near it, the marker is in the gripper and fresh paper is down.</label>
<div style="margin-top:6px">The arm will mark the frame, then draw without stopping for a check of the touch heights.</div></div>
<div class="row"><button id="run" class="go" disabled>Run</button><button id="stop" class="stop" disabled>Stop the arm</button><span id="state">Idle</span></div>
<div class="shots" id="shots"></div>
</section></div>
<section class="card" style="margin-top:20px"><h2>Progress</h2><pre id="log">Nothing has run yet.</pre></section>
</main><script>
const $=id=>document.getElementById(id);let photo=null,stream=null;
function show(url){photo=url;$('drop').innerHTML='';const i=new Image();i.src=url;$('drop').append(i);$('clear').disabled=false;gate()}
function gate(){$('run').disabled=!photo||running||(!$('dry').checked&&!$('clearok').checked)}
function stopCam(){if(stream){stream.getTracks().forEach(t=>t.stop());stream=null}$('snap').disabled=true}
function load(f){if(!f||!f.type.startsWith('image/'))return;stopCam();const r=new FileReader();r.onload=()=>show(r.result);r.readAsDataURL(f)}
$('drop').onclick=()=>{if(!stream)$('file').click()};$('file').onchange=e=>load(e.target.files[0]);
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('over')};$('drop').ondragleave=()=>$('drop').classList.remove('over');
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('over');load(e.dataTransfer.files[0])};
document.onpaste=e=>{const it=[...e.clipboardData.items].find(i=>i.type.startsWith('image/'));if(it)load(it.getAsFile())};
$('cam').onclick=async()=>{try{stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280},height:{ideal:960}}});
 photo=null;$('drop').innerHTML='';const v=document.createElement('video');v.autoplay=true;v.playsInline=true;v.srcObject=stream;$('drop').append(v);$('snap').disabled=false;$('clear').disabled=false;gate()}
 catch(err){$('drop').textContent='Camera not available: '+err.message}};
$('snap').onclick=()=>{const v=$('drop').querySelector('video');const c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);stopCam();show(c.toDataURL('image/jpeg',.92))};
$('clear').onclick=()=>{stopCam();photo=null;$('drop').textContent='Drop a photo here, or click to choose one';$('clear').disabled=true;gate()};
$('dry').onchange=()=>{$('realbox').hidden=$('dry').checked;gate()};$('clearok').onchange=gate;
let running=false;
$('run').onclick=async()=>{running=true;gate();$('shots').innerHTML='';
 const r=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({photo,paper:+$('paper').value,dry:$('dry').checked,clear:$('clearok').checked})});
 if(!r.ok){$('log').textContent=await r.text();running=false;gate()}};
$('stop').onclick=async()=>{await fetch('/stop',{method:'POST'})};
async function poll(){try{const s=await(await fetch('/status')).json();running=s.running;$('state').textContent=s.state;$('stop').disabled=!s.running;
 if(s.log.length){const l=$('log');const end=l.scrollTop+l.clientHeight>=l.scrollHeight-8;l.textContent=s.log.join('\n');if(end)l.scrollTop=l.scrollHeight}
 const have=new Set([...$('shots').querySelectorAll('img')].map(i=>i.dataset.k));
 for(const [k,cap,url] of s.images){if(have.has(k))continue;const f=document.createElement('figure');f.innerHTML=`<a href="${url}" target="_blank"><img data-k="${k}" src="${url}"></a><figcaption>${cap}</figcaption>`;$('shots').append(f)}
 gate()}catch(e){$('state').textContent='Server not reachable'}setTimeout(poll,1000)}poll();
</script></body></html>"""

def reader(p):
    for ln in p.stdout:
        with LOCK: job["log"].append(ln.rstrip())

def images():
    """Pictures the run has produced so far, found from the paths it printed."""
    with LOCK: text = "\n".join(job["log"])
    out, m = [], re.search(r"photo\s+saved: (\S+)", text)
    if m:
        d = Path(m.group(1)).parent
        for name, cap in (("caricature.png", "Caricature from OpenAI"), ("strokes.png", "Pen strokes")):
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
        if path == "/": return self.send(200, PAGE, "text/html; charset=utf-8")
        if path == "/status":
            p = job["proc"]; running = p is not None and p.poll() is None
            state = "Running" if running else "Idle" if p is None else "Finished" if p.returncode == 0 else "Stopped with an error (see progress)"
            with LOCK: log = job["log"][-400:]
            return self.send(200, json.dumps({"running": running, "state": state, "log": log, "images": images()}))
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
