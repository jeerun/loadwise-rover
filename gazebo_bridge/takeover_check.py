"""Recompute takeover selection, physical labels, response bindings and shared-history checks offline."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.takeover_compare import make_pair,read,require,sha


def verify_trial(folder):
    m=read(folder/"mission.json")
    for file,key in (("trace.csv","trace_sha256"),("world.sdf","world_sha256"),("commands.json.gz","commands_sha256")):
        require(sha(folder/file)==m[key],"Modified "+str(folder/file))
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    with gzip.open(folder/"commands.json.gz","rt",encoding="ascii") as f:
        j=json.load(f)
    require(m["run_id"]==j["run_id"] and len(rows)*2==len(j["records"])==m["commands"],"Command journal mismatch")
    queued=[]
    delay=round(m["delay_s"]/m["control_step_s"])
    for i,r in enumerate(rows):
        speed,steer=j["records"][2*i:2*i+2]
        policy="adaptive" if m["activation_tick"] is not None and i>=m["activation_tick"] else "nominal"
        require(r["policy"]==policy and int(r["tick"])==i and math.isclose(float(r["time_s"]),i*m["control_step_s"]),
                "Wrong physical sample or policy")
        require(speed["tick"]==steer["tick"]==i and speed["request"].split()[:2]==["LWROUTE1",policy]
                and steer["request"].split()[:2]==["LWSTEER1",policy],"Missing command pair")
        route=speed["reply"].split()
        steering=steer["reply"].split()
        require(float(route[0])==float(r["issued_target_mps"]) and route[3]==r["issued_reason"] and
                float(steering[0])==float(r["curvature_1pm"]) and steering[1]==r["steer_reason"],"Decision/actuation disagrees")
        queued.append(route)
        active=queued[i-delay] if i>=delay else ["0","0","0","SETTLE","0"]
        require([float(r[k]) for k in ("target_mps","drive_limit_mps2","brake_limit_mps2")]==list(map(float,active[:3]))
                and r["reason"]==active[3] and (r["infeasible"]=="True")==bool(int(active[4])),"Freshness of delayed command mismatch")
        require(-float(active[2])*m["parameters"]["mass_kg"]-1e-8 <= float(r["force_n"]) <=
                float(active[1])*m["parameters"]["mass_kg"]+1e-8,"Wheel-force magnitude outside applied envelope")
    r=rows[-1]
    tilt=max(abs(float(r["roll_deg"])),abs(float(r["pitch_deg"])))
    clearance=float(r["clearance_m"])
    outcome=("rollover" if tilt>=60 else "line_crossing" if clearance<=0 else "docked" if 0<clearance<=.25
             and float(r["cross_track_m"])<=.25 and float(r["speed_mps"])<=.03 else "incomplete")
    require(m["outcome"]==outcome and m["terminal_s"]==float(r["time_s"]),"Terminal measurement label mismatch")
    return m


def verify(folder):
    search_path=folder/"search.json"
    search,plan=read(search_path),read(folder/"plan.json")
    require(search["started_utc"]>=plan["frozen_utc"] and search["plan_sha256"]==sha(folder/"plan.json"),"Missing frozen plan")
    world=folder.parent/"qnx_curved/raised_offset_adaptive_mission/world.sdf"
    norm_hash=hashlib.sha256(world.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    grid={}
    refs=0
    for row in search["trials"]:
        m=verify_trial(folder/row["directory"])
        require(m["run_id"]==row["run_id"] and m["outcome"]==row["outcome"] and
                m["plan_sha256"]==search["plan_sha256"] and m["world_sha256"]==norm_hash,"Search references wrong trial")
        refs+=m["commands"]
        if row["stage"] in ("coarse","refinement"):
            k=m["activation_tick"]
            require(k not in grid,"Duplicate unique schedule in search")
            grid[k]=m
    coarse=[r for r in search["trials"] if r["stage"]=="coarse"]
    require([r["activation_tick"] for r in coarse]==plan["coarse_ticks"],"Incomplete starting grid")
    eligible=[r for r in coarse if r["outcome"] in ("docked","rollover")]
    declared=set(plan["coarse_ticks"])
    for a,b in zip(eligible,eligible[1:]):
        if a["outcome"]=="docked" and b["outcome"]=="rollover":
            declared.update(range(a["activation_tick"]+1,b["activation_tick"]))
    require(set(grid)==declared,"Refinement differs from frozen plan")
    candidates=[(b-a,a,b) for a,m in grid.items() for b,n in grid.items() if a<b and m["outcome"]=="docked"
                and n["outcome"]=="rollover" and m["activation_observed"] and n["activation_observed"]]
    gap,early,late=min(candidates)
    require(search["selection"]==dict(gap_ticks=gap,earlier_tick=early,later_tick=late),"Selection mismatch")
    summary={}
    for name in ("host_pair.json","pair.json"):
        pair=read(folder/name)
        def path(descriptor): return folder/descriptor["directory"]
        extra=[path(r) for r in pair.get("intervening",[])]
        regenerated=make_pair(path(pair["earlier"]),path(pair["later"]),*[path(r) for r in pair["repeats"]],
                              folder/name,search_path,*extra)
        require(regenerated==pair,"Pair report cannot be reproduced")
        summary[name]=dict(verified=pair["common_prefix"]["verified"],producer=pair["producer"],
                           paired_transforms=pair["common_prefix"]["transforms_compared"])
    sensdir=folder/"sensitivity_1ms"
    sensitivity=read(sensdir/"sensitivity.json")
    require(sensitivity["plan_sha256"]==sha(sensdir/"plan.json"),"Sensitivity plan mismatch")
    for record in sensitivity["comparisons"]:
        k=record["activation_tick"]
        trial=sensdir/f"k{k:03}"
        primary=folder/"grid"/f"k{k:03}"
        m=verify_trial(trial)
        require(m["step_s"]==.001 and m["control_step_s"]==grid[k]["control_step_s"] and
                m["host_controller_sha256"]==grid[k]["host_controller_sha256"] and
                sha(trial/"mission.json")==record["secondary_mission_sha256"] and
                record["secondary_1ms"]["outcome"]==m["outcome"] and record["primary_2ms"]["outcome"]==grid[k]["outcome"] and
                record["unchanged_outcome"]==(m["outcome"]==grid[k]["outcome"]),"Sensitivity result mismatch")
        for case in (primary,trial):
            sdf=ET.fromstring((case/"world.sdf").read_bytes())
            sdf.find("./world/physics/max_step_size").text="STEP"
            require(hashlib.sha256(ET.tostring(sdf)).hexdigest()==record["normalized_world_sha256"],"Different sensitivity world")
    return dict(schema="loadwise-takeover-audit/1",unique_scheduled_ticks=len(grid),host_primary_runs=len(search["trials"]),
                host_primary_decisions_joined=refs,grid_outcomes=dict(Counter(m["outcome"] for m in grid.values())),
                selected_ticks=[early,late],pairs=summary,sensitivity_ticks=[r["activation_tick"] for r in sensitivity["comparisons"]],
                sensitivity_outcome_changes=sum(not r["unchanged_outcome"] for r in sensitivity["comparisons"]))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,default=ROOT/"results/takeover")
    ap.add_argument("--out",type=Path,help="Optional unused receipt path")
    args=ap.parse_args()
    result=json.dumps(verify(args.folder.resolve()),indent=2)+"\n"
    if args.out:
        with args.out.open("xb") as f:
            f.write(result.encode())
    print(result,end="")
