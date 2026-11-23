"""Audit the measured balance and grip response of six independently weighed factory payload runs."""
import argparse
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import statistics
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import entity,fields,stamp
from scripts.provenance import source_sha256
from sim.scout_floor_handling import PLAN as HANDLING,handling_world
from sim.scout_scale import set_payload_mass

BASE=ROOT/"results/scout-live/payload-weights"
STUDY=json.loads((BASE/"plan.json").read_bytes())
SOURCE="source_table::source::support"
RECEIVER="receiving_table::receiver::support"
ITEM="specimen::specimen::loose"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def archive(source,destination):
    record=json.loads((source/"handling.json").read_bytes())
    assert record["high_rate_samples"]==3850 and record["status"]=="complete"
    destination.mkdir(parents=True,exist_ok=False)
    for name,digest in record["artifact_sha256"].items():
        data=(source/name).read_bytes()
        assert sha(data)==digest,name
        if name=="frames.ndjson":
            (destination/(name+".gz")).write_bytes(gzip.compress(data,mtime=0))
        else:
            shutil.copyfile(source/name,destination/name)
    shutil.copyfile(source/"handling.json",destination/"handling.json")


def contacts(blob,step):
    """Named physical contact and independent resultant force on the specimen during closure."""
    final_support={}; final_times=set(); wall_hits=0; grip_reaction=0.; source_events=set()
    closure_start=3.55
    for encoded in json.loads(gzip.decompress(blob)):
        packet=base64.b64decode(encoded,validate=True)
        for field,contact in fields(packet):
            if field!=2:
                continue
            entries=list(fields(contact)); record=dict(entries)
            a,b=(entity(record[i])["name"] for i in (2,3))
            t=stamp(record.get(1,b""))
            if t is None or t>38.5+1e-9:
                continue
            if (a.startswith(("north_wall::","south_wall::")) and b.startswith(("balance_scout::","specimen::"))) or (
                b.startswith(("north_wall::","south_wall::")) and a.startswith(("balance_scout::","specimen::"))):
                wall_hits+=1
            if a!=ITEM and b!=ITEM:
                continue
            other=b if a==ITEM else a
            tick=round(t/step)
            if .3<=t<=.8 and other==SOURCE:
                source_events.add(tick)
            if 36.5-1e-9<=t<=38.4+1e-9:
                final_times.add(tick)
                final_support.setdefault(tick,set()).add(other)
            if not closure_start<=t<=4.6 or not other.startswith("balance_scout::pad_"):
                continue
            total=[0.,0.,0.]
            side=6 if a==ITEM else 7
            for tag,w in entries:
                if tag!=7:
                    continue
                both=dict(fields(w)); wrench=dict(fields(both[side]))
                vector=dict(fields(wrench.get(2,b"")))
                for i in range(3):
                    total[i]+=struct.unpack("<d",vector.get(i+2,bytes(8)))[0]
            grip_reaction=max(grip_reaction,math.sqrt(sum(x*x for x in total)))
    ticks=round((38.4-36.5)/step)+1
    return {"max_single_pad_collision_resultant_n":grip_reaction,
            "initial_source_contact_ticks":len(source_events),
            "receiver_only_fraction_of_final_solver_ticks":sum(v=={RECEIVER} for v in final_support.values())/ticks,
            "final_contact_coverage_fraction":len(final_times)/ticks,"wall_contact_records":wall_hits}


