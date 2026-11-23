"""Reconstruct both-face righting outcomes from sampled rigid-body and solver archives."""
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

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from scripts.provenance import source_sha256

BASE=ROOT/"results/scout-righting"
LINKS=["body","left","right","left_lever","right_lever"]


def require(value,message):
    if not value:raise ValueError(message)


def close(a,b,tol=1e-8):require(abs(a-b)<tol,f"Mismatched observations: {a} / {b}")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def vec(s):return list(map(float,s.split()))


def z_axis(p):
    x,y,z,w=p[3:];return (2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y))


def contacts(folder,plan,m,rest,first_recovery):
    c=json.loads((folder/"contacts.json").read_bytes());packets=folder/"contact-packets.json.gz"
    require(c["packets_sha256"]==sha(packets),"Packet digest mismatch")
    raw=json.loads(gzip.decompress(packets.read_bytes()))
    require(len(raw)==c["message_count"],"Missing contact packets")
    floor="floor::surface::slab";times={};outside=0
    for b in raw:
        for v in decode(base64.b64decode(b,validate=True)):
            names=[]
            for k in ("collision1","collision2"):
                indexed=c["entities"][str(v[k]["id"])]
                require(not v[k]["name"] or v[k]["name"]==indexed,"Raw collision name and SDF entity index disagree")
                names.append(indexed)
            require(floor in names and v["points"]>0,"Unexpected floor sensor contact")
            name=next(s for s in names if s!=floor);t=v["sim_s"]
            if t>plan["horizon_s"]+1e-9:outside+=1;continue
            times.setdefault(name,[]).append(t)
    def support(start,end):
        names={"left_tire":"left::tire","right_tire":"right::tire","shell":"body::shell","left_pad":"left_lever::pad",
               "right_pad":"right_lever::pad","left_beam":"left_lever::beam","right_beam":"right_lever::beam"}
        counts={k:sum(start-1e-9<=t<=end+1e-9 for t in times.get("balance_scout::"+v,[])) for k,v in names.items()}
        ticks=set(range(round(start/m["step_s"]),round(end/m["step_s"])+1))
        counts["both_tires_all_solver_ticks"]=all(ticks<={round(t/m["step_s"]) for t in times.get("balance_scout::"+names[k],[])} for k in ("left_tire","right_tire"))
        return counts
    final=support(plan["horizon_s"]-plan["gate"]["hold_s"],plan["horizon_s"])
    rest_support=support(rest-plan["gate"]["rest_dwell_s"],rest)
    swing=support(rest,first_recovery if first_recovery is not None else plan["horizon_s"])
    first_hold=None if first_recovery is None else support(first_recovery-plan["gate"]["hold_s"],first_recovery)
    def tires_only(x):return x and x["both_tires_all_solver_ticks"] and all(x[k]==0 for k in ("left_pad","right_pad","left_beam","right_beam","shell"))
    return {"final_hold_counts":final,"first_hold_counts":first_hold,"rest_shell_samples":rest_support["shell"],
            "post_rest_left_pad_samples":swing["left_pad"],"post_rest_right_pad_samples":swing["right_pad"],
            "final_tires_only":bool(tires_only(final)),"first_hold_tires_only":bool(tires_only(first_hold)),
            "post_horizon_solver_records_excluded":outside}


