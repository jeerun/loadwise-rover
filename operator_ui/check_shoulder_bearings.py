"""Reconstruct both pin centres across the entire QNX-approved industrial pickup."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def cross(a,b):
    return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]


def from_local(p,v):
    q=p[3:6];t=cross(q,v);u=cross(q,t)
    assert abs(sum(x*x for x in p[3:])-1)<1e-6
    return [p[i]+v[i]+2*p[6]*t[i]+2*u[i] for i in range(3)]


def measure(folder):
    model=json.loads(gzip.decompress((folder/"mechanism.json.gz").read_bytes()))
    src=folder/"native/motion";record=src/"frames.ndjson.gz"
    frames=[json.loads(b) for b in gzip.decompress(record.read_bytes()).splitlines()]
    assert model["source_poses_sha256"]==hashlib.sha256(record.read_bytes()).hexdigest()
    assert model["source_geometry_sha256"]==hashlib.sha256((src/"geometry.json").read_bytes()).hexdigest()
    assert model["run_id"]==frames[0]["session_id"] and model["model_id"]=="scout-industrial-shoulder-v2"
    results={}
    for side,pin in model["deck_hinges"].items():
        axis=[0.,1.,0.];endpoint=[];coaxial=[];angles=[]
        for f in frames:
            poses=dict(zip(f["links"],f["poses"],strict=True));p=poses[pin["parent"]];c=poses[pin["child"]]
            endpoint.append(math.dist(from_local(p,pin["parent_pivot_xyz_m"]),from_local(c,pin["child_pivot_xyz_m"])))
            pa=[b-a for a,b in zip(p[:3],from_local(p,axis))];ca=[b-a for a,b in zip(c[:3],from_local(c,axis))]
            coaxial.append(math.degrees(math.atan2(math.hypot(*cross(pa,ca)),sum(a*b for a,b in zip(pa,ca)))))
            angles.append(f["telemetry"][pin["joint"]])
        assert max(endpoint)<.0001 and max(coaxial)<.01 and max(angles)-min(angles)>.20
        results[side]=dict(joint=pin["joint"],frame_count=len(frames),worst_separation_mm=max(endpoint)*1000,
                           worst_axis_error_deg=max(coaxial),angular_range_deg=math.degrees(max(angles)-min(angles)))
    return dict(run_id=model["run_id"],link_pack_sha256=hashlib.sha256((folder/"mechanism.json.gz").read_bytes()).hexdigest(),
                native_poses_sha256=model["source_poses_sha256"],bearings=results)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--folder",type=Path,default=ROOT/"results/scout-shoulder-v2")
    p.add_argument("--check",action="store_true");args=p.parse_args()
    witness=measure(args.folder);output=args.folder/"bearing-registration.json"
    if args.check:assert witness==json.loads(output.read_bytes())
    else:output.write_text(json.dumps(witness,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(witness,indent=2))
