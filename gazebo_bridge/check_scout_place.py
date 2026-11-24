"""Rebuild pick, transport and placement evidence from physical link poses and named contacts."""
import argparse
import base64
from bisect import bisect_right
from collections import defaultdict
import csv
import gzip
import json
import itertools
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_scout_hands import dimensions, require, sha, z_bounds
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.scout_wheel_observations import motion_phases
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256
from scripts.recorded_source import source_matches

DEFAULT = ROOT/"results/scout-place"


def read_json(path):
    return json.loads(path.read_bytes())


def contacts(folder):
    journal = read_json(folder/"contacts.json")
    with gzip.open(folder/"contact-packets.json.gz") as f:
        packets = json.load(f)
    require(len(packets)==journal["message_count"],"packet count")
    decoded = [event for packet in packets for event in decode(base64.b64decode(packet,validate=True))]
    require(decoded==journal["contacts"],"contact journal differs from raw solver packets")
    partners=defaultdict(set)
    for event in decoded:
        names={journal["entities"].get(str(event[k]["id"]),event[k]["name"]) for k in ("collision1","collision2")}
        if "specimen::sample::loose" in names and event["points"]:
            partners[round(event["sim_s"],9)].update(names-{"specimen::sample::loose"})
    return partners


def near_fraction(times, selected, age):
    stamps=sorted(times)
    if not selected:
        return 0.
    def witnessed(t):
        k=bisect_right(stamps,t+1e-8)
        return k>0 and t-stamps[k-1]<=age+1e-8
    return sum(witnessed(r["time_s"]) for r in selected)/len(selected)


def rows_inside(rows, start, end):
    chosen=[r for r in rows if start-1e-9<=r["time_s"]<=end+1e-9]
    require(len(chosen)>=2,"empty measurement window")
    return chosen


def free_body_world(file, plan):
    scene=ET.parse(file).getroot().find("world")
    models={k.get("name"):k for k in scene.findall("model")}
    obj=models["specimen"]; scout=models["balance_scout"]
    require(len(obj.findall("link"))==1 and not obj.findall("joint") and obj.findtext("static","false").lower()!="true","specimen must be free")
    require(all(j.findtext("parent")!="world" and j.findtext("child")!="world" for j in scout.findall("joint")),"scout must be free")
    require(all(scout.find(f"joint[@name='{side}_drive']").get("type")=="revolute" for side in ("left","right")),"both drive wheels")
    require(abs(float(obj.findtext("link/inertial/mass"))-read_json(ROOT/plan["base_plans"][1])["specimen"]["mass_kg"])<1e-12,"specimen mass")
    tables=[]
    for name in ("source_table","receiving_table"):
        m=models[name]
        require(m.findtext("static","false").lower()=="true" or any(j.get("type")=="fixed" and j.findtext("parent")=="world" for j in m.findall("joint")),"fixed supports")
        measured=dimensions(m,"surface","support")
        spec=plan["source" if name=="source_table" else "receiver"]
        require(measured==spec["size_m"],"registered support dimensions")
        tables.append(measured)
    return dimensions(obj,"sample","loose"),tables


