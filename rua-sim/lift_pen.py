"""Lift the leaned pen straight up from wherever it stopped (portrait20 setup)."""
import json, math, os, subprocess
import portrait_calibration as pc
R = os.environ.get("RUA_CLI", os.path.expanduser("~/rua/target/debug/rua"))
st = json.loads(subprocess.run([R, "state", "--raw"], capture_output=True, text=True).stdout)["arms"][0]
x, y, z = (v * 1000 for v in st["tool"]["position"])
t = math.atan2(y, x - 38.8)
for _ in range(5):
    tx, ty = x + 24.283 * math.cos(t), y + 24.283 * math.sin(t); t = math.atan2(ty, tx - 38.8)
r = subprocess.run([R, "job", "run", "-", "--purpose", "Lift the pen after a failed stroke"], capture_output=True, text=True,
                   input=json.dumps({"steps": [{"arms": {pc.ARM: {"goal": pc.pose(tx, ty, pc.UP), "max_joint_speed_degrees_per_second": 5}}}]}))
print("lifted" if r.returncode == 0 else "lift FAILED: " + (r.stdout + r.stderr)[-200:])
