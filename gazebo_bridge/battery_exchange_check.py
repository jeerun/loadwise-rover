"""Independently check the loaded guides, bolt and actual replacement-to-stop contacts."""
import argparse
from bisect import bisect_right
import csv
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from gazebo_bridge.check_packing_passage import same_element
from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_check import check,contact_stamps,gzjson,source_evidence
from sim import battery_exchange as rig

FOLDER=rig.ROOT/"results/endurance-v2/battery-exchange"
AXES=("index_axis","withdraw","insert","unlock")
ORDER=("ISOLATE","UNLOCK","EXTRACT","INDEX","INSERT","LATCH","ENERGIZE","DEPART")


@lru_cache(maxsize=4)
def recorded(folder):
    trial=json.loads((folder/"trial.json").read_bytes());plan=json.loads((folder/"plan.json").read_bytes())
    for key,digest in trial["files"].items():
        check(hashlib.sha256((folder/key).read_bytes()).hexdigest()==digest,"Different physical fixture artifact "+key)
    source_evidence(folder,trial,False)
    actual=ET.parse(folder/"world.sdf").getroot()
    check(same_element(actual,ET.fromstring(rig.make_world(trial["step_s"]))) and
          plan["hall_sha256"]==hashlib.sha256(rig.HALL.read_bytes()).hexdigest(),"Station geometry or layout mismatch")
    packs=actual.find("world/model[@name='station']")
    for name in ("replacement","outgoing"):
        link=packs.find(f"link[@name='{name}']")
        check(float(link.findtext("inertial/mass"))==6.0 and tuple(map(float,link.findtext("collision/geometry/box/size").split()))==(.385,.24,.048),
              "Different original 6 kg pack")
    check(len(packs.findall("joint[@type='prismatic']"))==3 and actual.find("world/model[@name='dock_lock']/joint[@type='prismatic']") is not None,
          "Pack guides and independent lock must remain physical axes")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:rows=list(csv.DictReader(f))
    stream=gzjson(folder/"poses.json.gz")
    check(stream["run_id"]==trial["run_id"] and len(rows)==1800 and len(stream["frames"])==900 and stream["link_order"]==
          {"station":["base","shuttle","outgoing","replacement"],"dock_lock":["post","bolt"]},"Incorrect observed cohorts or clocks")
    pairs,count=contact_stamps(folder)
    contact=tuple(sorted(("dock_seat::backstop::solid","station::replacement::solid")))
    return trial,plan,rows,stream["frames"],pairs.get(contact,[]),count


