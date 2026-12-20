import json, subprocess, sys
from PIL import Image
R="/Users/xinyichen/rua/target/debug/rua"; ARM="host3-robot2-arm1"
X,Y=240,0
zs=[float(v) for v in sys.argv[1:]]
tiles=[]
for z in zs:
    job={"steps":[{"arms":{ARM:{"goal":{"position_mm":[X,Y,z],"orientation":{"approach":"down","jaw_yaw_degrees":90}},"max_joint_speed_degrees_per_second":6}}}]}
    rc=subprocess.run([R,"job","run","-","--purpose",f"Lower pencil to {z} mm"],input=json.dumps(job),capture_output=True,text=True).returncode
    out=subprocess.run([R,"observation","--camera","phone_side","--output","/Users/xinyichen/rua-sim/cloud-obs/probe"],capture_output=True,text=True).stdout
    st=json.loads(out)["state"]["arms"][0]["tool"]["position_mm"]
    im=Image.open("/Users/xinyichen/rua-sim/cloud-obs/probe/000.jpg").rotate(90,expand=True).crop((655,360,855,560)).resize((300,300))
    tiles.append(im); print(f"cmd {z} achieved z {st[2]} rc {rc}", flush=True)
W=Image.new("RGB",(300*len(tiles),300),"white")
for i,t in enumerate(tiles): W.paste(t,(300*i,0))
W.save("/Users/xinyichen/rua-sim/cloud-obs/probe/montage.jpg")