def evaluate(folder,plan):
    m=json.loads((folder/"mission.json").read_bytes());gate=plan["gate"];servo=plan["servo"]
    require(m["plan_sha256"]==sha(BASE/"plan.json"),"Plan changed")
    for n,d in m["artifact_sha256"].items():require(sha(folder/n)==d,f"{folder.name}: bad artifact {n}")
    for n,d in m["source_sha256_lf"].items():require(source_sha256(ROOT/n)==d,f"Producer changed: {n}")
    model=ET.parse(folder/"world.sdf").find("world/model[@name='balance_scout']")
    require([i.get("name") for i in model.findall("link")]==LINKS,"Unexpected support model")
    require({(j.get("type"),j.findtext("parent"),j.findtext("child")) for j in model.findall("joint")}==
            {("revolute","body",n) for n in LINKS[1:]},"Unexpected motion constraint")
    body=model.find("link[@name='body']");shell=body.find("collision[@name='shell']")
    center=vec(shell.findtext("pose"))[:3];dim=vec(shell.findtext("geometry/box/size"))
    rad=float(model.findtext("link[@name='left']/collision/geometry/sphere/radius"))
    wheel_limit=float(model.findtext("joint[@name='left_drive']/axis/limit/effort"))
    side=1 if m["direction"]=="front" else -1
    close(vec(model.findtext("pose"))[4],math.radians(side*plan["initial_pitch_deg"]))
    tips=[]
    for n in LINKS[3:]:
        p=model.find(f"link[@name='{n}']/collision[@name='pad']");tips.append((vec(p.findtext("pose"))[:3],float(p.findtext("geometry/sphere/radius"))))
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        data=[{k:float(v) if k!="phase" else v for k,v in row.items()} for row in csv.DictReader(f)]
    pose_data=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    require(pose_data["links"]==LINKS and len(pose_data["frames"])==len(data)==m["samples"]==round(plan["horizon_s"]/plan["control_s"]),"Unaligned sample streams")
    rest_start=rest=hold_start=first_hold=None;final_hold=[];past=[];max_arm=max_wheel=0.
    for i,(fr,r) in enumerate(zip(pose_data["frames"],data)):
        t=fr["time_s"];close(t,r["time_s"]);close(t,(i+1)*plan["control_s"])
        b,wl,wr,al,ar=fr["poses"]
        up=z_axis(b);pitch=math.degrees(math.atan2(-up[0],up[2]))
        close(r["pitch_deg"],pitch);close((wl[0]+wr[0])/2,r["x_m"])
        bottom=b[2]+sum(x*y for x,y in zip(up,center))-sum(abs(x)*y/2 for x,y in zip(up,dim))
        pads=[p[2]+sum(z*q for z,q in zip(z_axis(p),p_local))-radius for p,(p_local,radius) in zip((al,ar),tips)]
        wheel_gap=max(abs(p[2]-rad) for p in (wl,wr))
        close(bottom,r["shell_gap_m"]);close(min(pads),r["pad_gap_m"]);close(wheel_gap,r["wheel_gap_m"])
        # Relative lever angles can be reconstructed without using encoder readings for the gate.
        # Project each lever +Z axis into world XZ; mirror pitch does not change the joint signs.
        def forward_pitch(p):
            x,y,z,w=p[3:];return math.atan2(2*(x*z+w*y),1-2*(x*x+y*y))
        lever_angles=[]
        for k,arm in zip(("left_arm_rad","right_arm_rad"),(al,ar)):
            relative=forward_pitch(arm)-forward_pitch(b)
            relative=math.atan2(math.sin(relative),math.cos(relative));lever_angles.append(relative)
            close(relative,r[k],.002)
        amp=max(abs(r["left_arm_nm"]),abs(r["right_arm_nm"]));wheel=abs(r["each_wheel_nm"])
        max_arm=max(max_arm,amp);max_wheel=max(max_wheel,wheel)
        require(amp<=servo["limit_nm"]+1e-10 and wheel<=wheel_limit+1e-10,"Actuator limit exceeded")
        if m["mode"]=="off":close(r["target_arm_rad"],0)
        resting=side*pitch>=gate["fallen_deg"] and abs(r["omega_y_radps"])<=gate["rest_rate_radps"] and bottom<=gate["rest_gap_m"]
        if rest is None:
            if resting:
                if rest_start is None:rest_start=t
                if t>=gate["earliest_s"] and t-rest_start>=gate["rest_dwell_s"]-1e-9:rest=t
            else:rest_start=None
            if rest is None:
                close(r["target_arm_rad"],0);close(wheel,0);past.append([r["pitch_deg"],r["x_m"]])
        upright=abs(pitch)<=gate["upright_deg"] and abs(r["speed_mps"])<=gate["stop_mps"] and max(map(abs,lever_angles))<=gate["folded_rad"] and bottom>=gate["body_clearance_m"] and min(pads)>=gate["pad_clearance_m"] and wheel_gap<=gate["tire_gap_abs_m"]
        if rest is not None and upright:
            if hold_start is None:hold_start=t
            if t-hold_start>=gate["hold_s"]-1e-9 and first_hold is None:first_hold=t
        else:hold_start=None
        if t>=plan["horizon_s"]-gate["hold_s"]-1e-9:final_hold.append((upright,pitch,min(pads),bottom,r["speed_mps"]))
    require(rest is not None and len(final_hold)>=51,"Incomplete physical fall or final hold")
    close(rest,m["events"]["settled_s"])
    if first_hold is None:require(m["events"]["recovered_s"] is None,"Unwitnessed recovery claim")
    else:close(first_hold,m["events"]["recovered_s"])
    solver=contacts(folder,plan,m,rest,first_hold)
    require(solver["rest_shell_samples"]>0,"No named broad-face shell/floor contact while settled")
    success=first_hold is not None and all(v[0] for v in final_hold) and solver["final_tires_only"] and solver["first_hold_tires_only"]
    require(success==(m["outcome"]=="recovered"),"Raw physical classification differs from mission")
    if success:require(min(solver["post_rest_left_pad_samples"],solver["post_rest_right_pad_samples"])>0,"No independent witness of both pads pushing")
    return {"outcome":"recovered" if success else "unrecovered","mode":m["mode"],"direction":m["direction"],"step_s":m["step_s"],"settled_s":rest,
       "first_wheel_only_hold_s":first_hold,"recovery_after_settled_s":None if first_hold is None else first_hold-rest,
       "final_pitch_deg":data[-1]["pitch_deg"],"final_max_abs_pitch_deg":max(abs(v[1]) for v in final_hold),"final_min_pad_gap_m":min(v[2] for v in final_hold),
       "final_min_shell_gap_m":min(v[3] for v in final_hold),"final_max_abs_speed_mps":max(abs(v[4]) for v in final_hold),
       "peak_arm_torque_nm":max_arm,"peak_wheel_torque_each_nm":max_wheel,"actual_pre_release_trace_sha256":hashlib.sha256(json.dumps(past).encode()).hexdigest(),
       "world_sha256":sha(folder/"world.sdf"),"contacts":solver}


