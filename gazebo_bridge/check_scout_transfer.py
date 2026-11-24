"""Recover passive scout trials from SDF, raw poses, wheel efforts and contact protobufs."""
import argparse
import base64
import csv
import gzip
import hashlib
import itertools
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

STUDY=ROOT/"results/scout-transfer"


def require(ok, reason):
    if not ok:raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vector(el,path):
    return list(map(float,el.findtext(path).split()))


def point(p, offset):
    x,y,z,qx,qy,qz,qw=p
    u,v,w=offset
    a,b,c=2*(qy*w-qz*v),2*(qz*u-qx*w),2*(qx*v-qy*u)
    return (x+u+qw*a+(qy*c-qz*b),y+v+qw*b+(qz*a-qx*c),z+w+qw*c+(qx*b-qy*a))


def corners(p,center,size):
    return [point(p,[c+s*l/2 for c,s,l in zip(center,side,size)]) for side in itertools.product((-1,1),repeat=3)]


def audit(folder,plan):
    m=json.loads((folder/"mission.json").read_bytes())
    for name,hash_value in m["artifact_sha256"].items():
        require(digest(folder/name)==hash_value,name+" hash")
    require(m["plan_sha256"]==digest(STUDY/"plan.json"),"plan hash")
    for name,hash_value in m["source_sha256_lf"].items():
        require(source_matches(ROOT/name,hash_value),name+" source")
    with gzip.open(folder/"poses.json.gz") as f:archive=json.load(f)
    with (folder/"trace.csv").open(newline="",encoding="utf8") as f:
        rows=[{k:v if k=="phase" else float(v) for k,v in row.items()} for row in csv.DictReader(f)]
    require(archive["run_id"]==m["run_id"] and archive["link_order"]==["mother","scout","wheel_l","wheel_r","caster"],"pose identity")
    frames=archive["frames"]
    require(len(rows)==len(frames)==m["samples"],"sample counts")
    world=ET.parse(folder/"world.sdf").find("world")
    parts={el.get("name"):el for el in world.findall("model")}
    carrier,scout=parts["rover"],parts["scout"]
    deck=carrier.find("link[@name='base']/collision[@name='deck']")
    deck_center,deck_size=vector(deck,"pose")[:3],vector(deck,"geometry/box/size")
    cargo=carrier.find("link[@name='base']/collision[@name='cargo']")
    require(abs(vector(cargo,"pose")[2]-.96)<1e-10,"cargo height")
    require(abs(sum(float(el.text) for el in carrier.findall("link/inertial/mass"))-48)<1e-9,"mother mass")
    require([el.get("type") for el in scout.findall("joint")]==["revolute","revolute","ball"],"passive scout supports")
    body=scout.find("link[@name='body']/collision")
    body_dims=vector(body,"geometry/box/size")
    radii=[float(scout.findtext(f"link[@name='{n}']/collision/geometry/sphere/radius")) for n in ("wheel_l","wheel_r","caster")]
    walls=[]
    for name in ("south_wall","north_wall"):
        col=parts[name].find("link/collision")
        cx,cy,cz=vector(col,"pose")[:3]
        wx,wy,wz=vector(col,"geometry/box/size")
        walls.append((cx-wx/2,cx+wx/2,cy-wy/2,cy+wy/2))
    opening=walls[1][2]-walls[0][3]
    require(math.isclose(opening,plan["cases"][m["case"]]["opening_m"],abs_tol=1e-12),"machinery aperture")
    limit=plan["control"]["wheel_torque_limit_nm"]
    tilt=movement=peak_torque=0.
    reserve=under=math.inf
    x_samples=[];packet_contacts=[];dwell=[]
    first=frames[0]["poses"][0]
    for index,(frame,row) in enumerate(zip(frames,rows)):
        t=frame["time_s"];p=frame["poses"]
        car,base,*sup=p
        require(abs(t-row["time_s"])<1e-10 and abs(t-(index+1)*.02)<1e-9,"sample cadence")
        require(all(abs(sum(q*q for q in pose[3:])-1.)<1e-7 for pose in p),"pose quaternion")
        require(math.dist(base[:3],[row[k] for k in ("scout_x_m","scout_y_m","scout_z_m")])<1e-10,"chassis pose binding")
        x_samples.append(base[0])
        if index:require(abs(x_samples[-1]-x_samples[-2])<.012,"discontinuous world trajectory")
        movement=max(movement,math.dist(car[:2],first[:2]))
        tilt=max(tilt,abs(row["scout_pitch_deg"]),abs(row["scout_roll_deg"]))
        peak_torque=max(peak_torque,abs(row["left_torque_nm"]),abs(row["right_torque_nm"]))
        points=corners(base,[0,0,0],body_dims)
        for sp,r in zip(sup,radii):
            points.extend([tuple(sp[j]+(r*sign if j==axis else 0) for j in range(3))
                           for axis in range(3) for sign in (-1,1)])
        xs,ys,zs=zip(*points)
        if max(xs)>=walls[1][0] and min(xs)<=walls[1][1]:
            reserve=min(reserve,walls[1][2]-max(ys),min(ys)-walls[0][3])
        if max(xs)<=.32 and min(xs)>=-.32:
            under=min(under,min(v[2] for v in corners(car,deck_center,deck_size))-max(zs))
        if abs(base[0]-2.50)<=.030 and abs(base[1])<=.035 and abs(row["scout_yaw_rad"])<=math.radians(8) and row["speed_mps"]<=.030:
            dwell.append(t)
    require(peak_torque<=limit+1e-10,"wheel torque bound")
    require(movement<=plan["acceptance"]["max_mother_translation_m"] and under>.03,"under-deck separation")
    journal=json.loads((folder/"contacts.json").read_bytes())
    with gzip.open(folder/"contact-packets.json.gz") as f:packets=json.load(f)
    require(len(packets)==journal["message_count"],"contact stream count")
    raw=[e for packet in packets for e in decode(base64.b64decode(packet,validate=True))]
    require(raw==journal["contacts"],"contact packet decoding")
    for e in raw:
        pair=sorted(journal["entities"].get(str(e[side]["id"]),e[side]["name"]) for side in ("collision1","collision2"))
        if any(v.startswith("scout::") for v in pair) and any(v.startswith(("north_wall::","south_wall::","rover::")) for v in pair):
            packet_contacts.append((e["sim_s"]," | ".join(pair)))
    contacts=sorted(set(k for _,k in packet_contacts))
    require(contacts==m["contact_pairs"] and len(packet_contacts)==m["named_contacts"],"named positive contacts")
    first_event=min((t for t,k in packet_contacts if "wall::" in k),default=None)
    require(first_event==m["events"]["first_wall_contact_s"],"contact time")
    if m["case"]=="clear":
        require(not contacts and reserve>=.02 and dwell and max(dwell)-min(dwell)>=.4-1e-9,"clear opening and station dwell")
        require(max(x_samples)>2.47 and min(x_samples[1:])<.035 and abs(x_samples[-1])<.035,"outbound and reverse")
        last=rows[-16:]
        require(all(abs(r["scout_x_m"])<=.035 and abs(r["scout_y_m"])<=.035 and r["speed_mps"]<=.030 for r in last),"dock dwell")
        require(any(r["left_omega_radps"]< -4 and r["right_omega_radps"]< -4 for r in rows),"measured reverse wheel motion")
        expected="docked"
    elif m["case"]=="refusal":
        require(peak_torque==0 and max(map(abs,x_samples))<=.004 and not contacts,"fit gate")
        expected="fit_refused"
    else:
        require(len(contacts)==2 and all("wheel_" in k and "wall::" in k for k in contacts) and max(x_samples)<1.10,"interference")
        require(max(x_samples[-60:])-min(x_samples[-60:])<.008,"stalled axle")
        expected="stalled"
    require(m["outcome"]==expected and m["passed"]==(m["case"]!="forced"),"retained outcome")
    return dict(run_id=m["run_id"],case=m["case"],step_s=m["step_s"],outcome=expected,terminal_s=rows[-1]["time_s"],
        aperture_m=opening,max_x_m=max(x_samples),dock_x_m=x_samples[-1],min_sampled_lateral_reserve_m=None if reserve==math.inf else reserve,
        min_underdeck_gap_m=under,peak_tilt_deg=tilt,peak_torque_nm=peak_torque,max_mother_displacement_m=movement,
        first_wall_contact_s=first_event,contact_pairs=contacts,decoded_messages=len(packets),terminal_speed_mps=rows[-1]["speed_mps"])


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    cli.add_argument("--run",type=Path)
    args=cli.parse_args()
    plan=json.loads((STUDY/"plan.json").read_bytes())
    if args.run:
        print(json.dumps(audit(args.run,plan),indent=2));return
    runs={f"{case}-{ms}ms":audit(STUDY/f"{case}-{ms}ms",plan) for case in plan["cases"] for ms in (2,1)}
    difference=abs(runs["clear-2ms"]["terminal_s"]-runs["clear-1ms"]["terminal_s"])
    require(difference<=plan["acceptance"]["max_step_docking_time_difference_s"],"timestep sensitivity")
    report=dict(schema="loadwise-passive-scout-audit/1",plan_sha256=digest(STUDY/"plan.json"),
                docking_time_step_difference_s=difference,runs=runs)
    target=STUDY/"audit.json"
    if args.check:check_record(json.loads(target.read_bytes()),report)
    else:target.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    print("Verified six passive scout trials, their physical poses, torque bounds and named contact messages.")


if __name__=="__main__":
    main()
