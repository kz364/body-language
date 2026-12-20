"""Lower the held pencil in small steps and report joint loads, to find the paper."""
import json, subprocess, sys
R = "/Users/xinyichen/rua/target/debug/rua"; ARM = "host3-robot2-arm1"
X, Y = 270, -10
def state():
    a = json.loads(subprocess.run([R, "state", "--raw"], capture_output=True, text=True).stdout)["arms"][0]
    return [v * 1000 for v in a["tool"]["position"]], a["measured_joint_efforts"]
def move(z):
    job = {"steps": [{"arms": {ARM: {"goal": {"position_mm": [X, Y, z], "orientation": {"approach": "down", "jaw_yaw_degrees": 90}},
                                     "max_joint_speed_degrees_per_second": 6}}}]}
    r = subprocess.run([R, "job", "run", "-", "--purpose", f"Probe for paper at {z} mm"], input=json.dumps(job), capture_output=True, text=True)
    return r.returncode
start, stop, step = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
_, base = state()
z = start
while z >= stop:
    rc = move(z)
    pos, eff = state()
    d = [round(e - b, 1) for e, b in zip(eff, base)]
    print(f"cmd z {z:5.1f}  achieved {pos[2]:5.1f}  rc {rc}  effort change {d}", flush=True)
    if rc != 0 or max(abs(v) for v in d[1:4]) > 10:
        print("STOP: move failed or load jumped (likely contact)"); break
    z -= step
