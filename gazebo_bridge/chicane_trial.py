"""Drive the raised-load rover through a fixed left/right obstacle sequence."""
import argparse
from collections import deque
import csv
import json
import math
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.crossing_trial import collision_names
from gazebo_bridge.forklift_trial import CommandLog, Rover, clamp, compressed_json, digest, gz, pose_vector, write_json
from scripts.provenance import source_sha256
from sim.chicane_world import PLAN,clearance,path_y,world
from sim.parameters import SPEC,parameters
from sim.run_route import BINARY,govern_curvature


def speed_request(law,p,speed,nominal,remaining,curve,delay):
    cx,cy,h=p["com_m"]
    vals=(speed,nominal,remaining,0.,curve,p["mass_kg"],cx,cy,h,*p["support_half_m"],
          p["friction_mu"],p["drive_force_n"],p["brake_force_n"],delay,h)
    law.write("LWROUTE1 adaptive "+" ".join(format(v,".15g") for v in vals)+"\n")
    fields=law.readline().split()
    if len(fields)!=5 or fields[3]=="INVALID":
        raise ValueError("Invalid C++ speed decision")
    return float(fields[0]),float(fields[1]),float(fields[2]),fields[3],bool(int(fields[4]))


def run_trial(out,case,step,exchange,producer,run_id,controller_sha256):
    out=Path(out)
    if not out.is_dir() or any((out/name).exists() for name in ("mission.json","trace.csv","world.sdf","poses.json.gz","commands.json.gz","contacts.json")):
        raise ValueError("Expected an existing new output directory")
    plan=json.loads(PLAN.read_bytes())
    variant=plan["cases"][case]
    cfg=plan["control"]
    a=plan["acceptance"]
    dt=cfg["sample_s"]
    if step not in (.001,.002):raise ValueError("Unsupported physics step")
    p=parameters(plan["profile"])
    hx,hy=[v+SPEC["wheel_radius_m"] for v in p["support_half_m"]]
    obstacles=plan["obstacles"] if variant["obstacles"] else []
    sdf=out/"world.sdf"
    sdf.write_bytes(world(case,step))
    contact=ContactRecorder()
    fixture=gz.TestFixture(str(sdf.resolve()))
    robot=None
    law=CommandLog(exchange)
    rows=[]
    frames=[]
    gates=[]
    events={key+"_s":None for key in ("release","gate_a","gate_b","return","contact","docked")}
    prev=None
    prev_sample=None
    gap_min=None
    interval_gap=None
    road_min=math.inf
    roll_peak=pitch_peak=0.
    pending=deque([(0.,0.,0.,"SETTLE","SETTLE",False)]*round(cfg["command_delay_s"]/dt))
    stalled=deque(maxlen=round(cfg["stalled_window_s"]/dt)+1)
    dock_count=0
    target=curve=force=0.
    steering=speed_reason="SETTLE"
    infeasible=False
    done=error=None

    def update(info,ecm):
        nonlocal robot,prev,prev_sample,gap_min,interval_gap,road_min,roll_peak,pitch_peak,done,error
        nonlocal dock_count,target,curve,force,steering,speed_reason,infeasible
        if done or error:return
        try:
            n=int(info.iterations)-1
            t=n*step
            if robot is None:
                robot=Rover(ecm)
                scene=gz.World(gz.world_entity(ecm))
                contact.entities=collision_names(ecm,scene,sdf)
            pose=robot.base.world_pose(ecm)
            x,y,z=pose.pos().x(),pose.pos().y(),pose.pos().z()
            yaw=pose.rot().yaw()
            roll,pitch=map(math.degrees,(pose.rot().roll(),pose.rot().pitch()))
            roll_peak=max(roll_peak,abs(roll));pitch_peak=max(pitch_peak,abs(pitch))
            co,si=math.cos(yaw),math.sin(yaw)
            road_gap=min(plan["road"]["left_edge_m"]-y,y-plan["road"]["right_edge_m"])-(abs(si)*hx+abs(co)*hy)
            road_min=min(road_min,road_gap)
            near=min((clearance(x,y,yaw,hx,hy,b) for b in obstacles),default=None)
            if near is not None:
                swept=near
                if prev:
                    px,py,pa,pg=prev
                    dtheta=abs(math.remainder(yaw-pa,2*math.pi))
                    swept=min(pg,near)-math.hypot(x-px,y-py)-math.hypot(hx,hy)*dtheta
                gap_min=swept if gap_min is None else min(gap_min,swept)
                interval_gap=swept if interval_gap is None else min(interval_gap,swept)
                prev=(x,y,yaw,near)
            if n>0 and n%round(dt/step)==0:
                measured=[pose_vector(k,ecm) for k in [robot.base,*(w[3] for w in robot.wheels)]]
                frames.append(dict(time_s=t,poses=measured))
                velocity=robot.base.world_linear_velocity(ecm)
                speed=math.hypot(velocity.x(),velocity.y())
                forward=velocity.x()*co+velocity.y()*si
                if variant["request_x_m"] is not None and x >= variant["request_x_m"] and events["release_s"] is None:
                    events["release_s"]=t
                knots=plan["path_xy_m"]
                look=cfg["lookahead_m"]
                goal_y=path_y(x+look,knots) if events["release_s"] is not None else 0.
                request=clamp(2*(-si*look+co*(goal_y-y))/(look**2+(goal_y-y)**2),-cfg["max_request_1pm"],cfg["max_request_1pm"])
                nominal=0. if t<cfg["settle_s"] else clamp((a["dock_x_m"]-x)/cfg["speed_stop_time_s"],0.,cfg["nominal_mps"])
                law.tick=len(rows)
                desired,drive,brake,reason,bad=speed_request(law,p,speed,nominal,cfg["governor_stop_line_x_m"]-x,
                                                              request,cfg["command_delay_s"]+dt)
                accel=clamp((desired-forward)/.18,-brake,drive)
                cmd_curve,steer_reason=govern_curvature(law,"adaptive",p,speed,request,accel,force/p["mass_kg"])
                pending.append((desired,cmd_curve,accel*p["mass_kg"],reason,steer_reason,bad))
                target,curve,force,speed_reason,steering,infeasible=pending.popleft()
                for gate in plan["gates"]:
                    name=gate["name"]
                    if prev_sample and prev_sample[0]<gate["x_m"]<=x and events[name+"_s"] is None:
                        fx=(gate["x_m"]-prev_sample[0])/(x-prev_sample[0])
                        gy=prev_sample[1]+fx*(y-prev_sample[1])
                        at=prev_sample[2]+fx*(t-prev_sample[2])
                        events[name+"_s"]=at
                        gates.append(dict(name=name,time_s=at,y_m=gy,passed=gate["min_y_m"]<=gy<=gate["max_y_m"]))
                prev_sample=(x,y,t)
                dock=(abs(x-a["dock_x_m"])<=a["dock_x_tolerance_m"] and abs(y)<=a["dock_y_tolerance_m"] and
                      abs(math.degrees(yaw))<=a["dock_yaw_tolerance_deg"] and speed<=a["dock_speed_mps"])
                dock_count=dock_count+1 if dock else 0
                rows.append(dict(time_s=t,x_m=x,y_m=y,z_m=z,yaw_rad=yaw,roll_deg=roll,pitch_deg=pitch,
                                 speed_mps=speed,nominal_mps=nominal,target_mps=target,request_curvature_1pm=request,
                                 curvature_1pm=curve,force_n=force,clearance_m=interval_gap,road_margin_m=road_gap,
                                 steer_reason=steering,speed_reason=speed_reason,infeasible=infeasible))
                interval_gap=None
                stalled.append(x)
                if dock_count>=math.ceil(a["dock_dwell_s"]/dt)+1:
                    done="docked";events["docked_s"]=t
                elif max(abs(roll),abs(pitch))>=60:
                    done="rollover"
                elif len(stalled)==stalled.maxlen and t>2.5 and nominal>.5 and speed<.10 and max(stalled)-min(stalled)<.035:
                    done="stalled"
                elif t>=cfg["horizon_s"]:
                    done="timeout"
            robot.apply(ecm,curve,force,*p["support_half_m"])
        except Exception as e:
            error=e

    fixture.on_pre_update(update)
    fixture.finalize()
    server=fixture.server()
    for _ in range(math.ceil(cfg["horizon_s"]/.1)+2):
        if not server.run(True,round(.1/step),False):raise RuntimeError("Gazebo stepping failed")
        if error:raise error
        if done:break
    if not rows or not done:raise RuntimeError("No terminal trajectory")
    packets=contact.finish(out)
    contact_pairs=[]
    for event in packets["contacts"]:
        names=[packets["entities"].get(str(event[k]["id"]),event[k]["name"]) for k in ("collision1","collision2")]
        if any(n.startswith("rover::") for n in names) and any(n.startswith(("block_a::","block_b::")) for n in names):
            key=" | ".join(sorted(names))
            if key not in contact_pairs:contact_pairs.append(key)
            events["contact_s"]=min(events["contact_s"],event["sim_s"]) if events["contact_s"] is not None else event["sim_s"]
    with (out/"trace.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader();writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-chicane-poses/1",run_id=run_id,frame="world",units="m",
        pose_components=["x","y","z","qx","qy","qz","qw"],link_order=["base","wheel_fl","wheel_fr","wheel_rl","wheel_rr"],frames=frames))
    compressed_json(out/"commands.json.gz",dict(run_id=run_id,records=law.records))
    checks=dict(docked=done=="docked",gates=all(any(g["name"]==k and g["passed"] for g in gates) for k in variant["required_gates"]),
                upright=max(roll_peak,pitch_peak)<=a["max_abs_roll_pitch_deg"],in_road=road_min>=a["min_road_margin_m"],
                sweep=gap_min is None or gap_min>a["min_swept_gap_m"],no_contact=not contact_pairs)
    sources=("gazebo_bridge/chicane_trial.py","sim/chicane_world.py","sim/gazebo_world.py","sim/profiles.json","sim/parameters.py",
             "sim/run_route.py","gazebo_bridge/mission.py","gazebo_bridge/crossing_contacts.py","gazebo_bridge/crossing_trial.py",
             "gazebo_bridge/takeover_trial.py","gazebo_bridge/forklift_trial.py","src/route_governor.cpp","include/guardianlab/route_control.hpp")
    summary=dict(schema="loadwise-chicane-mission/1",case=case,run_id=run_id,producer=producer,engine="Gazebo Sim 8 / DART",
       python=platform.python_version(),controller_sha256=controller_sha256,profile=plan["profile"],parameters=p,clock="Gazebo simulated seconds",
       step_s=step,control_step_s=dt,outcome=("contact" if contact_pairs else done),terminal_cause=done,passed=all(checks.values()),
       gate_hits=gates,events=events,checks=checks,min_clearance_m=gap_min,min_road_margin_m=road_min,peak_roll_deg=roll_peak,
       peak_pitch_deg=pitch_peak,contact_pairs=contact_pairs,contact_packet_count=packets["message_count"],terminal=rows[-1],
       samples=len(rows),plan_sha256=digest(PLAN),source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
       source_sha256_lf={s:source_sha256(ROOT/s) for s in sources},artifact_sha256={k:digest(out/k) for k in
          ("world.sdf","trace.csv","poses.json.gz","commands.json.gz","contacts.json","contact-packets.json.gz")})
    write_json(out/"mission.json",summary)
    return summary


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("early","late","empty","hold"),required=True)
    cli.add_argument("--step",type=float,choices=(.001,.002),default=.002)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--binary",type=Path,default=BINARY)
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with subprocess.Popen([str(args.binary.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1) as proc:
        def exchange(line):
            proc.stdin.write(line+"\n");proc.stdin.flush()
            return proc.stdout.readline()
        run=run_trial(args.out,args.case,args.step,exchange,"host-cpp-lockstep","chicane-"+secrets.token_hex(8),digest(args.binary))
        proc.stdin.close()
    if proc.returncode:sys.exit(proc.returncode)
    print(json.dumps({k:run[k] for k in ("case","step_s","outcome","passed","events","checks")}))
