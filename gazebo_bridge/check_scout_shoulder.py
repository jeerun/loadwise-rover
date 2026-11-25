"""Verify all measured shoulder-V2 runs from raw part contacts, world link rotations and source solids."""
import argparse
import base64
import gzip
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.industrial_floor_course import load_rows, pairs, sha, write
from gazebo_bridge.check_scout_place import bounds
from gazebo_bridge.check_industrial_retention import rotate
from runtime.scout_shoulder_qnx import physical,verify as verify_native
from sim import scout_industrial_pickup as base
from sim import scout_shoulder_v2 as model
from scripts.evidence_compare import check_record

ROOT=base.ROOT/"results/scout-shoulder-v2"


def require(ok,why):
    if not ok:raise ValueError(why)


def dot(a,b):
    return sum(i*j for i,j in zip(a,b,strict=True))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def measure(folder,plan):
    receipt,plant=physical(folder);xml=ET.fromstring((folder/"world.sdf").read_bytes()).find("world")
    robot=xml.find("model[@name='balance_scout']");case=xml.find("model[@name='specimen']")
    dims=lambda s:list(map(float,s.split()))
    free=case.find("link")
    require(not case.findall("joint") and case.findtext("static","false")=="false" and
            all("specimen" not in j.findtext(e,"") for j in xml.iter("joint") for e in ("parent","child")),"Part must be free")
    dimension=dims(free.findtext("collision/geometry/box/size"));mass=float(free.findtext("inertial/mass"))
    require(tuple(dimension)==base.CASE_SIZE and mass in model.PAYLOADS,"Different load")
    inert=free.find("inertial/inertia")
    require(max(abs(float(inert.findtext(k))-mass*sum(dimension[i]**2 for i in range(3) if i!=n)/12.)
                for n,k in enumerate(("ixx","iyy","izz")))<1e-10,"Ballast inertia changed")
    body=robot.find("link[@name='body']/collision[@name='shell']")
    lid=dims(body.findtext("pose"))[2]+dims(body.findtext("geometry/box/size"))[2]/2
    source=xml.find("model[@name='source_table']/link/collision[@name='support']")
    table=(dims(source.findtext("pose"))[:3],dims(source.findtext("geometry/box/size")))
    r,d={},{}
    for side in ("l","r"):
        j=robot.find(f"joint[@name='deck_pivot_{side}']")
        require(j.get("type")=="revolute" and j.findtext("parent")=="riser_"+side and j.findtext("child")=="upper_"+side and
                dims(j.findtext("axis/xyz"))==[0.,1.,0.] and float(j.findtext("axis/limit/effort"))>0.,"Missing real deck hinge")
        parent=robot.find(f"link[@name='riser_{side}']")
        child=robot.find(f"link[@name='upper_{side}']")
        r[side]=float(child.findtext("collision[@name='bearing_0']/geometry/cylinder/radius"))
        d[side]=[b-a for a,b in zip(dims(parent.findtext("pose"))[:3],dims(child.findtext("pose"))[:3])]
    samples=load_rows(folder/"control.ndjson.gz");frames=load_rows(folder/"frames.ndjson.gz")
    require(len(samples)==1800 and len(frames)==450 and len({s["tick"] for s in samples})==1800,"Incomplete control or pose log")
    contacts=pairs(e for p in json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
                   for e in decode(base64.b64decode(p,validate=True)))
    require(contacts==json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes())),"Contacts differ from native sensor packets")
    touched=lambda marker:{t for k,ts in contacts.items() if "specimen::" in k and marker in k for t in ts}
    a,b=plan["hold_window_s"];hold=[s for s in samples if a<=s["time_s"]<=b];end=[s for s in samples if s["time_s"]>=plan["return_window_s"][0]]
    pads=[touched("::pad_"+s+"::") for s in ("l","r")];support=touched("source_table::")
    bilateral=[sum(round(s["time_s"],6) in times for s in hold)/len(hold) for times in pads]
    returned=sum(round(s["time_s"],6) in support and all(round(s["time_s"],6) not in p for p in pads) for s in end)/len(end)
    maximum_angle_error=0.;maximum_axis_error=0.;maximum_position_error=0.;grasp=[];edges={"l":[],"r":[]};arc={"l":[],"r":[]}
    for i,f in enumerate(frames,1):
        require(f["seq"]==i and f["session_id"]==receipt["run_id"],"Crossed physical frames")
        ctl=samples[4*i-1];t=f["time_s"]
        poses=dict(zip(f["links"],f["poses"],strict=True))
        cp=bounds(poses["specimen"],([0.,0.,0.],dimension))[2][0]-bounds(poses["source"],table)[2][1]
        require(abs(cp-ctl["clearance_m"])<1e-8,"Predicted clearance differs from loose part")
        if a<=t<=b:grasp.append(cp)
        for side in ("l","r"):
            parent=poses["riser_"+side];child=poses["upper_"+side]
            basis=rotate(parent[3:],(0.,1.,0.));u,v=rotate(parent[3:],(1.,0.,0.)),rotate(child[3:],(1.,0.,0.))
            actual=math.atan2(dot(basis,cross(u,v)),dot(u,v));reported=ctl["deck_pivot_"+side]
            maximum_angle_error=max(maximum_angle_error,abs(actual-reported))
            maximum_axis_error=max(maximum_axis_error,math.dist(basis,rotate(child[3:],(0.,1.,0.))))
            predicted=[p+delta for p,delta in zip(parent[:3],rotate(parent[3:],d[side]))]
            maximum_position_error=max(maximum_position_error,math.dist(child[:3],predicted))
            body=poses["body"];distance=dot(rotate(body[3:],(0.,0.,1.)),[a-b for a,b in zip(child[:3],body[:3])])-lid-r[side]
            require(abs(distance+r[side]-ctl["hinge_center_above_lid_m"][side])<1e-8,"Barrel is misregistered to actual lid")
            edges[side].append(distance);arc[side].append((t,actual))
    # A 0.01-degree registration error contributes less than 0.10 mm over
    # the full 525 mm forearm. The position tolerance is 10 micrometres.
    require(maximum_position_error<=.00001 and maximum_angle_error<=math.radians(.01) and maximum_axis_error<=math.sin(math.radians(.01)),
            f"Joint/encoder registration differs: position={maximum_position_error}, angle={maximum_angle_error}, axis={maximum_axis_error}")
    hinges={s:min(v for t,v in values if a<=t<=b)-max(v for t,v in values if .1<=t<=.8) for s,values in arc.items()}
    heights={s:min(vals) for s,vals in edges.items()}
    peak=max(abs(s["pitch_deg"]) for s in samples);mg=min(s["clearance_m"] for s in hold)
    gates=dict(bilateral=min(bilateral)>=plan["min_contact_fraction"],unsupported=not any(a<=t<=b for t in support),
               lifted=mg>=plan["minimum_hold_clearance_m"],balanced=peak<=plan["max_pitch_deg"],returned=returned>=plan["min_contact_fraction"],
               floor_clear=not touched("ground::"),wheel_contact_geometry=max(s["wheel_gap_m"] for s in samples)<=plan["max_wheel_gap_m"],
               deck_hinges_articulated=min(hinges.values())>=plan["min_new_hinge_hold_rad"],above_deck=min(heights.values())>=plan["min_barrel_above_lid_m"])
    require(gates==receipt["gate"],"Independent raw contact/pose gates disagree with the produced receipt")
    if folder.name=="motion":
        native=verify_native(folder.parent)
    else:native=None
    return dict(run_id=receipt["run_id"],step_s=receipt["step_s"],kg=mass,gate=gates,minimum_clearance_m=mg,
                minimum_25hz_clearance_m=min(grasp),minimum_measured_barrel_clearance_m=heights,measured_hinge_travel_rad=hinges,
                maximum_pose_encoder_angle_error_rad=maximum_angle_error,maximum_off_axis_error=maximum_axis_error,
                maximum_shoulder_pivot_registration_error_m=maximum_position_error,returned_contact_fraction=returned,
                observed_bilateral_contact_fractions=bilateral,peak_pitch_deg=peak,first_case_to_floor_s=min(touched("ground::"),default=None),
                samples=len(frames),control_count=len(samples),empty_mass_kg=plant.mechanics["unloaded_mass_kg"],native=native,
                receipt_sha256=sha(folder/"receipt.json"))


