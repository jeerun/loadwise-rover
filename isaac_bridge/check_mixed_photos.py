"""Photometric and pose checks for the matched forklift finish photographs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_mixed_floor import verify
from isaac_bridge.mixed_floor_studio import OPTICS,TRIAL,read,read_trial,sha


def inspect(folder):
    import numpy as np
    from PIL import Image
    verify(folder)
    receipt=read(folder/"camera.json");journal,trial,audit,files=read_trial()
    frame=next(f for f in journal["frames"] if f["tick"]==receipt["tick"])
    if (hashlib.sha256(json.dumps(frame["poses"],separators=(",",":"),allow_nan=False).encode()).hexdigest()!=receipt["pose_sha256"]
            or sum(len(v) for v in frame["poses"].values())!=34):raise ValueError("Not a single physical 34-link observation")
    native=read(TRIAL/"native-session/native.json")
    if native["run_id"]!=receipt["run_id"] or native["guest_identity"]["system"]!="QNX":raise ValueError("Wrong native controller provenance")
    views=receipt["views"];new=np.asarray(Image.open(folder/views["fork"]["file"]).convert("RGB")).astype(np.int16)
    old=np.asarray(Image.open(folder/views["fork-before"]["file"]).convert("RGB")).astype(np.int16)
    h,w=new.shape[:2]
    (u0,v0),(u1,v1)=views["fork"]["projected_bounds_uv"]["forklift"]
    roi=np.zeros((h,w),dtype=bool);roi[max(0,int(h*v0)):min(h,int(h*v1)+1),max(0,int(w*u0)):min(w,int(w*u1)+1)]=True
    delta=np.max(abs(old-new),axis=2)
    changed=float((delta[roi]>20).mean())
    stable_outside=float(np.median(delta[~roi]))
    if changed<.055 or stable_outside>6:
        raise ValueError(f"Insufficient local design change or moving camera: {changed=:.4f}, {stable_outside=:.3f}")
    wide=views["floor"]
    if set(wide["projected_bounds_uv"])!={"forklift","pallet","endurance","scout"}:raise ValueError("Incomplete wide cohort")
    spans={}
    for label,(a,b) in wide["projected_bounds_uv"].items():
        if min(a)<.008 or max(b)>.992:raise ValueError("Clipped main actor: "+label)
        spans[label]=[round(w*(b[0]-a[0])),round(h*(b[1]-a[1]))]
        if min(spans[label])<210:raise ValueError("Recorded actor too small to inspect at 4K: "+label)
    root=ROOT/"assets/factory-optics/rover-finish-v1"
    manifest=read(root/"materials.json");finish={}
    for mat in manifest["finishes"].values():
        for channel in ("normal","roughness"):
            f=root/mat[channel]["file"];finish[f.relative_to(ROOT).as_posix()]=sha(f)
            if sha(f)!=mat[channel]["sha256"]:raise ValueError("Material map changed")
    return dict(schema="loadwise-mixed-floor-optical-audit/1",status="PASS",run_id=trial["run_id"],
                time_s=frame["time_s"],tick=frame["tick"],source_pose_sha256=receipt["pose_sha256"],
                committed_camera_sha256=sha(folder/"camera.json"),physical_report_sha256=files["report.json"],
                compared_link_poses=34,source_guest=native["guest_identity"],same_camera=True,photo_dimensions=[w,h],
                within_forklift_envelope_fraction_changed_over_20_rgb_units=changed,
                median_max_channel_change_outside_envelope=stable_outside,wide_projected_extent_px=spans,
                max_registration_error=receipt["max_registration_error"],finish_texture_sha256=finish)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,default=OPTICS)
    p.add_argument("--write",action="store_true");args=p.parse_args();actual=inspect(args.output)
    record=args.output/"optical-audit.json"
    if args.write:record.write_text(json.dumps(actual,indent=2)+"\n",encoding="utf8",newline="\n")
    elif actual!=read(record):raise SystemExit("Reconstructed mixed photographic audit differs")
    print(json.dumps({k:v for k,v in actual.items() if "sha256" not in k},indent=2))
