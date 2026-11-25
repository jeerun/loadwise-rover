"""Reconstruct industrial pickup outcomes from raw solver contact packets, free-body poses and QNX replies."""
import argparse
import base64
import gzip
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_scout_place import bounds
from gazebo_bridge.crossing_contacts import decode
from runtime.scout_industrial_qnx import physical, verify
from runtime.scout_pivot_qnx import read, require, rows, store
from runtime.target_proof import sha
from scripts.evidence_compare import check_record

BASE=ROOT/"results/scout-industrial-grip"


def audit_trial(folder,plan):
    receipt,plant=physical(folder)
    controls=rows(folder/"control.ndjson.gz");frames=rows(folder/"frames.ndjson.gz")
    geometry=read(folder/"geometry.json")
    types={v["name"]:v for v in geometry["links"]}
    dimensions=lambda entry:(entry["pose"][:3],entry["size"])
    parcel=dimensions(next(v for v in types["specimen"]["visuals"] if v["name"]=="loose"))
    table=dimensions(next(v for v in types["source"]["visuals"] if v["name"]=="support"))
    world=ET.fromstring((folder/"world.sdf").read_bytes()).find("world")
    cargo=world.find("model[@name='specimen']")
    require(cargo.findtext("static","false")=="false" and not cargo.findall("joint") and
            not any("specimen" in (j.findtext(end) or "") for j in world.iter("joint") for end in ("parent","child")),
            "Parcel is not free")
    require(plant.masses["specimen"]==1.0 and geometry["world_sha256"]==receipt["recorded_sha256"]["world.sdf"],
            "Different physical load or geometry")
    raw=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
    seen={}
    dt=receipt["step_s"]
    ticks=lambda t:round(t/dt)
    for encoded in raw:
        for ev in decode(base64.b64decode(encoded,validate=True)):
            if not ev["points"]:continue
            names=tuple(sorted(ev[k]["name"] for k in ("collision1","collision2")))
            if "specimen::specimen::loose" in names:
                seen.setdefault(names,set()).add(ticks(ev["sim_s"]))
    sides={s:{t for pair,ts in seen.items() if any("::pad_"+s+"::" in n for n in pair) for t in ts} for s in ("l","r")}
    source={t for pair,ts in seen.items() if "source_table::source::support" in pair for t in ts}
    floor={t for pair,ts in seen.items() if any(n.startswith("ground::") for n in pair) for t in ts}
    recorded=json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes()))
    calculated={" | ".join(pair):sorted(ts) for pair,ts in seen.items()}
    require(calculated=={k:sorted(ticks(t) for t in v) for k,v in recorded.items() if "specimen::specimen::loose" in k},
            "Compacted specimen contacts disagree with original solver packets")
    low,high=plan["hold_window_s"]
    held=[s for s in controls if low<=s["time_s"]<=high]
    ended=[s for s in controls if plan["return_window_s"][0]<=s["time_s"]<=plan["return_window_s"][1]]
    fractions={s:sum(ticks(r["time_s"]) in sides[s] for r in held)/len(held) for s in ("l","r")}
    returned=sum(ticks(r["time_s"]) in source and all(ticks(r["time_s"]) not in v for v in sides.values()) for r in ended)/len(ended)
    clearances=[];positions=[]
    for i,frame in enumerate(frames,1):
        require(frame["seq"]==i and frame["session_id"]==receipt["run_id"],"Frame identity or order differs")
        poses=dict(zip(frame["links"],frame["poses"],strict=True))
        c=bounds(poses["specimen"],parcel)[2][0]-bounds(poses["source"],table)[2][1]
        ctl=controls[round(frame["time_s"]/.01)-1]
        require(abs(c-ctl["clearance_m"])<1e-9 and frame["telemetry"]["wheel_torque_nm"]==ctl["wheel_torque_nm"],
                "Measured free-body pose does not meet its corresponding clearance/command")
        if low<=frame["time_s"]<=high:clearances.append(c)
        positions.append(sum(poses[k][0] for k in ("left","right"))/2)
    min_gap=min(s["clearance_m"] for s in held);pitch=max(abs(s["pitch_deg"]) for s in controls)
    g=dict(bilateral=min(fractions.values())>=plan["min_contact_fraction"],unsupported=not any(ticks(low)<=t<=ticks(high) for t in source),
           lifted=min_gap>=plan["minimum_hold_clearance_m"],balanced=pitch<=plan["max_pitch_deg"],
           returned=returned>=plan["min_contact_fraction"],floor_clear=not floor,
           wheel_contact_geometry=max(s["wheel_gap_m"] for s in controls)<=plan["max_wheel_gap_m"])
    require(g==receipt["gate"] and fractions==receipt["hold_contact_fraction"] and
            min_gap==receipt["minimum_hold_clearance_m"] and pitch==receipt["peak_pitch_deg"] and
            abs(min(clearances)-min_gap)<=.0002,"Independent physics reconstruction differs")
    return dict(run_id=receipt["run_id"],step_s=dt,frames=len(frames),physics_ticks=round(plan["horizon_s"]/dt),
                controls=len(controls),source_sdf_sha256=geometry["world_sha256"],mass_kg=plant.mechanics["unloaded_mass_kg"],
                specimen_kg=plant.masses["specimen"],packet_count=len(raw),specimen_contacts={k:len(v) for k,v in sorted(calculated.items())},
                bilateral_first_s=min(sides["l"]&sides["r"])*dt,
                last_source_before_hold_s=max(t for t in source if t<ticks(low))*dt,
                first_return_after_hold_s=min(t for t in source if t>ticks(high))*dt,
                minimum_hold_clearance_m=min_gap,minimum_from_25hz_poses_m=min(clearances),maximum_pitch_deg=pitch,
                hold_contact_fraction=fractions,returned_contact_fraction=returned,
                axle_displacement_range_m=[min(positions),max(positions)],
                measured_axle_velocity_range_mps=[min(s["axle_vx_mps"] for s in controls),max(s["axle_vx_mps"] for s in controls)],
                peak_abs_wheel_torque_nm=max(abs(s["wheel_torque_nm"]) for s in controls),
                gate=g,receipt_sha256=sha(folder/"receipt.json"))


