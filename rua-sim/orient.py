import json, subprocess, sys, math
R="/Users/xinyichen/rua/target/debug/rua"
def rot(q):  # [x,y,z,w] -> columns
    x,y,z,w=q
    return [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
def col(M,i): return [round(M[r][i],2) for r in range(3)]
cur=json.loads(subprocess.run([R,"state","--raw"],capture_output=True,text=True).stdout)["arms"][0]["tool"]["quaternion"]
M=rot(cur); print("now: localX",col(M,0),"localY(pencil)",col(M,1),"localZ(approach)",col(M,2))
pos=[float(v) for v in sys.argv[1:4]] if len(sys.argv)>3 else [200,0,90]
poses=[]
for ap in ([1,0,0],[1,0,-0.3],[1,0,0.3]):
    for yaw in range(0,360,30):
        poses.append({"pose":{"position_mm":pos,"orientation":{"approach":ap,"jaw_yaw_degrees":yaw}}})
r=subprocess.run([R,"preview-pose","-"],input=json.dumps({"arm":"host3-robot2-arm1","poses":poses}),capture_output=True,text=True)
d=json.loads(r.stdout)
for p,res in zip(poses,d["results"]):
    a=res["answer"]
    if a.get("status")!="projected": continue
    o=a["projection"]["outcome"]; po=o.get("pose")
    if not po: continue
    M=rot(po["quaternion"])
    print(p["pose"]["orientation"], "ok" if o.get("within_tolerance") else "no", "poserr",round(po.get("position_error_mm",0),1),"orerr",po.get("orientation_error_degrees"),"pencil(+Y)",col(M,1))
