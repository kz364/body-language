"""Local-only BODY LANGUAGE viewer. Run from the experiment directory."""
import argparse
import hashlib
import json
import os
import re
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

RUNS = Path("runs")
PATTERNS = {"M1": "[0-9]", "M2": "[0-9]{3}", "M3": "[A-Z]{3}",
            "M4": "[A-Za-z]{1,20}", "M5": ".{1,120}"}


def trials():
    for folder in RUNS.glob("*/*"):
        if folder.is_dir() and not (folder.is_symlink() or folder.parent.is_symlink()):
            yield folder


def read(path):
    try:
        if not path.is_symlink():
            data = json.loads(path.read_text())
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def queue():
    for folder in trials():
        path = folder / "pending.json"
        category = read(path).get("message")
        if category in PATTERNS and not (folder / "manual.txt").exists() and path.exists():
            key = hashlib.sha256(f"{folder}:{path.stat().st_mtime_ns}".encode()).hexdigest()
            yield key, folder, category


def publish(folder, text):
    # The runner can read immediately after seeing manual.txt. Never expose a partial write.
    with tempfile.NamedTemporaryFile(dir=folder, mode="w") as out:
        out.write(text)
        out.flush()
        os.link(out.name, folder / "manual.txt")


def catalog():
    items = []
    for folder in trials():
        file = folder / "result.json"
        if not file.is_file():
            continue
        record = read(file)
        if not record:
            continue
        items.append(dict(id=str(folder.relative_to(RUNS)), version=file.stat().st_mtime_ns // 1000,
                          level=record.get("level"), mode=record.get("mode"), backend=record.get("backend")))
    return sorted(items, key=lambda r: r["version"], reverse=True)


class Viewer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, body, kind="application/json"):
        if kind == "application/json":
            body = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get("Host") in {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path in ("/", "/judge"):
            return self.send(Path(__file__).with_suffix(".html").read_bytes(), "text/html; charset=utf-8")
        if path == "/catalog":
            return self.send(catalog())
        if path == "/queue":
            return self.send([dict(key=k, category=c, id=str(p.relative_to(RUNS))) for k, p, c in queue()])
        for folder in trials():
            prefix = f"/trial/{folder.relative_to(RUNS)}/"
            if path == prefix + "data":
                record = read(folder / "result.json")
                if record.get("answer") is None:
                    record.pop("secret", None)
                    record.pop("hypotheses", None)
                return self.send(record)
            for name, mime in [("sheet.png", "image/png"), ("replay.gif", "image/gif")]:
                asset = folder / name
                if path == prefix + name and asset.is_file() and not asset.is_symlink():
                    return self.send(asset.read_bytes(), mime)
        self.send_error(404)

    def do_POST(self):
        if (not self.allowed() or self.path != "/submit"
                or self.headers.get("Origin") != f"http://{self.headers.get('Host')}"
                or self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                return self.send_error(400)
            data = json.loads(self.rfile.read(size))
            value = data["value"]
            for key, folder, category in queue():
                if data["key"] == key:
                    if not re.fullmatch(PATTERNS[category], value) or not value.strip() or not value.isprintable():
                        return self.send_error(400)
                    publish(folder, value)
                    return self.send({"accepted": True})
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        except FileExistsError:
            pass
        self.send_error(409)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Viewer) as server:
        print(f"Projector http://127.0.0.1:{server.server_port}/   Judge /judge", flush=True)
        server.serve_forever()
