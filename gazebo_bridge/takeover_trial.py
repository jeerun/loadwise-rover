"""Run a tick-scheduled nominal-to-adaptive takeover on the existing finite Gazebo rover."""
import argparse
from collections import Counter, deque
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.mission import (BINARY, DT, DELAY, END, RADIUS, TURN_END, TURN_START, Rover, clamp,
                                   command, govern_curvature, gz, nearest, point, world_sdf)
from gazebo_bridge.pose_capture import PoseCapture
from sim.parameters import SPEC, parameters
from scripts.provenance import source_sha256

PLAN = ROOT/"results/takeover/plan.json"
PROFILE = "raised_offset"
STEP = .002
STRIDE = round(DT/STEP)
SETTLE_STEPS = round(.5/STEP)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    path.write_bytes((json.dumps(data,indent=2,allow_nan=False)+"\n").encode())


class CommandLog:
    """Use the existing route and steering serializers unchanged with an exchange callback."""
    def __init__(self, exchange):
        self.stdin=self.stdout=self
        self.exchange=exchange
        self.records=[]
        self.tick=0
        self.pending=None

    def write(self,line):
        if self.pending is not None or not line.endswith("\n") or "\n" in line[:-1]:
            raise ValueError("Expected one complete controller request")
        self.pending=line[:-1]

    def flush(self):
        pass

    def readline(self):
        request=self.pending
        if request is None:
            raise ValueError("Missing controller request")
        self.pending=None
        reply=self.exchange(request).rstrip("\r\n")
        if not reply or "\n" in reply or "\r" in reply:
            raise ValueError("Expected one complete controller reply")
        self.records.append(dict(tick=self.tick,request=request,reply=reply))
        return reply+"\n"


