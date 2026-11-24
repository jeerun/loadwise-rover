"""Audit the two-hand hold from raw world poses, commanded efforts and simultaneous contact packets."""
import argparse
import base64
from bisect import bisect_right
from collections import defaultdict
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
from scripts.evidence_compare import check_record
from scripts.recorded_source import source_matches
from sim.scout_hands import BASE, ORDER, PLAN
from sim.scout_hand_tips import PLAN as TIPS_PLAN


def require(ok,msg):
    if not ok:raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def z_bounds(p,size,center_z=0):
    _,_,z,i,j,k,w=p
    up=(2*(i*k-j*w),2*(j*k+i*w),1-2*(i*i+j*j))
    ext=sum(abs(n)*dim/2 for n,dim in zip(up,size));mid=z+up[2]*center_z
    return mid-ext,mid+ext


def dimensions(model,link,coll):
    return list(map(float,model.findtext(f"link[@name='{link}']/collision[@name='{coll}']/geometry/box/size").split()))


def audit(folder,study=PLAN):
    plan=json.loads(study.read_bytes());base=json.loads(BASE.read_bytes());a=plan["acceptance"]
    mission=json.loads((folder/"mission.json").read_bytes())
    require(mission["plan_sha256"]==sha(study) and mission["base_plan_sha256"]==sha(BASE),"plan binding")
    for n,h in mission["artifact_sha256"].items():require(sha(folder/n)==h,"artifact "+n)
    for n,h in mission["source_sha256_lf"].items():
        matches=source_matches(ROOT/n,h)
        if not matches and n=="gazebo_bridge/hands_trial.py" and study==PLAN:
            matches=source_matches(PLAN.parent/"sources/hands_trial-v1.py",h)
        require(matches,"source "+n)
    world=ET.parse(folder/"world.sdf").find("world");rover=world.find("model[@name='balance_scout']")
    specimen=world.find("model[@name='specimen']");fixture=world.find("model[@name='test_fixture']")
    require(len(specimen.findall("link"))==1 and not specimen.findall("joint") and not specimen.findtext("static"),"free specimen")
    joints={j.get("name"):j for j in rover.findall("joint")}
    require(all(j.findtext("parent")!="world" and j.findtext("child")!="world" for j in joints.values()),"unrestrained scout")
    require(all(joints[f"{k}_drive"].get("type")=="revolute" for k in ("left","right")),"two wheel axle")
    for tag in ("l","r"):
        require(joints["extend_"+tag].findtext("child")=="forearm_"+tag and joints["close_"+tag].findtext("child")=="pad_"+tag,"distinct arm and pad")
        if study==TIPS_PLAN:
            pad=rover.find(f"link[@name='pad_{tag}']")
            require(pad.find("collision[@name='ledge']") is not None and
                    abs(float(pad.findtext("inertial/mass"))-plan["hands"]["pad_mass_each_kg"])<1e-12,"equal-mass support lip")
    mass=float(specimen.findtext("link/inertial/mass"))
    require(mass==plan["specimen"]["mass_kg"],"sample mass")
    body_size=dimensions(rover,"body","shell");obj_size=dimensions(specimen,"sample","loose");plate_size=dimensions(fixture,"shelf","support")
    require(plate_size==plan["shelf"]["size_m"] and obj_size==plan["specimen"]["size_m"],"registered support dimensions")
    with gzip.open(folder/"poses.json.gz") as f:archive=json.load(f)
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        rows=[{k:float(v) if k!="phase" else v for k,v in row.items()} for row in csv.DictReader(f)]
    require(tuple(archive["link_order"])==ORDER and archive["run_id"]==mission["run_id"],"pose identity")
    with gzip.open(folder/"contact-packets.json.gz") as f:packets=json.load(f)
    raw=[p for packet in packets for p in decode(base64.b64decode(packet,validate=True))]
    journal=json.loads((folder/"contacts.json").read_bytes())
    require(raw==journal["contacts"] and len(packets)==journal["message_count"],"raw named contacts")
    timestamps=defaultdict(set);fixture_pairs=set()
    for e in raw:
        names={journal["entities"].get(str(e[k]["id"]),e[k]["name"]) for k in ("collision1","collision2")}
        if "specimen::sample::loose" not in names:continue
        t=round(e["sim_s"],9)
        for side in ("l","r"):
            if any(n.startswith("balance_scout::pad_"+side+"::") for n in names):timestamps[t].add(side)
        if plan["schedule_s"]["proof_from"]<=t<=plan["schedule_s"]["proof_to"]:fixture_pairs.update(names-{"specimen::sample::loose"})
    dual=sorted(t for t,v in timestamps.items() if len(v)==2)
    periods=plan["schedule_s"]
    floor=math.inf;pitch=0.;proof=[];close_ranges=[[],[]];reaches=[[],[]];world_pos=[]
    limit=base["controller"]["per_wheel_torque_limit_nm"]
    require(len(rows)==len(archive["frames"])==mission["samples"]==round(plan["horizon_s"]/plan["period_s"]),"record lengths")
    for index,(r,f) in enumerate(zip(rows,archive["frames"])):
        t=f["time_s"];ps=f["poses"]
        require(abs(t-r["time_s"])<1e-12 and abs(t-(index+1)*plan["period_s"])<1e-9,"physical clock")
        require(all(abs(sum(q*q for q in p[3:])-1)<1e-7 for p in ps),"pose quaternions")
        body,left,right,al,pl,ar,pr,obj,plate=ps
        require(math.dist(obj[:3],[r[k] for k in ("obj_x_m","obj_y_m","obj_z_m")])<1e-9,"object world pose")
        axle=(left[0]+right[0])/2
        qx,qy,qz,qw=body[3:]
        theta=math.asin(max(-1,min(1,2*(qw*qy-qz*qx))))
        require(abs(math.degrees(theta)-r["pitch_deg"])<1e-8,"measured balance angle")
        # Same stationary-reference wheel feedback used by the free-rolling pendulum.
        torque=max(-limit,min(limit,-sum(k*v for k,v in zip(mission["gains_total_torque"],(axle,r["speed_mps"],theta,r["pitch_rate_radps"])))/2))
        require(abs(torque-r["left_torque_nm"])<1e-10 and abs(torque-r["right_torque_nm"])<1e-10,"wheel feedback")
        pitch=max(pitch,abs(math.degrees(theta)))
        low=z_bounds(body,body_size,base["geometry"]["com_above_axle_m"])[0];floor=min(floor,low)
        require(abs(low-r["shell_floor_gap_m"])<1e-8,"wheel-only support shell clearance")
        for i,tag in enumerate(("l","r")):
            close_ranges[i].append(r["closure_"+tag+"_m"]);reaches[i].append(r["extension_"+tag+"_m"])
            require(abs(r["closure_"+tag+"_force_n"])<=plan["hands"]["closure_limit_n"]+1e-10 and
                    abs(r["extension_"+tag+"_force_n"])<=plan["hands"]["reach_limit_n"]+1e-10,"hand force bound")
        if periods["proof_from"]-1e-8<=t<=periods["proof_to"]+1e-8:
            bottom=z_bounds(obj,obj_size)[0];top=z_bounds(plate,plate_size)[1]
            closest=bisect_right(dual,t+1e-9)
            both=bool(closest and t-dual[closest-1]<=a["max_evidence_age_s"]+1e-9)
            gap=bottom-top;drop=plan["shelf"]["top_z_m"]-top
            separate=math.dist(obj[:3],[(pl[k]+pr[k])/2 for k in range(3)])
            require(abs(gap-r["obj_shelf_gap_m"])<1e-9,"shelf witness")
            proof.append((t,gap,drop,bottom,separate,both))
            world_pos.append(obj[:3])
    count=sum(row[-1] for row in proof);frac=count/len(proof)
    require(len(proof)==101,"complete one-second proof")
    checks=dict(both_pads=frac>=a["min_simultaneous_contact_fraction"],
        only_pad_contacts=bool(fixture_pairs) and all(n.startswith(("balance_scout::pad_l::","balance_scout::pad_r::")) for n in fixture_pairs),
        shelf_lowered=min(p[2] for p in proof)>=a["min_shelf_drop_m"],sample_off_shelf=min(p[1] for p in proof)>=a["min_specimen_shelf_gap_m"],
        sample_off_floor=min(p[3] for p in proof)>=a["min_specimen_floor_gap_m"],
        between_pads=max(p[4] for p in proof)<=a["max_specimen_center_deviation_from_pads_m"],
        body_upright=pitch<=a["max_abs_pitch_deg"] and floor>=a["min_body_floor_clearance_m"])
    return dict(run_id=mission["run_id"],case=mission["case"],step_s=mission["step_s"],held=all(checks.values()),checks=checks,
        sample_mass_kg=mass,proof_samples=len(proof),dual_contact_samples=count,dual_contact_fraction=frac,
        observed_during_proof=sorted(fixture_pairs),min_shelf_drop_m=min(p[2] for p in proof),
        min_sample_to_shelf_gap_m=min(p[1] for p in proof),min_sample_to_floor_m=min(p[3] for p in proof),
        max_sample_to_pad_midpoint_m=max(p[4] for p in proof),max_abs_pitch_deg=pitch,min_body_floor_m=floor,
        pad_close_travel_m=[max(v)-min(v) for v in close_ranges],arm_reach_travel_m=[max(v)-min(v) for v in reaches],
        proof_object_world_displacement_m=math.dist(world_pos[0],world_pos[-1]),first_simultaneous_contact_s=dual[0] if dual else None,
        decoded_messages=len(packets))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true");p.add_argument("--run",type=Path)
    p.add_argument("--tips",choices=("flat","lipped"),default="flat")
    opts=p.parse_args()
    study=PLAN if opts.tips=="flat" else TIPS_PLAN
    if opts.run:print(json.dumps(audit(opts.run,study),indent=2));sys.exit()
    folder=study.parent
    cases={f"{k}-{ms}ms":audit(folder/f"{k}-{ms}ms",study) for k in ("both","open") for ms in (2,1)}
    report=dict(schema="loadwise-two-hand-audit/1",plan_sha256=sha(study),runs=cases)
    output=folder/"audit.json"
    if opts.check:check_record(json.loads(output.read_bytes()),report)
    else:output.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    print({key:v["held"] for key,v in cases.items()})
