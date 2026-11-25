"""Audit both transfer timesteps and the open-jaw control from Gazebo's raw contact data."""
import argparse
import base64
import gzip
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.industrial_floor_course import pairs,load_rows
from gazebo_bridge.shoulder_transfer import DEST,ROOT,SOURCES,digest,evaluate,save
from scripts.recorded_source import source_matches
from sim.shoulder_transfer import MODEL,PLAN,world_sdf


def replay(folder,raw_check):
    receipt=json.loads((folder/"receipt.json").read_bytes())
    assert receipt["model"]==MODEL and receipt["mode"]=="HOST REFERENCE"
    assert receipt["plan_sha256"]==digest(DEST/"plan.json")
    hashes = receipt["source_sha256_lf"]
    assert set(hashes) == set(SOURCES) and all(source_matches(ROOT/k, h) for k,h in hashes.items())
    assert receipt["files_sha256"]=={p.name:digest(p) for p in folder.iterdir() if p.is_file() and p.name!="receipt.json"}
    world=(folder/"world.sdf").read_bytes()
    assert world==world_sdf(receipt["timestep_s"])
    root=ET.fromstring(world)
    assert float(root.findtext("world/model[@name='specimen']/link/inertial/mass"))==PLAN["mass_kg"]
    assert not root.findall("world/joint") and not root.findall("world/model[@name='specimen']/joint")
    frames=load_rows(folder/"frames.ndjson.gz");controls=load_rows(folder/"control.ndjson.gz")
    hits=json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes()))
    if raw_check:
        raw=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
        decoded=(event for packet in raw for event in decode(base64.b64decode(packet,validate=True)))
        assert pairs(decoded)==hits
    required={k:{t for pair,ts in hits.items() if set(pair.split(" | "))=={other,"specimen::specimen::loose"} for t in ts}
              for k,other in {"source_contact":"source_table::source::support","receiver_contact":PLAN["receiver_selection"],
                        "left_pad":"balance_scout::pad_l::face","right_pad":"balance_scout::pad_r::face"}.items()}
    case_pairs={pair for pair in hits if "specimen::" in pair}
    detected_other={t for pair in case_pairs for t in hits[pair]
                    if not any(key in pair for key in ("source_table::source::support",PLAN["receiver_selection"],
                               "balance_scout::pad_l::face","balance_scout::pad_r::face"))}
    assert not detected_other,"The cargo touched an unregistered supporting object."
    gates,metrics=evaluate(controls,hits)
    assert metrics==receipt["metrics"] and gates==receipt["gates"] and all(gates.values())==(receipt["status"]=="PASS")
    assert len(controls)==2700 and len(frames)==675
    rows=[]
    for i,frame in enumerate(frames):
        t=round(frame["time_s"],6)
        assert t==round((i+1)*.04,6) and frame["seq"]==i+1 and frame["session_id"]==receipt["run_id"]
        actual=dict(zip(frame["links"],frame["poses"],strict=True))
        case=actual["specimen"]
        obs=controls[(i+1)*4-1]
        assert frame["telemetry"]["case_xyz_m"]==case[:3] and abs(obs["time_s"]-t)<1e-8
        assert abs(obs["axle_x_m"]-.5*(actual["left"][0]+actual["right"][0]))<1e-10
        assert abs(obs["wheel_torque_nm"])<=receipt["plant"]["per_wheel_effort_limit_nm"]
        for key in ("body","left","right","specimen","receiver","source"):
            assert all(math.isfinite(v) for v in actual[key]) and abs(math.hypot(*actual[key][3:])-1.)<1e-7
        rows.append(dict(seq=frame["seq"],time_s=t,axle_x_m=obs["axle_x_m"],body_z_m=actual["body"][2],
                         case_xyz_m=case[:3],case_clearance_m=obs["case_clearance_m"],pitch_deg=obs["pitch_deg"],
                         lift_fraction=obs["lift_fraction"],grip_fraction=obs["grip_fraction"],
                         **{k:t in v for k,v in required.items()}))
    return receipt,rows


def review(base,raw):
    assert json.loads((base/"plan.json").read_bytes())==PLAN
    primary,rows=replay(base/"host-1ms",raw);fine,_=replay(base/"host-0p5ms",raw);opened,baseline=replay(base/"open-1ms",raw)
    assert primary["policy"]==fine["policy"]=="opposed-grip" and opened["policy"]=="open-gripper"
    assert primary["status"]==fine["status"]=="PASS" and opened["status"]=="FAIL"
    assert not any(r["left_pad"] and r["right_pad"] for r in baseline) and all(r["source_contact"] for r in baseline[-25:])
    assert all(primary["gates"].values()) and all(fine["gates"].values())
    diffs={k:abs(fine["metrics"][k]-primary["metrics"][k]) for k in ("case_transport_m","min_carry_clearance_m","axle_transport_m")}
    assert all(v<=PLAN["repeat_tolerance_m"] for v in diffs.values())
    def short(record,folder):
        return dict(run_id=record["run_id"],folder=folder,receipt_sha256=digest(base/folder/"receipt.json"),status=record["status"],
                    timestep_s=record["timestep_s"],gates=record["gates"],metrics=record["metrics"])
    return dict(schema="loadwise-shoulder-transfer-review/1",run_id=primary["run_id"],mode=primary["mode"],mass_kg=PLAN["mass_kg"],
                model=MODEL,source_x_m=PLAN["source_center_x_m"],receiver_x_m=PLAN["receiver_center_x_m"],
                support_z_m=PLAN["station_top_m"],receiver_span_x_m=.47,source_span_x_m=.47,source=short(primary,"host-1ms"),
                repeat=short(fine,"host-0p5ms"),open_control=short(opened,"open-1ms"),timestep_difference_m=diffs,
                plan_sha256=primary["plan_sha256"],frames=rows,contact_sampling="Positive Gazebo contact at each exact displayed 25 Hz instant; 100 Hz control observations and full raw packets available.",
                actuation="Host finite wheel torques and ten bounded shoulder, deck, elbow, wrist and clamp actuators.",
                case_size_m=[.135,.1275,.100])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--folder",type=Path,default=DEST)
    p.add_argument("--write",action="store_true");p.add_argument("--raw",action="store_true")
    a=p.parse_args();data=review(a.folder,a.raw);out=a.folder/"review.json"
    if a.write:out.write_text(json.dumps(data,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8",newline="\n")
    else:assert json.loads(out.read_bytes())==data
    print(json.dumps({k:data[k] for k in ("run_id","mode","mass_kg","timestep_difference_m")}))