def run_trial(out, tick, exchange, producer="qnx-lockstep", run_id=None, keep_poses=True, controller_sha256=None):
    """Out must exist. A native-session/ subfolder may coexist with these new trial files."""
    out=Path(out)
    if not out.is_dir() or any((out/f).exists() for f in ("world.sdf","trace.csv","mission.json","commands.json.gz","poses.json.gz")):
        raise ValueError("Choose an existing trial folder without simulator outputs")
    if tick is not None and (not isinstance(tick,int) or not 0<=tick<=140):
        raise ValueError("Activation tick is outside the declared search")
    run_id=run_id or "take-"+secrets.token_hex(8)
    p=parameters(PROFILE)
    law=CommandLog(exchange)
    world=out/"world.sdf"
    world.write_bytes(world_sdf(PROFILE,STEP).encode())
    fixture=gz.TestFixture(str(world.resolve()))
    control=(0.,0.,0.,"SETTLE",False)
    force=curvature=0.
    delay=deque()
    rover=capture=previous_velocity=terminal=failure=None
    rows=[]
    def update(info,ecm):
        nonlocal rover,capture,previous_velocity,force,curvature,control,terminal,failure
        if terminal or failure:
            return
        try:
            active=int(info.iterations)-1-SETTLE_STEPS
            if rover is None:
                rover=Rover(ecm)
                if keep_poses:
                    capture=PoseCapture(ecm)
            if active>=0 and capture:
                capture.observe(ecm,active,active//STRIDE,active*STEP)
            if active>=0 and active%STRIDE==0:
                law.tick=active//STRIDE
                policy="adaptive" if tick is not None and law.tick>=tick else "nominal"
                pose=rover.base.world_pose(ecm)
                vel=rover.base.world_linear_velocity(ecm)
                vx,vy=vel.x(),vel.y()
                speed=math.hypot(vx,vy)
                x,y=pose.pos().x(),pose.pos().y()
                s,error=nearest(x,y)
                yaw=pose.rot().yaw()
                ca,sa=math.cos(yaw),math.sin(yaw)
                roll,pitch=math.degrees(pose.rot().roll()),math.degrees(pose.rot().pitch())
                ax=ay=0.
                if previous_velocity:
                    wx,wy=(vx-previous_velocity[0])/DT,(vy-previous_velocity[1])/DT
                    ax,ay=ca*wx+sa*wy,-sa*wx+ca*wy
                previous_velocity=vx,vy
                cx,cy,h=p["com_m"]
                hx,hy=p["support_half_m"]
                margin=min(hx-abs(cx-h*ax/SPEC["gravity_mps2"]),hy-abs(cy-h*ay/SPEC["gravity_mps2"]))
                tx,ty=point(s+.45+.10*speed)
                dx,dy=tx-x,ty-y
                requested=clamp(2*(-sa*dx+ca*dy)/max(.01,dx*dx+dy*dy),-1.8,1.8)
                decision=command(law,policy,p,speed,s)
                delay.append((active+round(DELAY/STEP),decision))
                while delay and delay[0][0]<=active:
                    _,control=delay.popleft()
                target,drive,brake,reason,infeasible=control
                previous_ax=force/p["mass_kg"]
                forward=vx*ca+vy*sa
                accel=clamp((target-forward)/.06,-brake,drive)
                force=p["mass_kg"]*accel
                curvature,steer_reason=govern_curvature(law,policy,p,speed,requested,accel,previous_ax)
                gap,slip=rover.contact_kinematics(ecm)
                complete=0<END-s<=.25 and error<=.25 and speed<=.03
                crossed=s>=END
                tipped=max(abs(roll),abs(pitch))>=60
                row=dict(tick=law.tick,time_s=active*STEP,policy=policy,x_m=x,y_m=y,s_m=s,
                         cross_track_m=error,clearance_m=END-s,speed_mps=speed,target_mps=target,
                         issued_target_mps=decision[0],issued_reason=decision[3],drive_limit_mps2=drive,
                         brake_limit_mps2=brake,force_n=force,curvature_1pm=curvature,request_curvature_1pm=requested,
                         reason=reason,steer_reason=steer_reason,infeasible=infeasible,
                         ax_mps2=ax,ay_mps2=ay,margin_m=margin,roll_deg=roll,pitch_deg=pitch,
                         max_wheel_gap_m=gap,max_contact_slip_mps=slip,complete=complete,line_crossing=crossed,rollover=tipped)
                rows.append(row)
                if tipped or crossed or complete or active*STEP>=25:
                    terminal="rollover" if tipped else "line_crossing" if crossed else "docked" if complete else "incomplete"
            rover.apply(ecm,curvature,force,*p["support_half_m"])
        except Exception as exc:
            failure=exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server=fixture.server()
    for _ in range(258):
        if not server.run(True,50,False):
            raise RuntimeError("Gazebo stopped before terminal observation")
        if failure:
            raise failure
        if terminal:
            break
    if terminal is None:
        raise RuntimeError("Missing terminal observation")
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    journal=dict(schema="loadwise-takeover-commands/1",run_id=run_id,records=law.records)
    (out/"commands.json.gz").write_bytes(gzip.compress(json.dumps(journal,separators=(",",":")).encode(),compresslevel=6,mtime=0))
    sources=("gazebo_bridge/takeover_trial.py","gazebo_bridge/mission.py","gazebo_bridge/pose_capture.py",
             "sim/run_route.py","sim/parameters.py","sim/profiles.json","sim/gazebo_world.py",
             "src/route_governor.cpp","include/guardianlab/route_control.hpp")
    result=dict(schema="loadwise-takeover-trial/1",run_id=run_id,producer=producer,profile=PROFILE,policy="nominal-to-adaptive",
                step_s=STEP,control_step_s=DT,delay_s=DELAY,settle_s=.5,clock="Gazebo simulation time since departure",
                activation_tick=tick,activation_s=None if tick is None else tick*DT,activation_observed=any(r["policy"]=="adaptive" for r in rows),
                world_sha256=digest(world),commands_sha256=digest(out/"commands.json.gz"),trace_sha256=digest(out/"trace.csv"),
                plan_sha256=digest(PLAN),host_controller_sha256=controller_sha256,commands=len(law.records),
                source_sha256={name:source_sha256(ROOT/name) for name in sources},source_digest_format="SHA-256 of LF-normalized source text",
                source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                host=platform.system()+" "+platform.machine(),python=platform.python_version(),engine="Gazebo Sim 8 / DART",
                outcome=terminal,terminal_s=rows[-1]["time_s"],terminal=rows[-1],parameters=p,
                min_margin_m=min(r["margin_m"] for r in rows),max_tilt_deg=max(max(abs(r["roll_deg"]),abs(r["pitch_deg"])) for r in rows),
                max_wheel_gap_m=max(r["max_wheel_gap_m"] for r in rows),
                reasons=dict(Counter(r["reason"] for r in rows)))
    if capture is not None:
        result["poses"]=capture.save(out,result)
    write_json(out/"mission.json",result)
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tick",required=True,help="First adaptive control tick, 0-140, or never")
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--binary",type=Path,default=BINARY)
    ap.add_argument("--compact",action="store_true",help="Record all control data and terminal observations, omit full pose series")
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    with subprocess.Popen([str(a.binary.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1) as proc:
        def exchange(request):
            proc.stdin.write(request+"\n")
            proc.stdin.flush()
            return proc.stdout.readline()
        result=run_trial(a.out,None if a.tick=="never" else int(a.tick),exchange,producer="host-cpp-lockstep",
                         keep_poses=not a.compact,controller_sha256=digest(a.binary))
        proc.stdin.close()
    if proc.returncode:
        raise RuntimeError("Host decision producer exited with "+str(proc.returncode))
    print(result["activation_tick"],result["outcome"],result["terminal_s"])


if __name__=="__main__":
    main()
