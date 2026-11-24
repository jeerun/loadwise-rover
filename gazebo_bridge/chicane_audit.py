"""Audit archived chicane trajectories, delayed commands and original gz-msgs contacts."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from scripts.recorded_source import source_matches
from sim.chicane_world import PLAN,world

BASE=PLAN.parent


def verify(ok,msg):
    if not ok:raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def inflated(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def gap(x,y,yaw,obs,hx,hy):
    c,s=math.cos(yaw),math.sin(yaw)
    corners=[(x+c*u-s*v,y+s*u+c*v) for u in (-hx,hx) for v in (-hy,hy)]
    cx,cy,_=obs["center_m"]
    sx,sy,_=obs["size_m"]
    box=[(cx+i*sx/2,cy+j*sy/2) for i in (-1,1) for j in (-1,1)]
    d=[]
    for a,b in [(1,0),(0,1),(c,s),(-s,c)]:
        car=[a*i+b*j for i,j in corners]
        barrier=[a*i+b*j for i,j in box]
        d.append(max(min(car)-max(barrier),min(barrier)-max(car)))
    return max(d)


def run(folder):
    mission=read(folder/"mission.json")
    plan=read(PLAN)
    case=mission["case"]
    spec=plan["cases"][case]
    step=mission["step_s"]
    a=plan["acceptance"]
    verify(mission["plan_sha256"]==sha(PLAN) and mission["profile"]==plan["profile"],"Plan/profile mismatch")
    for name,digest in mission["artifact_sha256"].items():
        verify(sha(folder/name)==digest,"Changed artifact: "+name)
    for path,digest in mission["source_sha256_lf"].items():
        verify(source_matches(ROOT/path,digest),"Changed contributing source: "+path)
    verify(world(case,step)==(folder/"world.sdf").read_bytes(),"World no longer reproducible")
    scene=ET.parse(folder/"world.sdf").find("world")
    solids=plan["obstacles"] if spec["obstacles"] else []
    for obs in solids:
        obj=scene.find("model[@name='%s']"%obs["name"])
        verify(obj.findtext("static")=="true" and list(map(float,obj.findtext("link/collision/geometry/box/size").split()))==obs["size_m"]
               and list(map(float,obj.findtext("link/collision/pose").split()))[:3]==obs["center_m"],"Obstacle geometry")
    verify(len([q for q in scene.findall("model") if q.get("name").startswith("block_")])==len(solids),"Count of solids")
    with (folder/"trace.csv").open(newline="",encoding="utf-8") as f:rows=list(csv.DictReader(f))
    poses=inflated(folder/"poses.json.gz")
    commands=inflated(folder/"commands.json.gz")
    verify(poses["run_id"]==commands["run_id"]==mission["run_id"] and len(rows)==mission["samples"]==len(poses["frames"])
           and len(commands["records"])==2*len(rows),"Data correlation")
    dt=plan["control"]["sample_s"]
    delayed=round(plan["control"]["command_delay_s"]/dt)
    gates=[]
    prev=None
    endpoint_min=math.inf
    coarse_sweep=math.inf
    dock_count=0
    release_s=None
    for i,(frame,row) in enumerate(zip(poses["frames"],rows,strict=True)):
        t=float(row["time_s"])
        x,y,z,qx,qy,qz,qw=frame["poses"][0]
        yaw=math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))
        close=lambda value,truth: math.isclose(value,truth,rel_tol=2e-9,abs_tol=1e-7)
        verify(close(t,(i+1)*dt) and close(t,frame["time_s"]) and all(close(v,float(row[k])) for v,k in
               [(x,"x_m"),(y,"y_m"),(z,"z_m"),(yaw,"yaw_rad")]),"Measured base pose and timing")
        speed,steer=commands["records"][2*i:2*i+2]
        verify(speed["tick"]==steer["tick"]==i and speed["request"].startswith("LWROUTE1 adaptive ")
               and steer["request"].startswith("LWSTEER1 adaptive "),"Independent speed/steer requests")
        past=commands["records"][2*(i-delayed):2*(i-delayed)+2] if i>=delayed else None
        target=float(past[0]["reply"].split()[0]) if past else 0.
        curv=float(past[1]["reply"].split()[0]) if past else 0.
        verify(close(target,float(row["target_mps"])) and close(curv,float(row["curvature_1pm"])),"Applied delayed command")
        if spec["request_x_m"] is not None and x>=spec["request_x_m"] and release_s is None:
            release_s=t
        sep=min((gap(x,y,yaw,b,.42,.30) for b in solids),default=math.inf)
        endpoint_min=min(endpoint_min,sep)
        if prev:
            px,py,last_yaw,last_sep,last_t=prev
            coarse_sweep=min(coarse_sweep,min(sep,last_sep)-math.hypot(x-px,y-py)
                             -math.hypot(.42,.30)*abs(math.remainder(yaw-last_yaw,2*math.pi)))
            for gate in plan["gates"]:
                if px<gate["x_m"]<=x and gate["name"] not in [h["name"] for h in gates]:
                    frac=(gate["x_m"]-px)/(x-px)
                    lateral=py+(y-py)*frac
                    gates.append(dict(name=gate["name"],time_s=last_t+(t-last_t)*frac,y_m=lateral,
                                      passed=gate["min_y_m"]<=lateral<=gate["max_y_m"]))
        prev=(x,y,yaw,sep,t)
        at_dock=(abs(x-a["dock_x_m"])<=a["dock_x_tolerance_m"] and abs(y)<=a["dock_y_tolerance_m"] and
                 abs(math.degrees(yaw))<=a["dock_yaw_tolerance_deg"] and float(row["speed_mps"])<=a["dock_speed_mps"])
        dock_count=(dock_count+1) if at_dock else 0
    verify(gates==mission["gate_hits"] and release_s==mission["events"]["release_s"],"Station crossing/release")
    packets=inflated(folder/"contact-packets.json.gz")
    journal=read(folder/"contacts.json")
    decoded=[row for item in packets for row in decode(base64.b64decode(item,validate=True))]
    verify(decoded==journal["contacts"] and journal["message_count"]==len(packets),"Contact packet/JSON mismatch")
    pairs=set()
    times=[]
    for r in decoded:
        names=[journal["entities"].get(str(r[key]["id"]),r[key]["name"]) for key in ("collision1","collision2")]
        if any(s.startswith(("block_a::","block_b::")) for s in names) and any(s.startswith("rover::") for s in names):
            pairs.add(" | ".join(sorted(names)));times.append(r["sim_s"])
    verify(sorted(pairs)==sorted(mission["contact_pairs"]) and min(times,default=None)==mission["events"]["contact_s"],"Named contact witnesses")
    interval_min=min((float(r["clearance_m"]) for r in rows if r["clearance_m"]),default=None)
    verify(interval_min==mission["min_clearance_m"],"Recorded minimum sweep")
    if solids:
        verify((coarse_sweep>0)==(interval_min>0) and interval_min<=endpoint_min+1e-6,"Independent coarse sweep sign")
    docked=dock_count>=math.ceil(a["dock_dwell_s"]/dt)+1
    verify(docked==mission["checks"]["docked"],"Terminal dwell")
    passed_gates=all(any(g["name"]==key and g["passed"] for g in gates) for key in spec["required_gates"])
    passed=(docked and passed_gates and not pairs and max(mission["peak_roll_deg"],mission["peak_pitch_deg"])<=a["max_abs_roll_pitch_deg"]
            and mission["min_road_margin_m"]>=a["min_road_margin_m"] and (not solids or coarse_sweep>a["min_swept_gap_m"]))
    verify(passed==mission["passed"],"Outcome classification")
    return dict(run_id=mission["run_id"],case=case,step_s=step,producer=mission["producer"],outcome=mission["outcome"],passed=passed,
                terminal_cause=mission["terminal_cause"],terminal_s=float(rows[-1]["time_s"]),docked_s=mission["events"]["docked_s"],
                gate_hits=gates,release_s=release_s,first_contact_s=min(times,default=None),positive_contact_samples=len(times),
                contact_pairs=sorted(pairs),min_swept_gap_m=interval_min,
                independent_20ms_swept_gap_m=coarse_sweep if solids else None,
                min_road_margin_m=mission["min_road_margin_m"],peak_roll_deg=mission["peak_roll_deg"],
                peak_pitch_deg=mission["peak_pitch_deg"],commands=2*len(rows))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run",type=Path,help="Audit one optional external trial")
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    if args.run:
        print(json.dumps(run(args.run),indent=2))
    else:
        trials={c+"-"+str(ms)+"ms":run(BASE/"data"/(c+"-"+str(ms)+"ms"))
                for c in read(PLAN)["cases"] for ms in (2,1)}
        stable=all(trials[c+"-2ms"]["outcome"]==trials[c+"-1ms"]["outcome"]
                   and trials[c+"-2ms"]["passed"]==trials[c+"-1ms"]["passed"] for c in read(PLAN)["cases"])
        paired={}
        for ms in (2,1):
            folders=[BASE/"data"/(c+"-"+str(ms)+"ms") for c in ("hold","early","late")]
            same_world=len({sha(f/"world.sdf") for f in folders})==1
            histories=[inflated(f/"poses.json.gz")["frames"] for f in folders]
            release=trials["early-"+str(ms)+"ms"]["release_s"]
            before=[f["poses"] for f in histories[0] if f["time_s"]<=release]
            identical=all([f["poses"] for f in h if f["time_s"]<=release]==before for h in histories[1:])
            verify(same_world and identical,"Matched pre-release initial conditions")
            paired[str(ms)+"ms"]=dict(occupied_world_sha256=sha(folders[0]/"world.sdf"),matching_pre_release_frames=len(before))
        report=dict(schema="loadwise-chicane-audit/1",plan_sha256=sha(PLAN),outcomes_agree_across_steps=stable,matched_inputs=paired,runs=trials)
        out=BASE/"audit.json"
        if args.check:
            verify(report==read(out),"Archived chicane audit differs")
        else:
            out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
        print(f"{len(trials)} runs audited; physical outcome and pass/fail match at both steps: {stable}")