def evaluate(folder,grams,step):
    record=json.loads((folder/"handling.json").read_bytes())
    assert record["configured_specimen_mass_g"]==grams and record["step_s"]==step
    assert record["base_plan_sha256_lf"]==source_sha256(HANDLING)
    assert record["mass_study_sha256_lf"]==source_sha256(BASE/"plan.json")
    for name,value in record["source_sha256_lf"].items():
        assert source_sha256(ROOT/name)==value,name
    for name,value in record["artifact_sha256"].items():
        data=(folder/name).read_bytes() if name!="frames.ndjson" else gzip.decompress((folder/(name+".gz")).read_bytes())
        assert sha(data)==value,name
    assert (folder/"world.sdf").read_bytes()==set_payload_mass(handling_world(step),grams)
    receipt=json.loads((folder/"receipt.json").read_bytes());scale=json.loads((folder/"scale.json").read_bytes())
    assert receipt["session_id"]==record["session_id"] and receipt["physical_samples"]==964
    frames=[json.loads(line) for line in gzip.open(folder/"control.ndjson.gz","rb")]
    assert [round(f["time_s"]*100) for f in frames]==list(range(1,3851))
    frames_by_tick={round(f["time_s"]*100):f for f in frames}
    live=list(map(json.loads,gzip.decompress((folder/"frames.ndjson.gz").read_bytes()).splitlines()))
    for f in live:
        exact=frames_by_tick[round(f["time_s"]*100)]
        assert f["poses"]==exact["poses"] and f["links"]==exact["links"] and f["telemetry"]==exact["telemetry"]
    names=frames[0]["links"]
    assert all(f["links"]==names for f in frames)
    body,left,right,item=(names.index(k) for k in ("body","left","right","specimen"))
    lift=[f for f in frames if 4.6-1e-10<=f["time_s"]<=5.6+1e-10]
    assert len(lift)==101 and all(f["telemetry"]["target_vx_mps"]==0 and f["telemetry"]["target_x_m"]==0 for f in lift)
    x=lambda f:(f["poses"][left][0]+f["poses"][right][0])/2
    axial=[x(f) for f in lift]; diff=[b-a for a,b in zip(axial,axial[1:])]
    pitch=[]; torques=[]; encoder={}
    for f in lift:
        qx,qy,qz,qw=f["poses"][body][3:]
        angle=math.degrees(math.asin(max(-1,min(1.,2*(qw*qy-qz*qx)))))
        assert abs(angle-f["telemetry"]["pitch_deg"])<=1e-7
        pitch.append(angle)
        for s in ("left","right"):
            torques.append(f["telemetry"][s+"_torque_nm"])
    for side in ("left","right"):
        q=[f["telemetry"][side+"_angle_rad"] for f in lift]
        delta=[b-a for a,b in zip(q,q[1:])]
        encoder[side]={"forward_rad":sum(max(d,0.) for d in delta),"reverse_rad":-sum(min(d,0.) for d in delta)}
    xobj=lambda f:f["poses"][item][0]
    initial=xobj(frames[0]);end=frames[-1];final=xobj(end)
    in_gate=[f for f in frames if .27<=xobj(f)<=.87]
    crossed=any(xobj(f)>=.87 for f in frames)
    grip=[abs(f["telemetry"]["closure_"+side+"_force_n"]) for f in lift for side in ("l","r")]
    physical=contacts((folder/"contact-packets.json.gz").read_bytes(),step)
    weighed=next((f["time_s"] for f in frames if f["telemetry"]["scale_status"]=="weighed"),None)
    assert weighed is not None and weighed<3.55 and scale["scale_status"]=="weighed"
    assert abs(statistics.median(row[1] for row in scale["reaction_n_by_sim_s"])*1000/scale["gravity_mps2"]-scale["scale_mass_g"])<=1e-10
    measured=scale["scale_mass_g"]; force=scale["scale_force_n"]
    return {"session_id":record["session_id"],"configured_g":grams,"step_s":step,"measured_g":measured,"measured_support_n":force,
            "weighed_at_s":weighed,"scale_unique_samples":scale["scale_samples"],"control_samples":len(frames),
            "lift":{"pitch_rms_deg":math.sqrt(statistics.mean(i*i for i in pitch)),"peak_abs_pitch_deg":max(map(abs,pitch)),
                    "axle_net_mm":1000*(axial[-1]-axial[0]),"axle_forward_mm":sum(max(i,0.) for i in diff)*1000,
                    "axle_reverse_mm":-sum(min(i,0.) for i in diff)*1000,"wheel_encoder":encoder,
                    "wheel_torque_rms_mnm":1000*math.sqrt(statistics.mean(t*t for t in torques)),
                    "wheel_torque_peak_mnm":1000*max(map(abs,torques)),"commanded_grip_force_peak_n":max(grip),
                    "specimen_net_z_mm":1000*(lift[-1]["poses"][item][2]-lift[0]["poses"][item][2])},
            "contacts":physical,"specimen_dx_m":final-initial,"specimen_final_xyz_m":end["poses"][item][:3],
            "specimen_reached_gate_exit":crossed,"minimum_in_gate_bottom_above_source_mm":
                min((1000*(f["telemetry"]["obj_low_m"]-f["telemetry"]["source_top_m"]) for f in in_gate),default=None),
            "receiver_supported":physical["receiver_only_fraction_of_final_solver_ticks"]>=.9}


def compare(actual,stored):
    if isinstance(actual,dict):
        assert actual.keys()==stored.keys()
        for k,v in actual.items():
            compare(v,stored[k])
    elif isinstance(actual,float):
        assert math.isclose(actual,stored,rel_tol=1e-11,abs_tol=1e-12)
    else:
        assert actual==stored


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    results={"schema":"loadwise-factory-weighed-response/1","runs":{}}
    for g in STUDY["configured_masses_g"]:
        for step in STUDY["steps_s"]:
            name=f"{g}g-{round(step*1000)}ms"
            row=evaluate(BASE/name,g,step)
            results["runs"][name]=row
            print(name,row["measured_g"],row["lift"]["pitch_rms_deg"],row["lift"]["axle_net_mm"],row["receiver_supported"])
    reported=BASE/"audit.json"
    if args.write:
        reported.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
    compare(results,json.loads(reported.read_bytes()))
