"""Recompute the two-wheel moving-trolley comparison using link poses and Gazebo contact messages."""
import argparse
import base64
import collections
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from scripts.provenance import source_sha256
from sim.scout_floor_scene import world_bytes

BASE=ROOT/"results/scout-live/crossing"
CRITERIA=json.loads((BASE.parent/"crossing-plan.json").read_bytes())["criteria"]
DISPATCH=json.loads((ROOT/"results/balance-scout/dispatch-plan.json").read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def evaluate(directory):
    receipt=json.loads((directory/"receipt.json").read_bytes())
    contacts=json.loads((directory/"crossing_contacts.json").read_bytes())
    raw=gzip.decompress((directory/"frames.ndjson.gz").read_bytes())
    frames=list(map(json.loads,raw.splitlines()))
    step=receipt["step_s"]; mode=receipt["case"]; horizon=receipt["horizon_s"]
    assert receipt["status"]=="complete" and horizon==26 and step in (.001,.002)
    assert sha(world_bytes(mode,step))==receipt["artifact_sha256"]["world.sdf"]
    assert sha(raw)==receipt["artifact_sha256"]["frames.ndjson"] and len(frames)==receipt["physical_samples"]==651
    for name,digest in receipt["source_sha256_lf"].items():
        assert source_sha256(ROOT/name)==digest,name
    assert all(f["session_id"]==receipt["session_id"] and f["case"]==mode for f in frames)
    assert [round(f["time_s"]*1000) for f in frames]==[10,*range(40,26001,40)]
    if "source_sha256_lf" in contacts:
        assert contacts["session_id"]==receipt["session_id"]
        for k,v in {**contacts["source_sha256_lf"],**contacts["plan_sha256_lf"]}.items():
            assert source_sha256(ROOT/k)==v,(k,v)
        assert contacts["frames_sha256"]==sha(raw)
    blob=(directory/"contact-packets.json.gz").read_bytes()
    assert sha(blob)==contacts["packet_sha256"]
    packets=json.loads(gzip.decompress(blob))
    assert len(packets)==contacts["messages"]
    all_pairs=collections.Counter(); floor_n=0; cart_events=[]; after=0
    for enc in packets:
        for hit in decode(base64.b64decode(enc,validate=True)):
            names=sorted(hit[k]["name"] for k in ("collision1","collision2"))
            all_pairs[" / ".join(names)]+=1
            if hit["sim_s"]>horizon+1e-9:
                after+=1
                continue
            if hit["points"]<=0:
                continue
            scout=next((n for n in names if n.startswith("balance_scout::")),None)
            if scout and "cross_trolley::tray::trolley_shell" in names:
                cart_events.append(hit["sim_s"])
            if scout in ("balance_scout::left::tire","balance_scout::right::tire") and "ground::floor::ground" in names:
                floor_n+=1
    assert dict(all_pairs)==contacts["pairs"]
    geometry_gaps=[]; pitch=[]; yaw=[]; locations=[]; limits=[]; rows=[]
    for frame in frames:
        poses=dict(zip(frame["links"],frame["poses"],strict=True))
        t=frame["time_s"]; r=frame["telemetry"]; left,right=poses["left"],poses["right"]
        x=(left[0]+right[0])/2; y=(left[1]+right[1])/2
        assert abs(x-r["axle_x_m"])+abs(y-r["axle_y_m"])<1e-10
        body=poses["body"]; qx,qy,qz,qw=body[3:]
        a=math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))
        p=math.asin(max(-1,min(1,2*(qw*qy-qz*qx))))
        assert abs(math.degrees(p)-r["pitch_deg"])<1e-7
        hx=max(abs(left[0]-x)+.024,abs(math.cos(a))*.038+abs(math.sin(a))*.064)+.005
        hy=max(abs(left[1]-y)+.024,abs(math.sin(a))*.038+abs(math.cos(a))*.064)+.005
        trolley=poses["trolley"]
        gap=max(abs(x-trolley[0])-hx-.105/2,abs(y-trolley[1])-hy-.105/2)
        assert abs(r["cart_gap_m"]-gap)<1e-7
        geometry_gaps.append(gap);pitch.append(abs(math.degrees(p)));yaw.append(a);locations.append((x,y));rows.append(r)
        limits.extend(abs(r[n+"_torque_nm"]) for n in ("left","right"))
    speeds=[math.dist(a,b)/(frames[i+1]["time_s"]-frames[i]["time_s"]) for i,(a,b) in enumerate(zip(locations,locations[1:]))]
    yaw_speeds=[abs(math.degrees(math.atan2(math.sin(b-a),math.cos(b-a))))/(frames[i+1]["time_s"]-frames[i]["time_s"])
                for i,(a,b) in enumerate(zip(yaw,yaw[1:]))]
    radial_station=lambda xy:math.hypot(xy[0]-2.5,xy[1])
    station=max(radial_station(xy) for f,xy in zip(frames,locations) if 12.8<=f["time_s"]<=14)
    last_rad=math.hypot(*locations[-1])
    sample14=next(xy for f,xy in zip(frames,locations) if f["time_s"]==14)
    gaps=[r["min_cart_gap_m"] for r in rows]
    assert all(b<=a+1e-12 for a,b in zip(gaps,gaps[1:]))
    terminal=rows[-1]
    result={"session_id":receipt["session_id"],"case":mode,"step_s":step,
            "cart_contact_records":len(cart_events),"first_cart_contact_s":min(cart_events,default=None),
            "positive_scout_tire_floor_records":floor_n,"post_horizon_records":after,
            "pose_sampled_min_cart_gap_m":min(geometry_gaps),"control_sampled_min_cart_gap_m":terminal["min_cart_gap_m"],
            "max_pitch_from_poses_deg":max(pitch),"max_yaw_rate_from_poses_degps":max(yaw_speeds),
            "control_sampled_max_yaw_rate_degps":terminal["max_abs_yaw_rate_degps"],"max_sampled_motor_torque_nm":max(limits),
            "station_max_radius_m":station, "station_radius_at_14s_m":radial_station(sample14),"final_horizontal_radius_m":last_rad,
            "final_speed_from_poses_mps":speeds[-1],"trigger_s":next((f["time_s"] for f in frames if f["telemetry"]["crossing_conflict"]),None)}
    gate={"no_trolley_contact":len(cart_events)<=CRITERIA["cart_contact_pairs"],"positive_floor_witness":floor_n>0,
          "upright":terminal["max_abs_pitch_deg"]<CRITERIA["fall_pitch_deg"],"intentional_turn":max(yaw_speeds)>=CRITERIA["min_measured_abs_yaw_rate_for_turn_degps"],
          "station":station<=CRITERIA["station_position_tolerance_m"],"dock_radius":last_rad<=CRITERIA["final_horizontal_docking_radius_m"],
          "dock_speed":speeds[-1]<=CRITERIA["final_speed_mps"]}
    assert max(limits)<=DISPATCH["controller"]["per_wheel_torque_limit_nm"]+1e-12
    result.update(gate=gate,passed=all(gate.values()))
    return result


