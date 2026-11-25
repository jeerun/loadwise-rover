"""Independently verify free-pallet geometry, collision contacts and finite servo forces."""
import argparse
import base64
import bisect
import collections
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from xml.etree import ElementTree as ET

from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge import freight_berth_world as rig
from gazebo_bridge.mixed_floor import write
from sim.square_rail import require,signature

FOLDER=rig.ROOT/"results/endurance-v2/freight-berth"
CASES=("host-1ms","host-0p5ms","native","native-offset","commissioning/flush-lip")


def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def packed(path):
    with gzip.open(path,"rt",encoding="ascii") as f:return json.load(f)


def contacts(directory):
    times=collections.defaultdict(set)
    for encoded in packed(directory/"contact-packets.json.gz"):
        for row in decode(base64.b64decode(encoded)):
            if not row["points"]:continue
            pair={row["collision1"]["name"],row["collision2"]["name"]}
            for surface in ("lift","train"):
                if surface+"::deck::solid" not in pair:continue
                for runner,_,_,_ in rig.PALLET[:3]:
                    if "freight::pallet::"+runner in pair:times[surface,runner].add(row["sim_s"])
    return {k:sorted(v) for k,v in times.items()}


def check_case(directory,p):
    trial=read(directory/"trial.json");name=directory.name
    for k,v in trial["files"].items():require(digest(directory/k)==v,"Changed raw artifact "+k)
    for k,v in trial["sources_sha256_lf"].items():
        source=rig.ROOT/k
        if k=="gazebo_bridge/freight_berth.py" and (directory/"producer.py.txt").exists():
            source=directory/"producer.py.txt"
        require(signature(source)==v,"Changed acquisition source "+k)
    raw=(directory/"world.sdf").read_bytes();world=ET.fromstring(raw).find("world")
    require(hashlib.sha256(raw).hexdigest()==trial["world_sha256"] and raw==rig.make_world(trial["step_s"],name=="native-offset"),"SDF registration")
    free=world.find("model[@name='freight']")
    require(free is not None and free.findtext("static","false")=="false" and not free.findall("joint"),"Freight is constrained")
    pallet=free.find("link[@name='pallet']")
    require(float(pallet.findtext("inertial/mass"))==p["required_pallet_gross_kg"] and len(world.findall(".//link[@name='pallet']"))==1,"Freight mass")
    for part,_,size,center in rig.PALLET:
        body=pallet.find(f"collision[@name='{part}']")
        require([float(v) for v in body.findtext("geometry/box/size").split()]==list(size) and
                [float(v) for v in body.findtext("pose").split()][:3]==list(center),"Load component or runner dimension")
    journals=packed(directory/"poses.json.gz");frames=journals["frames"];acts=packed(directory/"efforts.json.gz")["rows"]
    rows=list(csv.DictReader((directory/"trace.csv").open(encoding="utf8")))
    require(journals["run_id"]==trial["run_id"] and journals["link_order"]==rig.LINKS
            and len(rows)==3600 and len(frames)==1800 and len(acts)==round(36/trial["step_s"]),"Incomplete trial")
    require(trial["mode"]==("QNX" if name.startswith("native") else "HOST REFERENCE"),"Authority")
    events=contacts(directory)
    runs=[k for k,_,_,_ in rig.PALLET[:3]]
    for i,row in enumerate(rows,1):
        t=float(row["time_s"]);require(int(row["seq"])==i and abs(t-i*.01)<1e-7,"Clock")
        for surface in ("lift","train"):
            bits=int(row[surface+"_contacts"])
            for j,runner in enumerate(runs):
                if not(bits>>j&1):continue
                e=events.get((surface,runner),[]);n=bisect.bisect_right(e,t+1e-7)
                require(n and t-e[n-1]<=.0900001,"Missing raw solver evidence for claimed runner contact")
    for i,a in enumerate(acts,1):
        require(a[0]==i and a[1]==i//round(.01/trial["step_s"]) and all(math.isfinite(v) for v in a)
                and abs(a[-2])<=p["hoist_force_limit_n"] and abs(a[-1])<=p["pusher_force_limit_n"],"Actuator timing/effort")
    max_tilt=0
    for j,f in enumerate(frames,1):
        require(f["tick"]==j*2 and abs(f["time_s"]-j*.02)<1e-7,"Pose clock")
        data=f["poses"];row=rows[f["tick"]-1]
        for group,links in rig.LINKS.items():
            require(len(data[group])==len(links) and all(len(a)==7 and all(map(math.isfinite,a))
                    and abs(sum(x*x for x in a[3:])-1)<1e-7 for a in data[group]),"Link registration")
        freight=data["freight"][0]
        require(math.dist(freight[:3],[float(row[k]) for k in ("x_m","y_m","z_m")])<1e-8 and
                abs(data["lift"][1][2]+.05-float(row["lift_m"]))<1e-5 and f["action"]==row["action"],"Independent body/joint pose join")
        tilt=math.degrees(math.acos(max(-1,min(1,1-2*(freight[3]**2+freight[4]**2)))))
        max_tilt=max(max_tilt,tilt)
    first,last=frames[0]["poses"]["freight"][0],frames[-1]["poses"]["freight"][0]
    terminal=rows[-1];final_window=frames[-math.ceil(p["minimum_final_receiver_observation_s"]/.02):]
    drift=max(math.dist(f["poses"]["freight"][0][:3],last[:3]) for f in final_window)
    raised=max(f["poses"]["freight"][0][2] for f in frames)-first[2]
    stages={a:next((float(r["time_s"]) for r in rows if r["action"]==a),None) for a in ("RAISE","FEED","RETRACT","LOWER","COMPLETE")}
    success=name not in ("native-offset","flush-lip")
    common=dict(run_id=trial["run_id"],mode=trial["mode"],world_sha256=trial["world_sha256"],
                step_s=trial["step_s"],samples=len(rows),final_xyz_m=last[:3],max_rise_m=raised,
                x_travel_m=last[0]-first[0],max_tilt_deg=max_tilt,final_drift_m=drift,
                final_hoist_m=float(terminal["lift_m"]),final_pusher_m=float(terminal["pusher_m"]),
                peak_hoist_n=max(abs(a[-2]) for a in acts),peak_pusher_n=max(abs(a[-1]) for a in acts),phase_at_s=stages,
                receiver_contact_mask=int(terminal["train_contacts"]),reason_counts=dict(collections.Counter(r["reason"] for r in rows)))
    require(math.dist(first[:3],p["inlet_xyz_m"])<.005 and max_tilt<=p["maximum_pallet_tilt_deg"],"Inlet registration or tilt")
    if success:
        require(all(v is not None for v in stages.values()) and list(stages.values())==sorted(stages.values()),"Missing/scrambled phases")
        require(raised>=p["minimum_measured_rise_m"] and math.dist(last[:2],p["berth_slot_xyz_m"][:2])<=p["maximum_slot_xy_error_m"]
                and abs(last[2]-p["berth_slot_xyz_m"][2])<=p["maximum_final_height_error_m"],"Elevated load position")
        require(terminal["action"]=="COMPLETE" and abs(float(terminal["lift_m"]))<=p["maximum_final_empty_lift_height_m"] and
                abs(float(terminal["pusher_m"]))<=p["maximum_final_pusher_extension_m"] and drift<=p["maximum_final_pallet_displacement_m"],
                "Empty machine did not clear and return under stable supported load")
        for f in final_window:
            r=rows[f["tick"]-1]
            require(int(r["train_contacts"])==7 and int(r["lift_contacts"])==0,"Railcar lacks independent contacts after station withdrawal")
        common["outcome"]="LOADED"
    elif name=="native-offset":
        require(terminal["action"]=="HOLD" and set(r["reason"] for r in rows)=={"UNDOCKED"} and
                max(abs(float(r["lift_m"])) for r in rows)<p["maximum_rejected_lift_travel_m"] and
                max(abs(float(r["pusher_m"])) for r in rows)<p["maximum_rejected_feed_travel_m"],"Misaligned berth admitted")
        common["outcome"]="OFFSET_HELD"
    else:
        require(terminal["action"]=="FEED" and stages["RETRACT"] is None and common["x_travel_m"]<.20 and
                common["peak_pusher_n"]>=p["pusher_force_limit_n"]-.1,"Expected historical jam")
        common["outcome"]="FLUSH_LIP_JAM"
    return common