def main():
    par=argparse.ArgumentParser(description=__doc__);par.add_argument("--write",action="store_true");opt=par.parse_args()
    p=json.loads((BASE/"plan.json").read_bytes());runs={}
    for direction in ("front","back"):
        for ms in (2,1):
            pair=[]
            for mode in ("active","off"):
                name=f"{mode}-{direction}-{ms}ms";runs[name]=evaluate(BASE/name,p);pair.append(runs[name])
            require(pair[0]["world_sha256"]==pair[1]["world_sha256"] and pair[0]["actual_pre_release_trace_sha256"]==pair[1]["actual_pre_release_trace_sha256"],"Paired physical initialization differs")
    report={"schema":"loadwise-self-righting-audit/1","runs":runs,"final_window_s":[p["horizon_s"]-p["gate"]["hold_s"],p["horizon_s"]]}
    dest=BASE/"audit.json"
    if opt.write:dest.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    else:
        ref=json.loads(dest.read_bytes())
        def equivalent(a,b):
            if isinstance(a,dict):return a.keys()==b.keys() and all(equivalent(a[k],b[k]) for k in a)
            if isinstance(a,list):return len(a)==len(b) and all(equivalent(x,y) for x,y in zip(a,b))
            if type(a) is float:return type(b) in (int,float) and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-9)
            return a==b
        require(equivalent(report,ref),"Archive audit differs")
    for name,r in runs.items():print(name,r["outcome"],"first independent hold",r["first_wheel_only_hold_s"])


if __name__=="__main__":main()
