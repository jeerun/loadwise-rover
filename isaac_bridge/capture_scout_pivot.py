"""Trace the measured rotary-arm Scout through its whole pickup and return trial."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_scout_grip import digest,encode_info,jpeg_dimensions,render

HERE=Path(__file__).resolve().relative_to(ROOT).as_posix()
MODEL="scout-pivot-pickup-v1"
HERO=4.48
REQUIRED={"body","left","right","upper_l","upper_r","lower_l","lower_r","wrist_l","wrist_r",
          "pad_l","pad_r","source","specimen"}


def trial_data(source):
    source=source.resolve()
    report=json.loads((source/"receipt.json").read_bytes())
    assert report["model"]==MODEL and report["mass_g"]==2
    assert all(report["gate"][k] for k in ("bilateral","lifted","unsupported","balanced"))
    hashes={p:digest(source/p) for p in report["recorded_sha256"]}
    assert hashes==report["recorded_sha256"]
    hashes["receipt.json"]=digest(source/"receipt.json")
    native=None
    if "QNX" in report["decision_owner"]:
        for candidate in (source/"native.json",source.parent/"native.json"):
            if candidate.is_file():
                native=json.loads(candidate.read_bytes())
                if native.get("session_id",native.get("run_id"))==report["run_id"]:
                    hashes[candidate.relative_to(source).as_posix() if candidate.parent==source else "../native.json"]=digest(candidate)
                    break
        assert native and native.get("session_id",native.get("run_id"))==report["run_id"], "Missing matching QNX session"
        identity=native.get("guest_identity",{})
        assert identity.get("system")=="QNX", "The native run must identify its target"
    frames=[json.loads(x) for x in gzip.decompress((source/"frames.ndjson.gz").read_bytes()).splitlines()]
    assert len(frames)==report["pose_count"] and abs(frames[0]["time_s"]-.04)<1.e-8
    assert REQUIRED<set(frames[0]["links"]) and len(frames[0]["links"])==14
    contacts=json.loads(gzip.decompress((source/"contact-times.json.gz").read_bytes()))
    by_side={key:{round(t,6) for path,ts in contacts.items() if "specimen::" in path and name in path for t in ts}
             for key,name in (("left","::pad_l::"),("right","::pad_r::"),("source","source_table::"))}
    witnesses=[]
    for n,row in enumerate(frames):
        t=round(row["time_s"],6)
        assert t==round(.04*(n+1),6) and row["session_id"]==report["run_id"] and row["seq"]==n+1
        tele=row["telemetry"]
        angles={key:tele[key] for key in ("shoulder_l","elbow_l","wrist_pitch_l","shoulder_r","elbow_r","wrist_pitch_r")}
        witnesses.append(dict(index=n,seq=row["seq"],simulation_s=t,specimen_xyz_m=row["poses"][row["links"].index("specimen")][:3],
            pad_l_contact=t in by_side["left"],pad_r_contact=t in by_side["right"],source_contact=t in by_side["source"],
            angles_rad=angles,clearance_m=tele["clearance_m"],body_pitch_deg=tele["pitch_deg"],
            poses_sha256=hashlib.sha256(json.dumps(row["poses"],separators=(",",":")).encode()).hexdigest()))
    hero=next(r for r in witnesses if r["simulation_s"]==HERO)
    assert hero["pad_l_contact"] and hero["pad_r_contact"] and not hero["source_contact"] and hero["clearance_m"]>=.020
    assert all(max(r["angles_rad"][key] for r in witnesses)-min(r["angles_rad"][key] for r in witnesses)>.025
               for key in hero["angles_rad"])
    return dict(frames=frames,witness=witnesses,hashes=hashes,run_id=report["run_id"],
        source=source.relative_to(ROOT).as_posix(),hero=HERO,first=witnesses[0]["simulation_s"],last=witnesses[-1]["simulation_s"],
        required=REQUIRED,world_sha256=hashes["world.sdf"],geometry_sha256=hashes["geometry.json"],
        extra_code=[HERE],model_id=MODEL,schema="loadwise-scout-pivot-review/1",physics="Gazebo Sim 8 / DART",
        producer=report["decision_owner"]+"; "+report["hand_owner"],
        observations={k:report[k] for k in ("decision_owner","hand_owner","step_s","mass_g","minimum_hold_clearance_m",
            "peak_pitch_deg","hold_contact_fraction","gate","hold_window_s","max_wheel_floor_gap_m")},
        camera=dict(eye_m=(.418,-.235,.242),target_m=(.018,0,.084),focal_length_mm=39.))


def check(folder,encoder):
    if not __debug__:raise RuntimeError("Enable assertions")
    meta=json.loads((folder/"media.json").read_bytes())
    trial=trial_data(ROOT/meta["source"])
    assert meta["schema"]==trial["schema"] and meta["run_id"]==trial["run_id"]
    assert meta["frames"]==trial["witness"] and meta["source_files_sha256"]==trial["hashes"]
    assert meta["observations"]==trial["observations"] and meta["decision_producer"]==trial["producer"]
    model=folder/"mechanism.json.gz"
    assert digest(model)==meta["mechanism_sha256"]
    art=json.loads(gzip.decompress(model.read_bytes()))
    assert art["run_id"]==meta["run_id"] and art["model_id"]==MODEL and art["source_world_sha256"]==trial["world_sha256"]
    assert set(meta["scene"]["links"])==REQUIRED
    for name,sha in meta["code_sha256_lf"].items():
        assert hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==sha,name
    for name,sha in meta["optical_assets_sha256"].items():assert digest(ROOT/name)==sha,name
    photo=meta["photo"];movie=meta["movie"]
    assert photo["time_s"]==HERO and photo["seq"]==next(r["seq"] for r in trial["witness"] if r["simulation_s"]==HERO)
    assert jpeg_dimensions(folder/photo["file"])==(photo["width"],photo["height"])==(2560,1440)
    assert digest(folder/photo["file"])==photo["sha256"] and digest(folder/movie["file"])==movie["sha256"]
    assert meta["scene"]["specimen_visibility"]["fraction_of_projected_box"]>=.22
    info=encode_info(encoder,folder/movie["file"]) if encoder else movie["probe"]
    stream=info["streams"][0]
    assert (stream["width"],stream["height"],stream["r_frame_rate"],int(stream["nb_frames"]))==(1920,1080,"25/1",len(trial["frames"]))
    assert movie["first_seq"]==trial["frames"][0]["seq"] and movie["last_seq"]==trial["frames"][-1]["seq"]
    assert math.isclose(float(info["format"]["duration"]),len(trial["frames"])/25.,abs_tol=1.e-5)
    if encoder:subprocess.run([str(encoder),"-v","error","-i",str(folder/movie["file"]),"-f","null","-"],check=True)
    return dict(run_id=meta["run_id"],frames=len(trial["frames"]),rotary_joints=6,
        observed_clearance_mm=1000*trial["observations"]["minimum_hold_clearance_m"],gates=trial["observations"]["gate"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path);parser.add_argument("--output",type=Path)
    parser.add_argument("--mechanism",type=Path,default=ROOT/"results/scout-pivot-grip/mechanism.json.gz")
    parser.add_argument("--ffmpeg",type=Path);parser.add_argument("--preview",action="store_true")
    parser.add_argument("--verify",type=Path);args=parser.parse_args()
    if args.verify:print(json.dumps(check(args.verify,args.ffmpeg),indent=2))
    else:
        if not args.output or not args.source or not (args.preview or args.ffmpeg):
            parser.error("Supply --source, --output, and either --preview or --ffmpeg.")
        if not args.ffmpeg:args.ffmpeg=Path("ffmpeg")
        render(args,trial_data(args.source))
