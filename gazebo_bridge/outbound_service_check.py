"""Audit the registered 13-link Scout's final approach into E's actual machine opening."""
import argparse
from bisect import bisect_right
import csv
import gzip
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_packing_passage import same_element
from gazebo_bridge.industrial_control import wheel_command
from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_check import bounds,check,contact_stamps,gzjson,near,separation,solids,source_evidence,union
from gazebo_bridge.outbound_service import ARMS,FOLDER,MODEL,PLAN,ROOT,read,reference,sha,world_and_plant
from runtime.check_scout_arm import PROOF
from runtime.check_scout_qnx import ReferenceLaw,config_line,parse_command,sample_line


def verify(folder,mutation=None):
    p,tr=read(folder/"plan.json"),read(folder/"trial.json")
    doc=gzjson(folder/"poses.json.gz")
    check(p==read(PLAN) and tr["run_id"]==doc["run_id"],"Wrong plan or stale poses")
    for name,digest in tr["files"].items():
        check(sha(folder/name)==digest,"Changed captured artifact "+name)
    source_evidence(folder,tr,False)
    actual=ET.parse(folder/"world.sdf").getroot()
    registered,plant=world_and_plant(p)
    check(same_element(actual,ET.fromstring(registered)),"Different physical Scout/environment")
    world=actual.find("world")
    models={m.get("name"):m for m in world.findall("model")}
    dynamic={k for k,m in models.items() if m.findtext("static","false").lower() not in ("1","true")}
    check(dynamic=={MODEL} and not world.findall("joint"),"Scene includes another load or vehicle, or fixes Scout to ground")
    wheel=plant.wheel_radius
    identity_pose=(0.,0.,0.,0.,0.,0.,1.)
    def envelope(name):
        return union([bounds(s,identity_pose) for l in models[name].findall("link") for s in solids(l)])
    west=envelope("e_service_west");east=envelope("e_service_east")
    furnishings={n:envelope(n) for n in models if n not in (MODEL,"ground","e_lintel","lintel")}
    width=east[0][0]-west[0][1]
    check(near(width,.94) and near((east[0][0]+west[0][1])/2,p["goal_xy_m"][0]),"Wrong service gap")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    frames=doc["frames"]
    names=doc["link_order"][MODEL]
    physical=models[MODEL].findall("link")
    check(names==[l.get("name") for l in physical] and len(names)==13,"Unexpected arm/tire topology")
    parts={l.get("name"):solids(l) for l in physical}
    n=int(p["duration_s"]/p["control_interval_s"]);stride=round(p["pose_interval_s"]/p["control_interval_s"])
    check(len(rows)==tr["physical_control_samples"]==n and len(frames)==tr["link_frames"]==n//stride,"Dropped data")
    native=tr["mode"]=="native-lockstep"
    cfg=tr["config"]
    check(all(near(x,y,2e-9) for x,y in zip(cfg,plant.config,strict=True)),"Gains inconsistent with the hall gravity and plant")
    if native:
        rec=read(folder/"native.json")
        ack=rec["ack"];build=rec["build"]
        check(rec["status"]=="completed" and rec["run_id"]==tr["run_id"] and rec["proof_sha256"]==sha(PROOF)
              and rec["guest_identity"]==read(PROOF)["guest_identity"] and rec["guest_identity"]["system"]=="QNX"
              and rec["guest_identity"]["release"]=="8.0.0","Unproven QNX guest")
        check(build["target"]=="gcc_ntox86_64" and build["world_sha256"]==sha(folder/"world.sdf") and
              build["elf_sha256"]==rec["downloaded_guest_elf_sha256"] and
              rec["identity_reply"]=="LWPLANT1 "+build["model"]+" "+build["world_sha256"] and
              rec["wrong_scene_exit"]==6 and rec["exit_code"]==0 and rec["mode"]=="lockstep","Unregistered native ELF")
        check(ack["transport"]==rec["stats"]["transport"]=="neutrino-msg" and
              ack["governor_process"]==rec["guest_pid"]!=ack["intake_process"] and
              int(rec["stats"]["replies"])==int(rec["stats"]["ipc_samples"])==n and
              rec["trial_sha256"]==sha(folder/"trial.json") and rec["wire_sha256"]==sha(folder/"wire.jsonl.gz") and
              rec["configuration"]["request"]==config_line("wheels",cfg),"Native decision path incomplete")
        packets=[json.loads(line) for line in gzip.decompress((folder/"wire.jsonl.gz").read_bytes()).splitlines()]
        check(len(packets)==n,"Missing native wire samples")
        law=ReferenceLaw("wheels",cfg)
    else:check(tr["mode"]=="host-reference","Unknown decision owner")
    if mutation=="bad-effort":rows[320]["right_drive"]="25.0"
    if mutation=="stale-ack" and native:packets[700]["reply"]=packets[699]["reply"]
    if mutation=="biased-pose":frames[-5]["poses"][MODEL][names.index("left")][0]+=.17
    if mutation=="wrong-reference":rows[410]["reference_m"]="1.99"
    peak_torque=peak_pitch=hold_speed=0.
    holds=0
    for i,r in enumerate(rows,1):
        t=float(r["time_s"])
        xr,vr=reference(t,p)
        speed=float(r["speed_mps"]);pitch=float(r["pitch_rad"])
        check(int(r["tick"])==i and near(t,i*p["control_interval_s"]) and near(xr,r["reference_m"]) and
              near(vr,r["reference_mps"]) and near(p["start_xy_m"][1]-float(r["axle_y_m"]),r["progress_m"]),
              "Control sample, traveled distance or reference mismatch")
        values=(t,float(r["progress_m"]),speed,pitch,float(r["pitch_rate_radps"]),float(r["reference_m"]),
                float(r["reference_mps"]),pitch,float(r["shell_gap_m"]),0.,float(r["wheel_gap_m"]),0.,0.)
        if native:
            pkt=packets[i-1]
            check(pkt["tick"]==i and pkt["request"]==sample_line(i,values) and pkt["reply"]==law.command(i,values),
                  "QNX packet differs from observation or law")
            tau=parse_command(pkt["reply"])["wheel_torque_nm"]
        else:tau=wheel_command(cfg,values[1],speed,pitch,values[4],values[5],values[6])
        check(near(tau,r["left_drive"]) and near(tau,r["right_drive"]) and
              all(abs(float(r[k]))<=plant.limits[k]+1e-9 for k in (*ARMS,"left_drive","right_drive")),"Wrong wheel authority or actuator effort")
        peak_torque=max(peak_torque,abs(tau));peak_pitch=max(peak_pitch,abs(math.degrees(pitch)))
        if t>=p["hold_window_s"][0]:
            holds+=1
            hold_speed=max(hold_speed,abs(speed))
    hits,count=contact_stamps(folder)
    check(count==tr["contact_messages"],"Lost recorded solver packets")
    pairs={k:hits.get(tuple(sorted((f"balance_scout::{k}::tire","ground::floor::ground"))),[]) for k in ("left","right")}
    contacts={k:0 for k in pairs}
    clearance={"west":math.inf,"east":math.inf}
    furniture=math.inf;wheel_error=0.;in_slot=0;complete_at=None
    for j,frame in enumerate(frames,1):
        tick=j*stride;r=rows[tick-1];t=frame["time_s"]
        check(frame["tick"]==tick and near(t,r["time_s"]),"Pose/command clock mismatch")
        poses=dict(zip(names,frame["poses"][MODEL],strict=True))
        for pose in poses.values():
            check(len(pose)==7 and all(math.isfinite(v) for v in pose) and near(sum(v*v for v in pose[3:]),1.,1e-6),"Malformed link transform")
        xy=[(poses["left"][a]+poses["right"][a])/2 for a in (0,1)]
        qx,qy,qz,qw=poses["body"][3:]
        pitch=math.asin(max(-1.,min(1.,2*(qw*qy-qz*qx))))
        check(near(xy[0],r["axle_x_m"]) and near(xy[1],r["axle_y_m"]) and near(pitch,r["pitch_rad"]),"Link poses disagree with recorded axle state")
        ext=union([bounds(s,poses[k]) for k in names for s in parts[k]])
        for name,obstacle in furnishings.items():
            gap=separation(ext,obstacle)
            check(gap>0.,"Physical envelope overlaps "+name)
            furniture=min(furniture,gap)
        if ext[1][0]<=west[1][1] and ext[1][1]>=west[1][0]:
            in_slot+=1
            clearance["west"]=min(clearance["west"],ext[0][0]-west[0][1])
            clearance["east"]=min(clearance["east"],east[0][0]-ext[0][1])
        fully=west[1][0]<ext[1][0]<=ext[1][1]<west[1][1]
        if fully and complete_at is None:complete_at=t
        if t>=p["hold_window_s"][0]:check(fully,"A wheel or arm remained outside the slot during the hold")
        for side in pairs:
            ground=bounds(next(s for s in parts[side] if s[0]=="tire"),poses[side])[2][0]
            wheel_error=max(wheel_error,abs(ground))
            contacts[side]+=bisect_right(pairs[side],round(t,6))>bisect_right(pairs[side],round(t-p["pose_interval_s"],6))
    final=[float(rows[-1][key]) for key in ("axle_x_m","axle_y_m")]
    travel=math.dist(final,p["start_xy_m"]);stop=math.dist(final,p["goal_xy_m"])
    gates=dict(entered=complete_at is not None and in_slot>0 and travel>=p["minimum_axle_travel_m"],
               clearance=min(clearance.values())>=p["minimum_side_clearance_m"],held=holds>0 and stop<=p["maximum_endpoint_error_m"]
               and hold_speed<=p["maximum_hold_speed_mps"],balanced=peak_pitch<=p["maximum_pitch_deg"],
               wheel_support=wheel_error<=p["maximum_tire_floor_gap_m"] and all(v>=.99*len(frames) for v in contacts.values()))
    return dict(schema="loadwise-outbound-service-audit/1",status="PASS" if all(gates.values()) else "FAIL",run_id=tr["run_id"],
                mode=tr["mode"],wheel_owner=tr["wheel_owner"],arm_owner=tr["arm_owner"],gates=gates,physical_samples=len(frames),
                native_wheel_decisions=n if native else 0,control_samples=n,links_per_frame=len(names),duration_s=p["duration_s"],
                body_mass_kg=round(plant.mechanics["unloaded_mass_kg"],5),cargo_kg=0,slot_width_m=round(width,7),
                final_axle_xy_m=[round(v,7) for v in final],axle_travel_m=round(travel,7),endpoint_error_m=round(stop,7),
                first_whole_machine_inside_s=complete_at,peak_pitch_deg=round(peak_pitch,6),maximum_hold_speed_mps=round(hold_speed,7),
                minimum_clearance_m={k:round(v,7) for k,v in clearance.items()},minimum_fixture_clearance_m=round(furniture,7),
                maximum_tire_floor_gap_m=round(wheel_error,7),tire_contact_windows=contacts,peak_wheel_torque_nm=round(peak_torque,6),
                trial_sha256=sha(folder/"trial.json"),native_sha256=sha(folder/"native.json") if native else None,
                plan_sha256=sha(folder/"plan.json"),world_sha256=sha(folder/"world.sdf"))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir",type=Path,default=FOLDER)
    ap.add_argument("--negative",action="store_true")
    flags=ap.add_mutually_exclusive_group()
    flags.add_argument("--check",action="store_true");flags.add_argument("--write",action="store_true")
    args=ap.parse_args()
    report=verify(args.dir);dest=args.dir/"report.json"
    if args.write:write(dest,report)
    if args.check:check(read(dest)==report,"Audited results differ from archive")
    if args.negative:
        mutations=["bad-effort","biased-pose","wrong-reference"]
        if report["native_wheel_decisions"]:mutations.append("stale-ack")
        for mutation in mutations:
            try:verify(args.dir,mutation)
            except ValueError:continue
            raise ValueError("Accepted corrupted event: "+mutation)
    print(json.dumps(report,indent=2))