def run(folder,mutation=None):
    trial,plan,rows,frames,hits,count=recorded(folder)
    if mutation=="no-seat":hits=[]
    if mutation=="false-release":rows=[{**r,"action":"DEPART"} if i==1 else r for i,r in enumerate(rows)]
    if mutation=="overshoot":rows=[{**r,"insert_effort":200.} if i==5 else r for i,r in enumerate(rows)]
    if mutation=="exchanged-identities":
        f=frames[-1];base,shuttle,old,fresh=f["poses"]["station"]
        frames=[*frames[:-1],{**f,"poses":{**f["poses"],"station":[base,shuttle,fresh,old]}}]
    mass,dim,z=rig.pack_spec()
    bx,by,_=rig.BASE;wrong=trial["wrong_id"]
    check((plan["pack_id"]["replacement"]!=plan["pack_id"]["registered_replacement"])==wrong and
          plan["pack_id"]["outgoing"]!=plan["pack_id"]["replacement"],"Pack identity discipline changed")
    starts={};phase_order=[];peak_speed={k:0. for k in AXES}
    previous=None;last=None
    for seq,r in enumerate(rows,1):
        t=float(r["time_s"]);act=r["action"]
        check(int(r["tick"])==seq and abs(t-seq*.01)<1e-7 and all(abs(float(r[k+"_effort"]))<=rig.CAPS[k]+1e-9 for k in AXES),
              "Torque/force or simulated sampling bound changed")
        if act!=last:
            starts.setdefault(act,t)
            if act!="HOLD":phase_order.append(act)
        for k in AXES:peak_speed[k]=max(peak_speed[k],abs(float(r[k+"_mps"])))
        if last==act=="HOLD":
            check(all(abs(float(previous[k+"_target"])-float(r[k+"_target"]))<1e-10 for k in AXES),
                  "A held motor target continued advancing")
        held={k:r[k]=="1" for k in ("docked","stationary","isolated","latched","old_out","indexed","seated","id_ok","power_ready")}
        check(held["docked"] and held["stationary"] and held["id_ok"]!=wrong,"Fixture presence/identity changed")
        if act in ("EXTRACT","INDEX","INSERT"):check(held["isolated"] and not held["latched"],"Motion without isolation and unlocked bolt")
        if act in ("INDEX","INSERT","LATCH","ENERGIZE","DEPART"):check(held["old_out"],"Drawer moved before spent pack stowed")
        if act in ("INSERT","LATCH","ENERGIZE","DEPART"):check(held["indexed"],"Slot moved before index aligned")
        if held["seated"]:
            stamp=float(r["seat_contact_s"]);idx=bisect_right(hits,stamp+1e-7)-1
            check(idx>=0 and abs(hits[idx]-stamp)<1e-7 and -.00001<=t-stamp<=plan["contact_age_limit_s"]+.000001,
                  "Unmeasured or stale seating contact")
        if act in ("LATCH","ENERGIZE","DEPART"):check(held["seated"] and held["id_ok"],"Invalid pack latched")
        if act in ("ENERGIZE","DEPART"):check(held["latched"] and float(r["unlock"])<=plan["max_closed_m"],"Energizing before mechanical lock")
        if act=="DEPART":check(not held["isolated"] and held["power_ready"],"Departure without supply feedback")
        if seq%2==0:
            frame=frames[seq//2-1];parts=frame["poses"]
            check(frame["tick"]==seq and abs(frame["time_s"]-t)<1e-8,"Different physical capture time")
            base,shuttle,old,fresh=parts["station"];post,bolt=parts["dock_lock"]
            check(all(len(p)==7 and all(math.isfinite(a) for a in p) and abs(sum(v*v for v in p[3:])-1)<1e-7
                      for p in (base,shuttle,old,fresh,post,bolt)),"Invalid constrained body pose")
            i=float(r["index_axis"]);e=float(r["withdraw"]);s=float(r["insert"]);l=float(r["unlock"])
            check(math.dist(base[:3],rig.BASE)<1e-8 and math.dist(post[:3],rig.BASE)<1e-8
                  and math.dist(shuttle[:3],(bx-i,by-rig.STROKE,.039))<3e-5
                  and math.dist(old[:3],(bx-i,by-e,z))<3e-5
                  and math.dist(fresh[:3],(bx+rig.PITCH-i,by-rig.STROKE+s,z))<3e-5
                  and math.dist(bolt[:3],(bx+.165,by-.135,.077+l))<3e-5,"Joint sensors and physical identities disagree")
            check(math.dist(fresh[:3],[float(r["replacement_"+k+"_m"]) for k in "xyz"])<1e-8 and
                  math.dist(old[:3],[float(r["outgoing_"+k+"_m"]) for k in "xyz"])<1e-8,"A pack was substituted")
        previous=r;last=act
    check(phase_order==list(ORDER[:5] if wrong else ORDER),"Different station operation order")
    for k in AXES:check(.05<peak_speed[k]<.30,"Nonphysical or absent guided axis travel")
    end=frames[-1]["poses"]["station"]
    seat_err=math.dist(end[3][:3],(bx,by,z))
    check(seat_err<=.002 and math.dist(end[2][:3],(bx-rig.PITCH,by-rig.STROKE,z))<=.002,"Separate packs did not reach their final slots")
    check(len(hits)>100 and min(hits)>=starts["INSERT"],"The replacement requires real seat contact after insertion")
    if wrong:
        check(all(r["action"]=="HOLD" and r["reason"]=="PACK_ID" and r["latched"]=="0" and r["isolated"]=="1" for r in rows[-50:]),
              "Wrong-ID station must end isolated, unlocked and held")
    else:
        check(all(r["action"]=="DEPART" for r in rows[-50:]),"Station release was not stable")
    return dict(run_id=trial["run_id"],mode=trial["mode"],outcome="WRONG_ID_HELD" if wrong else "DEPARTURE_PERMITTED",
                fixed_fixture=True,pack_mass_kg=mass,pack_ids=plan["pack_id"],control_samples=len(rows),pose_frames=len(frames),
                first_action_s=starts,first_replacement_to_backstop_s=min(hits),positive_seating_ticks=len(hits),contact_packets=count,
                final_replacement_center_m=end[3][:3],final_outgoing_center_m=end[2][:3],seat_error_m=seat_err,
                peak_axis_speed_mps=peak_speed,wrong_id_refusals=sum(r["reason"]=="PACK_ID" for r in rows))


def report(root):
    runs={name:run(root/name) for name in ("native","native-wrong-id","host-1ms","host-0p5ms")}
    native=runs["native"];fine=runs["host-0p5ms"]
    delta=abs(native["first_action_s"]["DEPART"]-fine["first_action_s"]["DEPART"])
    check(delta<=.1,"Smaller integration step changed permitted release by more than 100 ms")
    return dict(schema="loadwise-battery-exchange-audit/1",status="PASS",run_id=native["run_id"],runs=runs,
                fine_departure_difference_s=round(delta,6),registered_tolerance_s=.1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=FOLDER)
    group=p.add_mutually_exclusive_group(required=True);group.add_argument("--write",action="store_true");group.add_argument("--check",action="store_true")
    p.add_argument("--negative",action="store_true");args=p.parse_args();summary=report(args.root)
    if args.negative:
        for fault in ("no-seat","false-release","overshoot","exchanged-identities"):
            try:run(args.root/"native",fault)
            except ValueError:continue
            raise ValueError("Corruption accepted: "+fault)
    path=args.root/"report.json"
    if args.write:write(path,summary)
    elif summary!=json.loads(path.read_bytes()):raise ValueError("Battery fixture report changed")
    print(summary["status"],summary["run_id"],"fine release delta",summary["fine_departure_difference_s"])
