"""Reconstruct the measured PT1 terminal error and sampled support from Gazebo evidence."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean

from gazebo_bridge.check_scale_calibration import messages
from gazebo_bridge.west_parking import PERIOD, REST_S, SETTLE_S, SOURCES, reference
from gazebo_bridge.west_parking_world import (CARRIAGE_MASS, HEAD_MASS, OUT, ROUTES, TINE_MASS,
                                             local_solids, wheel_layout, world)
from scripts.provenance import source_sha256
from sim import shipping_west_route as west
from sim.ground_freight import rectangle, margin
from sim.square_rail import ROOT, read, require


REFERENCE_TOLERANCE = 1e-9  # metres and radians


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect(folder, expected_layout, expected_step):
    trial=read(folder/"trial.json")
    layout=trial["layout"]
    step=trial["solver_step_s"]
    require((layout,step)==(expected_layout,expected_step),"Trial directory has a different layout or solver step")
    source,commands=reference(layout)
    require(trial["qnx_run"]==source["run_id"] and trial["journal_sha256"]==source["log_sha256"]
            and trial["route_sha256"]==source["route_sha256"],"Wrong commissioning record")
    require(trial["source_sha256_lf"]=={n:source_sha256(ROOT/n) for n in SOURCES},"Source mismatch")
    for name in ("trace.csv.gz","contacts.json.gz","world.sdf"):
        require(sha((folder/name).read_bytes())==trial["files"][name],"Altered "+name)
    require(world(layout,step,commands[0][3:])==(folder/"world.sdf").read_bytes(),"Wrong generated world")
    require(trial["first_sequence"]==commands[0][0] and trial["last_sequence"]==commands[-1][0]
            and trial["mass_readback"]["load"]["mass_kg"]==23., "Wrong parking window or payload")
    masses=trial["mass_readback"]
    require(masses["base_kg"]==HEAD_MASS+CARRIAGE_MASS+2*TINE_MASS and
            all(abs(masses[tag]-data[-1])<1e-10 for tag,data in wheel_layout().items()) and
            abs(masses["load"]["world_force_n"][2]+23.*9.80665)<1e-7, "Imported body mass or weight mismatch")
    with gzip.open(folder/"trace.csv.gz","rt",encoding="ascii") as stream:
        rows=[{k:float(v) if k!="nearest_fixed" else v for k,v in row.items()} for row in csv.DictReader(stream)]
    f=read(west.GROUND)
    fixed=local_solids(layout)
    expected_end=SETTLE_S+len(commands)*PERIOD+REST_S
    require(abs(rows[-1]["time_s"]-expected_end)<1e-6 and rows[0]["time_s"]==0 and
            all(abs(b["time_s"]-a["time_s"]-PERIOD)<1e-5 for a,b in zip(rows,rows[1:])),
            "Incomplete simulated time series")
    clearance=[]
    slip=[]
    for row in rows:
        t=row["time_s"]
        idx=max(0,min(len(commands)-1,(round(t/step)-round(SETTLE_S/step))//round(PERIOD/step)))
        seq,speed,k,rx,ry,ra=commands[idx]
        if t<SETTLE_S or t>=expected_end-REST_S-1e-8:
            speed=0.
        # The reference pose is recomputed here with math.sin and math.cos (sim.shipping_west_route.step).
        # The trace was written on Windows, and glibc differs in the last bit: the first GitHub run on
        # Ubuntu (run 46704224279, 2026-12-01) stopped on the exact comparison. Sequence, speed and
        # curvature come from the journal and the stored route and stay exact.
        require(row["seq"]==seq and (row["command_mps"],row["curve_inv_m"])==(speed,k)
                and max(abs(row["reference_x_m"]-rx),abs(row["reference_y_m"]-ry),
                        abs(row["reference_yaw_rad"]-ra))<=REFERENCE_TOLERANCE,
                "Measured pose associated with wrong source request")
        x,y,a=row["x_m"],row["y_m"],row["yaw_rad"]
        lx,ly=row["pallet_x_m"],row["pallet_y_m"]
        hulls=(rectangle(x,y,f["vehicle"]["length_m"],f["vehicle"]["width_m"],a),
               rectangle(lx,ly,*f["load"]["size_m"][:2],row["pallet_yaw_rad"]))
        gap,key=min((margin(h,b),key) for h in hulls for key,b in fixed.items())
        require(abs(gap-row["fixed_gap_m"])<1e-9 and key==row["nearest_fixed"], "Incorrect envelope clearance")
        clearance.append(gap)
        off_x,off_y=f["load"]["offset_xy_m"]
        slip.append(math.hypot(lx-x-off_x*math.cos(a)+off_y*math.sin(a),
                               ly-y-off_x*math.sin(a)-off_y*math.cos(a)))
    first,last=rows[0],rows[-1]
    dest=read(ROUTES[layout])["west_pose"]
    xy_error=math.hypot(last["x_m"]-dest[0],last["y_m"]-dest[1])
    heading=abs(math.degrees(math.remainder(last["yaw_rad"]-dest[2],2*math.pi)))
    sensors={tuple(sorted(("pt1::wheel_"+t+"::tire","apron::fixed::surface"))):t for t in wheel_layout()}
    for side in ("left","right"):
        sensors[tuple(sorted(("pt1::base::tine_"+side,"freight::secured_unit::pallet_deck")))]="tine_"+side
    forces={k:{} for k in sensors.values()}
    other=Counter()
    with gzip.open(folder/"contacts.json.gz","rt",encoding="ascii") as stream:
        for packet in json.load(stream):
            for t,names,wrench in messages(base64.b64decode(packet,validate=True)):
                if t<SETTLE_S:
                    continue
                pair=tuple(sorted(names))
                channel=sensors.get(pair)
                if channel is None:
                    other[" / ".join(pair)]+=1
                    continue
                require(wrench and len(wrench)==2 and abs(sum(wrench))<1e-5,"Unbalanced Gazebo reaction")
                forces[channel][round(t,6)]=abs(wrench[0])
    require(all(forces.values()),"Missing instrumented contact channel")
    contact={}
    for key,vals in forces.items():
        active=sorted(t for t,v in vals.items() if v>1.)
        times=[SETTLE_S,*active,expected_end]
        contact[key]=dict(samples_above_1n=len(active),min_abs_vertical_n=round(min(vals.values()),4),
                          mean_abs_vertical_n=round(mean(vals.values()),3),
                          longest_gap_between_positive_witnesses_s=round(max(b-a for a,b in zip(times,times[1:])),6))
    return dict(run_id=trial["run_id"],qnx_source=trial["qnx_run"],step_s=step,
        recorded_qnx_ticks=len(commands),duration_after_release_s=round(expected_end-SETTLE_S,3),
        position_error_m=round(xy_error,6),heading_error_deg=round(heading,5),
        net_turn_deg=round(math.degrees(math.remainder(last["yaw_rad"]-first["yaw_rad"],2*math.pi)),6),
        max_heading_excursion_deg=round(max(abs(math.degrees(math.remainder(row["yaw_rad"]-first["yaw_rad"],2*math.pi))) for row in rows),6),
        final_speed_mps=round(last["speed_mps"],6),min_sampled_envelope_gap_m=round(min(clearance),6),
        max_pallet_relative_xy_error_m=round(max(slip),6),max_abs_roll_deg=round(max(abs(math.degrees(r["roll_rad"])) for r in rows),6),
        other_contact_pairs=dict(other),supports=contact,
        position_tolerance_m=f["control"]["berth_tolerance_m"],stopped_tolerance_mps=f["control"]["stopped_tolerance_mps"],
        staging_result=("outside_registered_position_tolerance" if xy_error>f["control"]["berth_tolerance_m"]
                        else "above_stopped_speed" if last["speed_mps"]>f["control"]["stopped_tolerance_mps"]
                        else "position_and_speed_met_fork_heading_unqualified"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    g=parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--check",action="store_true")
    g.add_argument("--write",action="store_true")
    parser.add_argument("--base",type=Path,default=OUT)
    parser.add_argument("--negative",action="store_true",help="Exercise crossed layout, timestep and imported mass")
    args=parser.parse_args()
    runs={}
    for layout in ROUTES:
        for resolution,step in (("1ms",.001),("0p5ms",.0005)):
            name=layout+"-"+resolution
            runs[name]=inspect(args.base/name,layout,step)
            print(name,runs[name]["heading_error_deg"],"deg error;",runs[name]["position_error_m"],"m error",flush=True)
    require(len({r["run_id"] for r in runs.values()})==4,"Mismatched trial identities")
    data=dict(schema="loadwise-pt1-parking-comparison/1",runs=runs)
    path=args.base/"report.json"
    if args.check:
        require(data==read(path),"Stale parking comparison")
    else:
        path.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8",newline="\n")
    if args.negative:
        original=args.base/"baseline-1ms"
        with tempfile.TemporaryDirectory() as tmp:
            wrong=Path(tmp)/"wrong-mass"
            shutil.copytree(original,wrong)
            changed=read(wrong/"trial.json")
            changed["mass_readback"]["fl"]+=.1
            (wrong/"trial.json").write_text(json.dumps(changed),encoding="utf-8")
            for folder,layout,step,reason in ((original,"alternative",.001,"different layout or solver step"),
                    (original,"baseline",.0005,"different layout or solver step"),
                    (wrong,"baseline",.001,"Imported body mass or weight mismatch")):
                try:
                    inspect(folder,layout,step)
                except ValueError as exc:
                    require(reason in str(exc),"Negative probe failed for an unrelated reason")
                else:
                    raise ValueError("Accepted crossed layout, timestep or imported mass")
        print("Rejected crossed layout, timestep and imported mass")


if __name__=="__main__":
    main()