def verify(folder):
    plan=read(folder/"plan.json")
    cases={k:check_case(folder/k,plan) for k in CASES}
    fine=cases["host-0p5ms"];primary=cases["native"]
    return dict(schema="loadwise-freight-berth-audit/1",plan_sha256=digest(folder/"plan.json"),cases=cases,
                cross_step_endpoint_difference_m=math.dist(fine["final_xyz_m"],primary["final_xyz_m"]),
                geometric_entry=dict(fork_direction="from south along +Y",runner_channel_width_m=.355,
                                     clear_fork_height_m=.105,nominal_fork_center_spacing_m=.46,
                                     floor_apron_gap_m=.010,physical_pallet_truck_tested=False))


def negative(folder):
    # Re-sign the damaged file entry so the independent world and pose checks
    # must catch the two errors rather than just noticing a file checksum.
    with tempfile.TemporaryDirectory() as tmp:
        old=folder/"native";new=Path(tmp)/"native";new.mkdir()
        trial=read(old/"trial.json");plan=read(folder/"plan.json")
        for name in trial["files"]:
            if name in ("poses.json.gz","world.sdf"):continue
            try:os.link(old/name,new/name)
            except OSError:shutil.copyfile(old/name,new/name)
        poses=packed(old/"poses.json.gz")
        (new/"world.sdf").write_bytes((old/"world.sdf").read_bytes())
        poses["frames"][-1]["poses"]["freight"][0][2]-=.10
        (new/"poses.json.gz").write_bytes(gzip.compress(json.dumps(poses,separators=(",",":")).encode(),mtime=0))
        def reject(expected):
            for f in ("poses.json.gz","world.sdf"):trial["files"][f]=digest(new/f)
            trial["world_sha256"]=trial["files"]["world.sdf"];write(new/"trial.json",trial)
            try:check_case(new,plan)
            except ValueError as error:
                require(expected in str(error),"Unexpected corruption class: "+str(error));return
            raise ValueError("Admitted physically invalid loading record")
        reject("pose join")
        shutil.copyfile(old/"poses.json.gz",new/"poses.json.gz")
        xml=ET.fromstring((old/"world.sdf").read_bytes())
        freight=xml.find(".//model[@name='freight']")
        ET.SubElement(freight,"static").text="true"
        (new/"world.sdf").write_bytes(ET.tostring(xml))
        reject("SDF registration")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=FOLDER);parser.add_argument("--check",action="store_true")
    parser.add_argument("--negative",action="store_true")
    args=parser.parse_args();r=verify(args.dir);out=args.dir/"audit.json"
    if args.check:require(r==read(out),"Archived physical audit differs")
    else:write(out,r)
    if args.negative:negative(args.dir)
    print("PASS",[(k,v["outcome"]) for k,v in r["cases"].items()])