def archive_run(source,destination):
    destination.mkdir(parents=True,exist_ok=False)
    for name in ("receipt.json","crossing_contacts.json","contact-packets.json.gz"):
        shutil.copyfile(source/name,destination/name)
    (destination/"frames.ndjson.gz").write_bytes(gzip.compress((source/"frames.ndjson").read_bytes(),mtime=0))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive",nargs=2,metavar=("FRESH_OUTPUT","CASE_DIRECTORY"),type=Path)
    cli.add_argument("--write",action="store_true")
    opt=cli.parse_args()
    if opt.archive:
        archive_run(*opt.archive)
    arch=BASE/"original/scout_cross_live.py.gz"
    original_hash=sha(gzip.decompress(arch.read_bytes()))
    assert original_hash=="c83617fa24e6660cc1d3c7d9f73a6f5a9d28cece9e980cfb997f28ec766b3d74"
    result={"original_source_sha256_lf":original_hash,"runs":{}}
    for f in sorted(BASE.rglob("receipt.json")):
        result["runs"][f.parent.relative_to(BASE).as_posix()]=evaluate(f.parent)
    if opt.archive and not opt.write:
        sys.exit()
    expected={f"{v}-{n}ms" for v in ("crossing","straight") for n in (1,2)}|{"original/crossing-2ms","original/straight-2ms"}
    assert set(result["runs"])==expected
    result["matched_trolley_motion"]={}
    for step in (1,2):
        def load_policy(k):
            raw=gzip.decompress((BASE/f"{k}-{step}ms"/"frames.ndjson.gz").read_bytes())
            return list(map(json.loads,raw.splitlines()))
        hit=result["runs"][f"straight-{step}ms"]["first_cart_contact_s"]
        assert hit is not None
        differences=[abs(a["telemetry"]["trolley_y_m"]-b["telemetry"]["trolley_y_m"])
                     for a,b in zip(load_policy("crossing"),load_policy("straight"),strict=True) if a["time_s"]<hit]
        result["matched_trolley_motion"][str(step)]={"common_preimpact_samples":len(differences),
                                                      "max_cart_y_difference_m":max(differences)}
    report=BASE/"audit.json"
    if opt.write:
        report.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    saved=json.loads(report.read_bytes())
    assert result["original_source_sha256_lf"]==saved["original_source_sha256_lf"]
    assert result["matched_trolley_motion"]==saved["matched_trolley_motion"]
    for k,entry in result["runs"].items():
        for key,v in entry.items():
            baseline=saved["runs"][k][key]
            assert math.isclose(v,baseline,rel_tol=1e-10,abs_tol=1e-12) if isinstance(v,float) else baseline==v
        print(k,entry["passed"],entry["first_cart_contact_s"],entry["station_max_radius_m"])
