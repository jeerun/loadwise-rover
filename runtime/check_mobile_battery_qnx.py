"""Verify the mobile battery station, QNX road governor and measured onward travel together."""
import argparse
import base64
from bisect import bisect_right
from collections import defaultdict
import csv
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.mixed_floor_check import gzjson, near, same_element, source_evidence
from runtime.battery_interlock import ACTIONS, BITS, PROOF, ROOT, SOURCE, Reference, check, encode, parse, read, sha, write
from runtime.mobile_battery_qnx import LEASE_MS, route_message
from scripts.provenance import source_sha256
from sim import mobile_battery as rig


DEFAULT = ROOT / "results/endurance-v2/mobile-battery"


def lines(file):
    with gzip.open(file, "rt", encoding="ascii") as stream:
        return [json.loads(line) for line in stream]


@lru_cache(maxsize=6)
def contact_times(file,digest):
    check(sha(file)==digest,"Changed contact archive")
    timestamps=defaultdict(set)
    for packet in gzjson(file):
        for hit in decode(base64.b64decode(packet, validate=True)):
            if hit["points"]:
                pair=tuple(sorted((hit["collision1"]["name"],hit["collision2"]["name"])))
                timestamps[pair].add(hit["sim_s"])
    return {k:sorted(v) for k,v in timestamps.items()}


def supported(timestamps,case,other,t,window):
    seq=timestamps.get(tuple(sorted((case+"::body::solid",other))),())
    i=bisect_right(seq,t+1e-9)-1
    return i>=0 and t-seq[i]<=window+1e-9


def plant(folder,trial,plan):
    world=ET.parse(folder/"world.sdf").getroot()
    check(same_element(world,ET.fromstring(rig.make_world(trial["step_s"]))),"Unregistered mobile plant")
    order={k:[j.get("name") for j in world.findall(f"world/model[@name='{k}']/link")]
           for k in ("carrier","dock","outgoing","replacement")}
    loaded=0.
    for name in ("carrier","outgoing","replacement"):
        model=world.find(f"world/model[@name='{name}']")
        check(model.findtext("static","false") in ("false","0"),"Fixed carrier or pack")
        if name!="carrier":
            check(len(model.findall("link"))==1 and not model.findall("joint") and
                  near(model.findtext("link/inertial/mass"),6.),"Pack attached or wrong physical mass")
        else:
            check(model.find("link[@name='base']/collision[@name='battery']") is None,"Duplicate fixed battery")
        if name!="replacement":
            loaded+=sum(float(q.text) for q in model.findall("link/inertial/mass"))
    check(not world.findall("world/joint") and near(loaded,plan["loaded"]["mass_kg"]) and
          near(loaded,rig.loaded_parameters()["mass_kg"]),"Single-pack effective travel mass mismatch")
    return loaded,order


def route_proof(folder,tr,rec,digest,n):
    drive=read(folder/"drive-control/native.json")
    sta=read(folder/"station-control/native.json")
    target=read(PROOF)
    check(rec["mode"]=="QNX" and drive["run_id"]==sta["run_id"]==tr["run_id"] and
          drive["guest_identity"]==sta["guest_identity"]==target["guest_identity"] and
          sta["guest_identity"]["system"]=="QNX" and drive["proof_sha256"]==sta["proof_sha256"]==sha(PROOF) and
          drive["ssh_remote_exit"]==sta["exit_code"]==0 and drive["status"]=="passed" and sta["status"]=="complete",
          "Missing clean QNX processes, proof or run identity")
    check(sta["build"]["world_sha256"]==sta["world_sha256"]==digest and sta["build"]["target"]=="gcc_ntox86_64" and
          sta["build"]["source_sha256_lf"]==source_sha256(SOURCE) and sta["guest_elf_sha256"]==sta["build"]["elf_sha256"] and
          sta["ready"]==f"LWBAT1 READY {tr['run_id']} {digest} {sta['intake_pid']} {sta['governor_pid']}" and
          sta["intake_pid"]!=sta["governor_pid"] and sta["end"]==f"LWBAT1 END {tr['run_id']} {n} {sta['guest_pulses']}" and
          sta["samples"]==drive["response_count"]==n,"Unregistered mobile QNX station or truncated wire")
    check(drive["route_governor_sha256"]==target["local_bundle_sha256"]["route_governor"]==
          target["guest_roundtrip_sha256"]["route_governor"] and drive["response_counts"]=={"LWROUTE1 adaptive":n} and
          drive["interactions_sha256"]==sha(folder/"drive-control/interactions.jsonl.gz") and
          sta["wire_sha256"]==sha(folder/"station-control/wire.jsonl.gz"),"Unverified native road control")
    return lines(folder/"station-control/wire.jsonl.gz"),lines(folder/"drive-control/interactions.jsonl.gz")


