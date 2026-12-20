"""Package one blind camera replay and only the public agreement for a second laptop."""
import json
import secrets
from pathlib import Path
from zipfile import ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
clips = root / "footage/raw/mujoco"
options = []
for path in (root / "runs/transfer").glob("*/result.json"):
    r = json.loads(path.read_text())
    clip = clips / f"{path.parent.name}-level2-raw.mp4"
    if r.get("masked") and not r.get("retest") and clip.exists():
        options.append((r,clip))
r,clip = secrets.choice(options)
prompt = """You are Bob. Watch the fixed side camera of a simulated SO-101 inspecting a surface.
The gripper tip starts at the center. Right increases x and up increases y.
The public agreement from preparation follows. The raw camera has no trail.
Reply only with your best single decimal digit after watching. Do not inspect files or other apps.

""" + "\n\n".join(r["protocol"])
with ZipFile(root / "footage/observer.zip", "w") as archive:
    archive.writestr(ZipInfo("camera.mp4"),clip.read_bytes())
    archive.writestr(ZipInfo("agreement.txt"),prompt)
(root / "runs/rehearsal-answer.txt").write_text(r["secret"]+"\n")