def build():
    plan=read(BASE/"plan.json")
    results={k:audit_trial(BASE/k,plan) for k in ("host-1ms","host-fine","native/motion")}
    guest=verify(BASE/"native")
    baseline,fine,native=(results[k] for k in ("host-1ms","host-fine","native/motion"))
    require(len({i["run_id"] for i in results.values()})==3 and baseline["step_s"]==native["step_s"]==.001 and
            fine["step_s"]==.0005 and baseline["source_sdf_sha256"]==native["source_sdf_sha256"] and
            guest["run_id"]==native["run_id"],"The comparison requires three independent, correctly matched runs")
    deltas={k:abs(fine[v]-baseline[v]) for k,v in (("clearance_m","minimum_hold_clearance_m"),("peak_pitch_deg","maximum_pitch_deg"))}
    tolerances=plan["timestep_tolerances"]
    require(all(deltas[k]<=tolerances[k] for k in deltas) and baseline["gate"]==fine["gate"]==native["gate"],"Finer-step gates disagree")
    return dict(schema="loadwise-industrial-grip-audit/1",plan_sha256=sha(BASE/"plan.json"),trials=results,
                finer_step_absolute_difference=deltas,native=guest,passed=all(all(t["gate"].values()) for t in results.values()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    options=parser.parse_args()
    report=build();dest=BASE/"audit.json"
    if options.write:store(dest,report)
    else:check_record(read(dest),report)
    print(json.dumps({"passed":report["passed"],"trials":len(report["trials"]),"native":report["native"],
                      "finer_step_difference":report["finer_step_absolute_difference"]}))