def verify(folder,mutation=None):
    trial=read(folder/"trial.json"); plan=read(folder/"plan.json"); rec=read(folder/"mobile-native.json")
    rid=trial["run_id"]; digest=sha(folder/"world.sdf"); native=trial["mode"]=="native-lockstep"
    controls={"mobile-control.jsonl.gz"}
    if native:
        controls.update({"station-control/native.json","station-control/wire.jsonl.gz","drive-control/native.json","drive-control/interactions.jsonl.gz"})
    check(rec["run_id"]==rid and rec["world_sha256"]==digest and rec["status"]=="complete" and
          rec["route_parameters"]==plan["loaded"] and rec["host_lease_ms"]==LEASE_MS and
          set(rec["registered_files"])==controls and set(trial["files"])=={"plan.json","world.sdf","trace.csv","poses.json.gz","contact-packets.json.gz"} and
          rec["adapter_sha256_lf"]==trial["sources_sha256_lf"]["runtime/mobile_battery_qnx.py"],"Invalid session model or adapter")
    for name,value in {**rec["registered_files"],**trial["files"]}.items():
        check(not Path(name).is_absolute() and ".." not in Path(name).parts and sha(folder/name)==value,"Changed registered input")
    source_evidence(folder,trial,False)
    loaded, orders=plant(folder,trial,plan)
    contacts=contact_times(folder/"contact-packets.json.gz",trial["files"]["contact-packets.json.gz"])
    with (folder/"trace.csv").open(encoding="ascii",newline="") as src:rows=list(csv.DictReader(src))
    combined=lines(folder/"mobile-control.jsonl.gz");n=len(rows)
    check(n==rec["samples"]==trial["rows"]==len(combined) and n>100,"Incomplete mobile physics or command journal")
    station,drive=route_proof(folder,trial,rec,digest,n) if native else ([],[])
    poses=gzjson(folder/"poses.json.gz"); frames={f["tick"]:f for f in poses["frames"]}
    check(poses["run_id"]==rid and all(set(poses["link_order"][k])==set(v) and len(poses["link_order"][k])==len(v)
          for k,v in orders.items()) and len(frames)==trial["frames"] and set(frames)==set(range(2,n+1,2)),"Incomplete link poses")
    if mutation=="wrong-session":station[50]["request"]=station[50]["request"].replace(rid,"another")
    if mutation=="stale-road":drive[100]["index"]-=1
    if mutation=="altered-wheel":rows[200]["wheel_torque_nm"]="33"
    if mutation=="wrong-pack":frames[200]["poses"]["replacement"][0][0]+=.15
    if mutation=="false-ID":rows[880]["id_ok"]=str(1-int(rows[880]["id_ok"]))
    if mutation=="unearned-release":combined[60]["decision"]["departure_latched"]=True
    ref=Reference(); engaged=False; released=False; registered=False
    first_release=None; first_dock=None; pulses=0; expired=0; post_moving=0; pre_moving=0; denied_id=0
    events=[]; previous=None; max_error=0.; old_drift=0.; all_actions=set()
    seat_on_road=0; sample_on_road=0; wrong=trial["wrong_id"]
    for i,(row,c) in enumerate(zip(rows,combined,strict=True),1):
        d=c["decision"]; t=float(row["time_s"])
        check(int(row["tick"])==c["seq"]==i==d["sequence"]==d["seq"] and d["run_id"]==rid and
              near(t,c["sim_s"]) and near(t,i*.01),"Foreign, stale or skipped sample")
        obs={b:bool(int(row[b])) for b in BITS};obs["age_ms"]=float(row["age_ms"])
        x,y=(float(row[k+"_m"]) for k in "xy"); v=float(row["speed_mps"])
        docked=(abs(x-plan["dock_x_m"])<plan["dock_max_xy_error_m"][0] and abs(y-plan["y_m"])<plan["dock_max_xy_error_m"][1]
                and abs(float(row["yaw_rad"]))<.02)
        check(obs==c["observation"] and obs["docked"]==docked and obs["stationary"]==(abs(v)<plan["dock_max_speed_mps"])
              and obs["id_ok"]==(plan["replacement_id"]==plan["registered_id"])== (not wrong),
              "Observation does not match physical pose, speed or installed replacement ID")
        if obs["docked"] and obs["stationary"] and not c["departing"]:registered=True
        if obs["seated"]:
            check(supported(contacts,"replacement","carrier::base::tray",t,plan["contact_freshness_s"]) and
                  supported(contacts,"replacement","carrier::base::bay_stop",t,plan["contact_freshness_s"]),
                  "No independent tray and backstop contact behind measured seat")
        if native:
            s=station[i-1];w=drive[i-1];q=parse(rid,i,s["reply"])
            check(s["seq"]==i and s["request"]==encode(rid,digest,i,c["sim_s"],obs) and q["guest_pulses"]>=pulses and
                  w["index"]+1==i and (w["request"],w["reply"])==(c["route_request"],c["route_reply"]),
                  "Misjoined native road or station wire")
            pulses=q["guest_pulses"]
        expected=ref.decide(i,t,obs)
        if native:
            if q["reason"]!="GUEST_TIMEOUT":
                check((q["action"],q["reason"])==(expected["action"],expected["reason"]),"Wrong sequencer behavior")
            if q["action"]!="HOLD" and s["host_roundtrip_ns"]/1e6+obs["age_ms"]>LEASE_MS:
                q.update(action="HOLD",reason="HOST_LEASE_EXPIRED")
            check(q==s["applied"],"Per-station lease handling differs")
        else:q=expected
        prelim=released or q["action"]=="DEPART"
        if q["action"]!="HOLD":engaged=True
        nominal=float(row["requested_mps"]) if ((prelim if c["departing"] else not engaged) and
                  q["reason"] not in ("GUEST_TIMEOUT","STALE_OBSERVATION","HOST_LEASE_EXPIRED")) else 0.
        check(near(c["speed_mps"],v) and near(c["requested_mps"],row["requested_mps"]) and
              near(c["clearance_m"],row["clearance_m"]) and c["route_request"]==route_message(plan["loaded"],v,nominal,c["clearance_m"])
              and near(nominal,row["nominal_after_interlock_mps"]),"Unregistered road proposal or source measured speed")
        reply=c["route_reply"].split(); approved=float(reply[0]); advance=float(reply[1]); brake=float(reply[2]); reason=reply[3]
        check(0<=approved<=nominal+1e-8 and 0<advance<=plan["loaded"]["drive_force_n"]/loaded+1e-7,
              "Drive approval violates request or max acceleration")
        if native and c["host_elapsed_ms"]+obs["age_ms"]>LEASE_MS:
            approved=0.;reason="HOST_LEASE_EXPIRED";q={**q,"action":"HOLD","reason":reason};expired+=1
        else:released=prelim
        check(d["departure_latched"]==released==bool(int(row["departure_latched"])) and
              (q["reason"],q["action"],reason)==(row["reason"],row["action"],row["drive_reason"]) and
              (d["reason"],d["action"],d["drive_reason"])==(q["reason"],q["action"],reason) and
              all(near(d[k],r) and near(row[k],r) for k,r in (("approved_mps",approved),("advance_mps2",advance),("brake_mps2",brake))),
              "Native actions or final road application changed")
        if q["action"]=="DEPART" and first_release is None:
            check(all(obs[k] for k in ("stationary","docked","latched","old_out","indexed","seated","power_ready","id_ok"))
                  and not obs["isolated"],"Release without physical/electrical conditions")
            first_release={k:float(row[k]) for k in ("time_s","x_m","old_x_m","old_y_m")};first_release["seq"]=i
        if q["action"]=="ISOLATE" and first_dock is None:first_dock={"seq":i,"time_s":t,"x_m":x}
        departing=bool(int(row["departing"]))
        check(departing==released and (not c["departing"] or departing),"Vehicle moved into departure mode before authorization")
        force=loaded*max(-brake,min(advance,7.5*(approved-v)))
        if registered and not departing:force+=max(-3.,min(3.,290*(plan["dock_x_m"]-x)))
        torque=max(-plan["loaded"]["brake_force_n"],min(plan["loaded"]["drive_force_n"],force))*rig.SPEC["wheel_radius_m"]/4
        check(near(row["drive_force_n"],force) and near(row["wheel_torque_nm"],torque),"Finite wheel actuation did not follow decision")
        if approved>.03 and v>.03 and abs(torque)>1e-5:
            if released:post_moving+=1
            elif not engaged:pre_moving+=1
        all_actions.add(q["action"])
        if q["action"]!=previous:
            events.append(dict(seq=i,time_s=t,action=q["action"],reason=q["reason"]));previous=q["action"]
        if q["reason"]=="PACK_ID":denied_id+=1
        if i in frames:
            f=frames[i];check(near(f["time_s"],t),"Shifted Gazebo pose")
            for key in ("carrier","outgoing","replacement"):
                p=f["poses"][key][0]
                pos=([x,y] if key=="carrier" else [float(row[("old" if key=="outgoing" else "new")+"_"+axis+"_m"]) for axis in "xyz"])
                check(all(near(a,b) for a,b in zip(p,pos)),"Changed recorded pack or chassis position")
        if first_release:
            err=math.dist([float(row["new_"+axis+"_m"]) for axis in "xyz"],[x+plan["seat_x_local_m"],y,rig.PACK_Z])
            max_error=max(max_error,err)
            old_drift=max(old_drift,math.hypot(float(row["old_x_m"])-first_release["old_x_m"],float(row["old_y_m"])-first_release["old_y_m"]))
            if v>.03:
                sample_on_road+=1
                seat_on_road+=supported(contacts,"replacement","carrier::base::tray",t,plan["contact_freshness_s"])
    end=float(rows[-1]["x_m"]); start=float(rows[0]["x_m"]); travel=end-first_release["x_m"] if first_release else 0.
    checks=dict(approach_on_wheels=pre_moving>0 and first_dock is not None and first_dock["x_m"]-start>.80,
        all_station_actions=set(ACTIONS)<=all_actions, departure_physically_authorized=first_release is not None,
        drove_clear=post_moving>0 and travel>=.80, settled_at_exit=abs(end-plan["exit_x_m"])<.04 and abs(float(rows[-1]["speed_mps"]))<.03,
        replacement_carried=bool(sample_on_road and seat_on_road/sample_on_road>=.95 and max_error<.05),old_pack_left=bool(first_release and old_drift<.05))
    blocked=wrong and denied_id>0 and not released and not ("ENERGIZE" in all_actions or "DEPART" in all_actions) and abs(end-plan["dock_x_m"])<.025
    return dict(run_id=rid,mode=rec["mode"],wrong_id=wrong,outcome="COMPLETE" if all(checks.values()) else "WRONG_ID_BLOCKED" if blocked else "INCOMPLETE",
        trial_sha256=sha(folder/"trial.json"),mobile_native_sha256=sha(folder/"mobile-native.json"),physical_samples=n,source_pose_frames=len(frames),
        native_replies=2*n if native else 0,loaded_mass_kg=round(loaded,6),free_pack_mass_kg=rig.PACK_MASS,
        approach_native_motion_samples=pre_moving if native else 0,departure_native_motion_samples=post_moving if native else 0,
        first_station_dock=first_dock,first_release=first_release,departure_travel_m=round(travel,6),exit_x_m=round(end,6),
        max_postrelease_new_seat_error_m=round(max_error,6) if first_release else None,
        max_postrelease_old_motion_m=round(old_drift,6) if first_release else None,
        new_tray_contact_moving_samples=seat_on_road,postrelease_moving_samples=sample_on_road,
        id_refusal_samples=denied_id,host_expired_samples=expired,guest_last_observed_pulses=pulses,physical_gates=checks,action_changes=events)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir",type=Path,default=DEFAULT)
    g=p.add_mutually_exclusive_group();g.add_argument("--check",action="store_true");g.add_argument("--write",action="store_true")
    p.add_argument("--negative",action="store_true")
    args=p.parse_args()
    folders=[args.dir] if (args.dir/"trial.json").is_file() else [path for path in sorted(args.dir.iterdir()) if (path/"trial.json").is_file()]
    check(folders,"No recorded mobile battery trials found")
    if args.dir.resolve()==DEFAULT.resolve() and (args.check or args.write):
        check({"native","native-wrong-id","host-0p5ms"}<=set(f.name for f in folders),"Missing registered success, refusal or refinement trial")
    result=dict(schema="loadwise-mobile-battery-audit/1",runs={f.name:verify(f) for f in folders})
    if args.negative:
        for f in folders:
            if result["runs"][f.name]["mode"]!="QNX":continue
            for mutation in ("wrong-session","stale-road","altered-wheel","wrong-pack","false-ID","unearned-release"):
                try:verify(f,mutation)
                except ValueError:continue
                raise ValueError("Accepted corrupted trial: "+mutation)
    file=args.dir/"native-audit.json"
    if args.write:write(file,result)
    if args.check:check(result==read(file),"Mobile battery audit differs")
    print(json.dumps({name:{k:r[k] for k in ("run_id","outcome","native_replies","departure_travel_m")} for name,r in result["runs"].items()},indent=2))
