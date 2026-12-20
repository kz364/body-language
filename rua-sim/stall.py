import json, subprocess, sys
R="/Users/xinyichen/rua/target/debug/rua"; A="host3-robot2-arm1"
x,y,z0,z1=(float(v) for v in sys.argv[1:5])
def go(z):
    j={"steps":[{"arms":{A:{"goal":{"position_mm":[x,y,z],"orientation":{"approach":"down","jaw_yaw_degrees":90}},"max_joint_speed_degrees_per_second":5}}}]}
    r=subprocess.run([R,"job","run","-","--purpose",f"Lower marker to {z}"],input=json.dumps(j),capture_output=True,text=True)
    s=json.loads(subprocess.run([R,"state"],capture_output=True,text=True).stdout)["arms"][0]["tool"]["position_mm"][2]
    return r.returncode, s
prev=[]; z=z0
while z>=z1:
    rc,m=go(z); prev.append(m)
    print(f"cmd {z:.0f} measured {m:.1f} rc {rc}",flush=True)
    if len(prev)>=3 and prev[-3]-prev[-1]<1.0:
        print("STALL: arm stopped descending -> touching paper"); break
    z-=2