def base_audit(folder, plan):
    m=read_json(folder/"mission.json")
    for name,h in m["artifact_sha256"].items():
        require(sha(folder/name)==h,folder.name+": modified "+name)
    for name,h in m["source_sha256_lf"].items():
        producer=ROOT/name
        if name=="gazebo_bridge/scout_place_trial.py" and source_sha256(producer)!=h:
            archives={"scout-place":"scout_place_trial-v1.py","scout-place-retreat":"scout_place_trial-v2.py"}
            if folder.parent.name in archives:
                producer=folder.parent/"sources"/archives[folder.parent.name]
        require(source_matches(producer,h),folder.name+": changed source "+name)
    dims,tables=free_body_world(folder/"world.sdf",plan)
    with gzip.open(folder/"poses.json.gz") as f:
        archive=json.load(f)
    with (folder/"trace.csv").open(newline="",encoding="utf-8") as f:
        rows=[{k:float(v) if k!="phase" else v for k,v in row.items()} for row in csv.DictReader(f)]
    frames=archive["frames"];order=archive["link_order"]
    require(archive["run_id"]==m["run_id"] and len(frames)==len(rows)==m["samples"],"trace identity")
    indices=[order.index(k) for k in ("body","left","right","specimen","source","receiver")]
    first_tables=None
    for n,(f,r) in enumerate(zip(frames,rows)):
        require(abs(f["time_s"]-r["time_s"])<1e-9 and abs(r["time_s"]-(n+1)*plan["control_period_s"])<1e-8,"sample clock")
        require(all(all(math.isfinite(v) for v in p) and abs(sum(x*x for x in p[3:])-1)<1e-6 for p in f["poses"]),"finite unit poses")
        body,left,right,obj,source,receiver=(f["poses"][i] for i in indices)
        if first_tables is None:first_tables=(source,receiver)
        require(first_tables==(source,receiver),"supports moved during the trial")
        bottom=z_bounds(obj,dims)[0]
        require(abs(bottom-r["obj_low_m"])<1e-8 and math.dist(obj[:3],[r[k] for k in ("obj_x_m","obj_y_m","obj_z_m")])<1e-8,"measured object pose")
        for pose,table,key in ((source,tables[0],"source_top_m"),(receiver,tables[1],"receiver_top_m")):
            require(abs(z_bounds(pose,table)[1]-r[key])<1e-8,"support top witness")
        require(abs((left[0]+right[0])/2-r["axle_x_m"])<1e-8,"axle displacement")
        i,j,k,w=body[3:]
        pitch=math.degrees(math.asin(max(-1,min(1,2*(w*j-k*i)))))
        require(abs(pitch-r["pitch_deg"])<1e-7,"pitch witness")
    return m,rows,frames,order,contacts(folder)

def bounds(pose, shape):
    center, size = shape
    x,y,z,w = pose[3:]
    rot=((1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)),
         (2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)),
         (2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)))
    axes=[]
    for i,axis in enumerate(rot):
        mid=pose[i]+sum(n*v for n,v in zip(axis,center))
        half=.5*sum(abs(n)*v for n,v in zip(axis,size))
        axes.append((mid-half,mid+half))
    return axes


def gap(a,b):
    return math.sqrt(sum(max(0.,x[0]-y[1],y[0]-x[1])**2 for x,y in zip(a,b)))


def upper_gap(p, shape, q, other):
    """Distance from each box vertex to the opposite solid, an upper bound on surface separation."""
    def axes(v):
        x,y,z,w=v[3:]
        return ((1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w)),
                (2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w)),
                (2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y)))
    def obb(pose, shape):
        center,size=shape
        directions=axes(pose)
        return ([pose[i]+sum(center[k]*directions[k][i] for k in range(3)) for i in range(3)],directions,size)
    best=math.inf
    a,b=obb(p,shape),obb(q,other)
    for (c,axis,size),(d,orient,extent) in ((a,b),(b,a)):
        for signs in itertools.product((-1,1),repeat=3):
            diff=[c[i]-d[i]+sum(signs[k]*size[k]*axis[k][i]*.5 for k in range(3)) for i in range(3)]
            local=[sum(u*v for u,v in zip(row,diff)) for row in orient]
            best=min(best,math.sqrt(sum(max(0.,abs(t)-v*.5)**2 for t,v in zip(local,extent))))
    return best