def build():
    plan=json.loads((ROOT/"plan.json").read_bytes());runs={}
    for kg in model.PAYLOADS:
        loc=ROOT if kg==1 else ROOT/"ballast"/f"{kg:g}kg"
        for name in ("host-1ms","host-fine","native/motion"):
            if (loc/name/"receipt.json").is_file() and (name!="native/motion" or (loc/"native/native.json").is_file()):
                runs[(loc/name).relative_to(ROOT).as_posix()]=measure(loc/name,plan)
    highest=max(row["kg"] for row in runs.values() if all(row["gate"].values()))
    complete=all(any(r["kg"]==kg for r in runs.values()) for kg in model.PAYLOADS)
    repeat={}
    for kg in {1.,highest}:
        prefix="" if kg==1 else f"ballast/{kg:g}kg/"
        if all(prefix+name in runs for name in ("host-1ms","host-fine","native/motion")):
            a,b=runs[prefix+"host-1ms"],runs[prefix+"host-fine"]
            repeat[str(kg)]=dict(clearance_delta_m=abs(a["minimum_clearance_m"]-b["minimum_clearance_m"]),pitch_delta_deg=abs(a["peak_pitch_deg"]-b["peak_pitch_deg"]),
                                 same_gates=a["gate"]==b["gate"]==runs[prefix+"native/motion"]["gate"])
        else:complete=False
    limits=plan["timestep_tolerances"]
    repeat_ok=all(d["same_gates"] and d["clearance_delta_m"]<=limits["clearance_m"] and d["pitch_delta_deg"]<=limits["peak_pitch_deg"] for d in repeat.values())
    return dict(schema="loadwise-scout-deck-hinge-audit/1",model=model.MODEL,trials=runs,maximum_tested_full_cycle_pass_kg=highest,
                complete_registered_sweep=complete,timestep_repeats=repeat,repeat_pass=repeat_ok,plan_sha256=sha(ROOT/"plan.json"))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--write",action="store_true");args=cli.parse_args()
    report=build();path=ROOT/"audit.json"
    if args.write:write(path,report)
    else:check_record(json.loads(path.read_bytes()),report)
    print(json.dumps({k:v for k,v in report.items() if k!="trials"}))
