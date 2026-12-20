"""Run the drawing planner through the private RUA MuJoCo backend only."""
import argparse
import asyncio
import json
import math
import os
import runpy
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from hebbian_rua.client.contract.server_api import (
    GraspOrientation, JobMove, JobPoseGoal, JobRunCompleted, JobWaypoint,
    PosePreviewCandidate, PreviewPose,
)
from rua_backend import RuaBackend
from shared_demo import encode


def drawing(width, up, pace):
    """Run the team's planner with hardware calls intercepted. Preview for real in MuJoCo."""
    jobs = []
    def intercept(cmd, **kwargs):
        data=json.loads(kwargs["input"])
        if cmd[1]=="preview-pose":
            # Defer reachability to the SDK checks on the full generated plan.
            response={"results":[{"answer":{"status":"projected","projection":{"outcome":{"within_tolerance":True}}}} for _ in data["poses"]]}
            return SimpleNamespace(returncode=0,stdout=json.dumps(response))
        if cmd[1:3]==["job","run"]:
            if cmd[-1]=="Look at the drawing":
                raise Finished
            jobs.append([s["arms"]["arm"] for s in data["steps"]])
            return SimpleNamespace(returncode=0,stdout="",stderr="")
        raise RuntimeError("Unexpected planner I/O")

    class Finished(Exception):
        pass

    with tempfile.TemporaryDirectory() as tmp:
        script=Path(tmp)/'draw_strokes.py'
        shutil.copyfile(Path(__file__).parent/'rua-sim/draw_strokes.py',script)
        design=Path(tmp)/'hatching.json'
        design.write_text(json.dumps([[[width*(i%2)/1000,i*.004] for i in range(8)]]))
        argv=[str(script),str(design),'--profile','upright','--area',str(205-width/2),str(205+width/2),'--up',str(up),'--pace',str(pace),'draw','--no-message','--cal','175,-20,70','175,20,70','235,0,70']
        with patch.dict(os.environ,RUA_ARM="arm",RUA_CLI="NO_HARDWARE"),patch.object(sys,"argv",argv),patch("subprocess.run",side_effect=intercept):
            try:
                runpy.run_path(str(script))
            except Finished:
                pass
    if len(jobs)!=1 or len(jobs[0])!=10:
        raise ValueError("Unexpected drawing structure")
    return jobs[0]


def pose(p):
    o=p["orientation"]
    return JobPoseGoal(position=[n/1000 for n in p["position_mm"]],orientation=GraspOrientation(approach=o["approach"],jaw_yaw_radians=math.radians(o["jaw_yaw_degrees"])))


def split(steps, message):
    """Split timed legs at existing waypoints and preserve all pose targets."""
    beats=iter(encode(message,max_hold=1.2)) if message else None
    plan=[]
    for s in steps:
        points=[(pose(w["at"]),w.get("at_seconds")) for w in s.get("waypoints",[])]
        points.append((pose(s["goal"]),s.get("at_seconds")))
        cuts=[round(len(points)*i/3) for i in (1,2)] if beats and "at_seconds" in s else []
        start=0
        offset=0
        for stop in cuts+[len(points)]:
            goal,end=points[stop-1]
            move=JobMove(goal=goal,max_joint_speed=math.radians(s["max_joint_speed_degrees_per_second"]),
                         at_seconds=end-offset if end else None,
                         waypoints=[JobWaypoint(at=p,at_seconds=t-offset if t else None) for p,t in points[start:stop-1]])
            plan.append((move,next(beats).hold_seconds if stop in cuts else 0))
            offset=end
            start=stop
    return plan


def targets(plan):
    return [p for m,_ in plan for p in [*(w.at for w in m.waypoints),m.goal]]


async def preflight(sim,poses):
    for i in range(0,len(poses),32):
        candidates=[PosePreviewCandidate(id=str(uuid.uuid4()),pose=PreviewPose(position=p.position,orientation=p.orientation)) for p in poses[i:i+32]]
        replies=await sim.arm.preview_poses(candidates)
        for p,r in zip(candidates,replies.results,strict=True):
            if not getattr(getattr(getattr(r.answer,'projection',None),'outcome',None),'within_tolerance',False):
                raise ValueError(f"Unreachable simulator pose {p.pose.position}")


async def trace(sim, plan, out):
    out.mkdir(parents=True,exist_ok=False)
    async def execute():
        for i,(move,hold) in enumerate(plan):
            begin=sim.log.tell()
            r=await sim.arm.run_job([move],purpose="Virtual hatch drawing")
            if not isinstance(r.phase,JobRunCompleted):
                raise RuntimeError(f"Step {i}: {r.phase}")
            sim.sample()
            spans.append([(begin-byte_start)//32,(sim.log.tell()-byte_start)//32,move.at_seconds is not None])
            if hold:
                await asyncio.sleep(hold)
            print(out.name,i+1,len(plan),flush=True)

    sim.sample(reset=True)
    offset=len(sim.path)
    byte_start=sim.log.tell()
    spans=[]
    frames=[]
    stamps=[]
    start=time.monotonic()
    async with asyncio.TaskGroup() as tasks:
        job=tasks.create_task(execute())
        while not job.done():
            tick=time.monotonic()
            frames.append(await sim.frame())
            stamps.append(tick-start)
            sim.sample()
            await asyncio.sleep(max(0,1/20-(time.monotonic()-tick)))
    wall=time.monotonic()-start
    sim.sample()
    metrics={"wall":wall,"frames":len(frames),"holds":sum(h for _,h in plan)}
    print(out,metrics,flush=True)
    sim.log.seek(byte_start)
    samples=np.frombuffer(sim.log.read(),dtype="<f8")
    np.savetxt(out/"tip.csv",samples[:len(samples)//4*4].reshape(-1,4),delimiter=",")
    (out/"strokes.json").write_text(json.dumps(spans))
    np.savetxt(out/"xz-mm.csv",np.array(sim.path[offset:])*120+[180,100],delimiter=",")
    (out/"metrics.json").write_text(json.dumps(metrics))
    (out/"timestamps.json").write_text(json.dumps(stamps))
    for i,frame in enumerate(frames):
        frame.save(out/f"{i:04}.jpg",quality=96)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--width",type=float,default=60)
    parser.add_argument("--up",type=float,default=74)
    parser.add_argument("--pace",type=float,default=14)
    parser.add_argument("--messages",nargs="+",default=["base","HI"])
    args=parser.parse_args()
    steps=drawing(args.width,args.up,args.pace)
    base=split(steps,None)
    sim=RuaBackend(vision="raw",fps=20)
    try:
        sim.runner.run(preflight(sim,targets(base)))
        for index,name in enumerate(args.messages):
            if name!="base" and (len(name)!=2 or not name.isalnum()):
                raise ValueError("Expected two characters")
            plan=base if name=="base" else split(steps,name)
            if targets(plan)!=targets(base):
                raise ValueError("Geometry changed")
            if index:
                sim.last_target=None
                sim.move([(0.5,0.5,1.0)])
            sim.runner.run(trace(sim,plan,args.out/name))
    finally:
        sim.close()


if __name__=="__main__":
    main()