def audit(folder, plan_file):
    plan=read_json(plan_file)
    m,rows,frames,order,partners=base_audit(folder,plan)
    require(m["plan_sha256"]==sha(plan_file),"plan digest")
    require(m["base_plan_sha256"]==sha(ROOT/plan["base_plans"][0]) and
            m["hands_plan_sha256"]==sha(ROOT/plan["base_plans"][1]),"base study digest")
    a=plan["acceptance"]
    windows={n:rows_inside(rows,*pair) for n,pair in plan["windows_s"].items()}
    age=a["contact_event_max_age_s"]
    from_table="source_table::surface::support";to_table="receiving_table::surface::support"
    def exclusively_pads(names):
        return all(n.startswith(("balance_scout::pad_l::","balance_scout::pad_r::")) for n in names)
    both=[t for t,names in partners.items() if exclusively_pads(names) and
          all(any(n.startswith("balance_scout::pad_"+side+"::") for n in names) for side in ("l","r"))]
    at_source=[t for t,n in partners.items() if n=={from_table}]
    at_receiver=[t for t,n in partners.items() if n=={to_table}]
    initial=windows["initial"];lift=windows["lift_proof"];carry=windows["carry_proof"];placed=windows["placed_proof"]
    def touching(rows,predicate):
        return any(predicate(n) for t,n in partners.items() if rows[0]["time_s"]-1e-9<=t<=rows[-1]["time_s"]+1e-9)
    lift_fraction=near_fraction(both,lift,age)
    carry_fraction=near_fraction(both,carry,age)
    receiver_fraction=near_fraction(at_receiver,placed,age)
    initial_bottom=sum(r["obj_low_m"] for r in initial)/len(initial)
    initial_x=sum(r["obj_x_m"] for r in initial)/len(initial)
    final_points=[tuple(r[k] for k in ("obj_x_m","obj_y_m","obj_z_m")) for r in placed]
    speed=max(math.dist(a,b)/(r2["time_s"]-r1["time_s"]) for a,b,r1,r2 in zip(final_points,final_points[1:],placed,placed[1:]))
    speed=max(speed,max(r["obj_speed_mps"] for r in placed))
    drift=max(math.dist(a,final_points[0]) for a in final_points)
    clearance=min(r["obj_low_m"]-r["source_top_m"] for r in lift)
    rise=min(r["obj_low_m"] for r in lift)-initial_bottom
    static_gap=max(abs(r["obj_low_m"]-r["receiver_top_m"]) for r in placed)
    dx=min(r["obj_x_m"]-initial_x for r in placed)
    model=ET.parse(folder/"world.sdf").getroot().find("world/model[@name='balance_scout']")
    obj_model=ET.parse(folder/"world.sdf").getroot().find("world/model[@name='specimen']")
    object_size=dimensions(obj_model,"sample","loose")
    shapes=[]
    for side in ("pad_l","pad_r"):
        for coll in model.findall(f"link[@name='{side}']/collision"):
            pos=[float(v) for v in coll.findtext("pose","0 0 0 0 0 0").split()]
            require(all(abs(v)<1e-9 for v in pos[3:]),"pad shape needs local rotation")
            size=[float(v) for v in coll.findtext("geometry/box/size").split()]
            shapes.append((order.index(side),(pos[:3],size)))
    withdrawn=upper_witness=math.inf
    body_gap=math.inf
    shell_size=dimensions(model,"body","shell")
    shell_z=float(model.findtext("link[@name='body']/collision[@name='shell']/pose").split()[2])
    wi=plan["windows_s"]["placed_proof"]
    receiver_size=plan["receiver"]["size_m"]
    within_footprint=True
    for f in frames:
        poses=f["poses"]
        body_gap=min(body_gap,z_bounds(poses[order.index("body")],shell_size,shell_z)[0])
        if wi[0]-1e-9<=f["time_s"]<=wi[1]+1e-9:
            item=bounds(poses[order.index("specimen")],((0,0,0),object_size))
            receiver=poses[order.index("receiver")]
            within_footprint &= all(abs(poses[order.index("specimen")][i]-receiver[i])<=receiver_size[i]/2 for i in (0,1))
            for i,shape in shapes:
                lower=gap(item,bounds(poses[i],shape))
                withdrawn=min(withdrawn,lower)
                if lower<a["min_withdrawn_pad_separation_m"]:
                    upper_witness=min(upper_witness,upper_gap(poses[i],shape,poses[order.index("specimen")],((0,0,0),object_size)))
    maximum_pitch=max(abs(r["pitch_deg"]) for r in rows)
    checks=dict(initially_supported=near_fraction(at_source,initial,age)>=a["min_final_receiver_evidence_fraction"],
           lifted=rise>=a["min_upward_sample_motion_m"] and clearance>=a["min_lift_clearance_m"],
           pads_bearing_load=lift_fraction>=a["min_bilateral_evidence_fraction"] and carry_fraction>=a["min_bilateral_evidence_fraction"],
           unsupported_by_tables=not touching(lift,lambda n:not exclusively_pads(n)) and not touching(carry,lambda n:not exclusively_pads(n)),
           traveled=dx>=a["min_transfer_x_m"],
           supported_at_destination=bool(within_footprint and receiver_fraction>=a["min_final_receiver_evidence_fraction"]
                                    and not touching(placed,lambda n:n!={to_table}) and static_gap<=a["max_placed_gap_abs_m"]),
           settled=speed<=a["max_placed_center_speed_mps"] and drift<=a["max_placed_drift_m"],
           withdrawn=withdrawn>=a["min_withdrawn_pad_separation_m"],
           upright=maximum_pitch<=a["max_abs_scout_pitch_deg"] and body_gap>=a["min_shell_floor_gap_m"])
    hp=read_json(ROOT/plan["base_plans"][1])["hands"]
    wp=read_json(ROOT/plan["base_plans"][0])["controller"]
    limits={**{side+"_torque_nm":wp["per_wheel_torque_limit_nm"] for side in ("left","right")},
            **{name+"_"+side+"_force_n":force for side in ("l","r") for name,force in
                (("closure",hp["closure_limit_n"]),("extension",hp["reach_limit_n"]),("lift",plan["carriage"]["max_force_n"]))}}
    for col,limit in limits.items():
        require(all(abs(r[col])<=limit+1e-9 for r in rows),"unbounded effort "+col)
    for r in rows:
        require(all(math.isfinite(v) for k,v in r.items() if k!="phase"),"nonfinite sensor or command")
    for r in windows["lift_motion"]:
        require(abs(r["target_x_m"])<1e-9 and abs(r["target_vx_mps"])<1e-9,"nonstationary lift reference")
    phases=motion_phases(rows,frames,order)
    lift_indices=[i for i,r in enumerate(rows) if plan["windows_s"]["lift_motion"][0]-1e-9<=r["time_s"]<=plan["windows_s"]["lift_motion"][1]+1e-9]
    phases["lift_motion"]=motion_phases([rows[i] for i in lift_indices],[frames[i] for i in lift_indices],order)["lift"]
    return dict(run_id=m["run_id"],placed=all(checks.values()),checks=checks,
        physics_step_s=m["step_s"],rise_m=rise,clearance_m=clearance,transfer_m=dx,
        lift_dual_contact_fraction=lift_fraction,carry_dual_contact_fraction=carry_fraction,
        placed_receiver_contact_fraction=receiver_fraction,peak_placed_speed_mps=speed,
        placed_drift_m=drift,withdrawal_lower_bound_m=withdrawn,below_threshold_witness_upper_m=upper_witness if math.isfinite(upper_witness) else None,
        min_shell_gap_m=body_gap,max_abs_pitch_deg=maximum_pitch,wheel_phases=phases)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study",type=Path,default=DEFAULT)
    p.add_argument("--write",action="store_true")
    p.add_argument("--run",type=Path,help="Inspect a single recorded trial")
    args=p.parse_args()
    plan_file=args.study/"plan.json"
    if args.run:
        print(json.dumps(audit(args.run,plan_file),indent=2))
        return
    runs={}
    for ms in (2,1):
        for policy in ("both","open"):
            name=f"{policy}-{ms}ms"
            runs[name]=audit(args.study/name,plan_file)
    report=dict(schema="loadwise-pick-place-audit/1",plan_sha256=sha(plan_file),runs=runs)
    dest=args.study/"audit.json"
    if args.write:
        dest.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    else:
        check_record(read_json(dest), report)
    print({k:r["placed"] for k,r in runs.items()})


if __name__=="__main__":
    main()
