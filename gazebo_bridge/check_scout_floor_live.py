"""Independently check the live factory route, measured clearance and archived pose agreement."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/"results/scout-live/floor"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def evaluate(raw,receipt):
    archived=ROOT/"results/balance-scout/dispatch-2ms"
    plan=json.loads((archived.parent/"dispatch-plan.json").read_bytes())
    assert receipt["case"]=="dispatch" and receipt["status"]=="complete" and receipt["last_time_s"]==26
    assert sha(raw)==receipt["artifact_sha256"]["frames.ndjson"]
    assert sha((archived/"world.sdf").read_bytes())==receipt["artifact_sha256"]["world.sdf"]
    archive=json.loads(gzip.decompress((archived/"poses.json.gz").read_bytes()))
    reference={round(r["time_s"]*1000):r["poses"] for r in archive["frames"]}
    with (archived/"trace.csv").open(encoding="utf8",newline="") as stream:
        trace={round(float(r["time_s"])*1000):r for r in csv.DictReader(stream)}
    frames=list(map(json.loads,raw.splitlines()))
    assert receipt["physical_samples"]==len(frames)==651
    assert [round(f["time_s"]*1000) for f in frames]==[10,*range(40,26001,40)]
    maximum_xyz=maximum_quat=0.
    for f in frames:
        tick=round(f["time_s"]*1000)
        assert f["session_id"]==receipt["session_id"] and f["phase"]==trace[tick]["phase"]
        poses=dict(zip(f["links"],f["poses"],strict=True))
        assert set(poses)=={"floor","mother","wheel_fl","wheel_fr","wheel_rl","wheel_rr","north_wall","south_wall","body","left","right"}
        orig=dict(zip(archive["links"],reference[tick],strict=True))
        orig["mother"]=[float(trace[tick]["mother_"+k]) for k in ("x","y","z","qx","qy","qz","qw")]
        for k,p in orig.items():
            maximum_xyz=max(maximum_xyz,math.dist(p[:3],poses[k][:3]))
            a,b=p[3:],poses[k][3:]
            maximum_quat=max(maximum_quat,min(math.dist(a,b),math.dist(a,[-v for v in b])))
    rows=[f["telemetry"] for f in frames]
    def within(key):
        a,b=plan["acceptance"][key]
        return [f["telemetry"] for f in frames if a<=f["time_s"]<=b]
    station=within("station_window_s"); final=within("final_window_s")
    stats={"samples":len(rows),"station_max_error_m":max(abs(r["axle_x_m"]-2.5) for r in station),
           "final_max_origin_error_m":max(abs(r["axle_x_m"]) for r in final),
           "final_max_speed_mps":max(abs(r["axle_vx_mps"]) for r in final),
           "max_speed_mps":max(r["axle_vx_mps"] for r in rows),"min_speed_mps":min(r["axle_vx_mps"] for r in rows),
           "min_underdeck_gap_m":min(r["deck_clearance_m"] for r in rows if r["deck_clearance_m"] is not None),
           "min_corridor_gap_m":min(r["corridor_gap_m"] for r in rows if r["corridor_gap_m"] is not None),
           "peak_abs_pitch_deg":max(abs(r["pitch_deg"]) for r in rows),
           "peak_abs_wheel_torque_nm":max(abs(r[k+"_torque_nm"]) for r in rows for k in ("left","right")),
           "compared_world_links":["body","left","right","mother"],"max_archived_position_discrepancy_m":maximum_xyz,
           "max_archived_quaternion_chord":maximum_quat}
    for a,b in (("station_max_error_m","station_max_abs_x_error_m"),("final_max_origin_error_m","final_max_abs_x_m"),
                ("final_max_speed_mps","final_max_abs_speed_mps"),("peak_abs_pitch_deg","fall_pitch_deg")):
        assert stats[a]<plan["acceptance"][b]
    assert stats["min_underdeck_gap_m"]>=plan["acceptance"]["min_deck_gap_m"]
    assert stats["min_corridor_gap_m"]>=plan["acceptance"]["min_corridor_margin_m"]
    assert stats["min_speed_mps"]<-.07 and stats["max_speed_mps"]>.07
    assert stats["peak_abs_wheel_torque_nm"]<=plan["controller"]["per_wheel_torque_limit_nm"]
    return stats


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--save",type=Path,help="Freshly completed factory dispatch worker output")
    cli.add_argument("--evidence",type=Path,default=DEFAULT)
    opt=cli.parse_args()
    if opt.save:
        raw=(opt.save/"frames.ndjson").read_bytes()
        source=opt.save/"receipt.json"
        stats=evaluate(raw,json.loads(source.read_bytes()))
        opt.evidence.mkdir(parents=True,exist_ok=False)
        (opt.evidence/"frames.ndjson.gz").write_bytes(gzip.compress(raw,mtime=0))
        shutil.copyfile(source,opt.evidence/"receipt.json")
        (opt.evidence/"comparison.json").write_text(json.dumps(stats,indent=2)+"\n",encoding="utf8")
    stats=evaluate(gzip.decompress((opt.evidence/"frames.ndjson.gz").read_bytes()),json.loads((opt.evidence/"receipt.json").read_bytes()))
    saved=json.loads((opt.evidence/"comparison.json").read_bytes())
    for field,v in stats.items():
        assert math.isclose(saved[field],v,rel_tol=1e-12,abs_tol=1e-18) if isinstance(v,(int,float)) else saved[field]==v
    print(json.dumps(stats,indent=2))
