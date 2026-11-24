"""Audit sampled presentation-mesh clearance in every recorded equipped Scout trial."""
import argparse
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from operator_ui.export_sim_library import CASES, trial


def rotations(quaternion):
    x,y,z,w=quaternion.T
    rows=(1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),
          2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),
          2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y))
    return np.stack(rows,axis=-1).reshape(-1,3,3)


def source_vertices(shape):
    center=np.array(shape["chain"][0][:3])
    if shape["type"]=="box":
        return center+np.array(list(itertools.product((-1,1),repeat=3)))*np.array(shape["size"])/2
    polar=np.linspace(0,np.pi,20)
    azimuth=np.linspace(0,2*np.pi,36)
    unit=[[np.cos(t)*np.sin(l),np.sin(t)*np.sin(l),np.cos(l)] for t in azimuth for l in polar]
    return center+np.asarray(unit)*shape["radius"]


def floor_depth(vertices,position,rotate):
    minimum=np.concatenate([pos[:,2]+np.min(rot[:,2,:]@vertices.T,axis=1)
                            for pos,rot in zip(np.array_split(position,8),np.array_split(rotate,8))])
    return np.maximum(0.,-minimum)


def fixture_depth(vertices,position,orientation,fixture):
    fixture_position,fixture_orientation,center,extent=fixture
    offset=np.einsum("nji,nj->ni",fixture_orientation,position-fixture_position)-center
    relative=np.einsum("nji,njk->nik",fixture_orientation,orientation)
    lo,hi=vertices.min(0),vertices.max(0)
    bounds=abs(relative)@((hi-lo)*.5)
    centers=offset+relative@((hi+lo)*.5)
    candidates=np.flatnonzero(np.all(abs(centers)<bounds+extent+1e-6,axis=1))
    depth=np.zeros(len(position))
    for start in range(0,len(candidates),60):
        batch=candidates[start:start+60]
        local=np.einsum("nij,pj->npi",relative[batch],vertices)+offset[batch,None,:]
        depth[batch]=np.maximum(0.,np.max(np.min(extent-abs(local),axis=-1),axis=1))
    return depth


def examine(index,folder):
    case=trial(CASES[index])
    root=ROOT/"results"/case["directory"]
    zipped=next(name for name in case["inputs"] if name.endswith(".gz"))
    packed=gzip.decompress((root/zipped).read_bytes())
    frames=list(map(json.loads,packed.splitlines())) if zipped=="frames.ndjson.gz" else json.loads(packed)["frames"]
    poses=np.array([f["poses"] for f in frames]);links=case["links"]
    rotate=np.stack([rotations(poses[:,j,3:]) for j in range(len(links))],axis=1)
    fixtures={}
    for s in case["shapes"]:
        if s["anchor"] in ("source","receiver","specimen","shelf") and s["type"]=="box":
            assert len(s["chain"])==1 and np.allclose(s["chain"][0][3:],[0,0,0,1])
            j=links.index(s["anchor"])
            fixtures[s["anchor"]+"/"+s["name"]]=(poses[:,j,:3],rotate[:,j],np.array(s["chain"][0][:3]),np.array(s["size"])/2)
    floor_max,fixture_max=-1.,-1.
    result=dict(index=index,run=case["run"],directory=case["directory"],samples=len(frames),
                source_sha256=case["inputs"],fixture_boxes=len(fixtures))
    parts=json.loads((folder/f"{index}.json").read_bytes())
    result["shape_groups"]=len(parts)
    for part in parts:
        s=part["s"];name=s["anchor"]+"/"+s["name"]
        j=links.index(s["anchor"]);pos=poses[:,j,:3];rot=rotate[:,j]
        vertices=np.unique(np.concatenate([np.array(m["v"]) for m in part["objects"]]),axis=0)
        source=source_vertices(s)
        art_depth,body_depth=(floor_depth(v,pos,rot) for v in (vertices,source))
        extra=art_depth-body_depth;worst=int(np.argmax(extra))
        if extra[worst]>floor_max:
            floor_max=extra[worst]
            result["floor"]=dict(part=name,time_s=frames[worst]["time_s"],art_depth_mm=round(1000*art_depth[worst],9),
                                 reference_depth_mm=round(1000*body_depth[worst],9),additional_mm=round(1000*floor_max,9))
        for title,fixture in fixtures.items():
            art_depth,body_depth=(fixture_depth(v,pos,rot,fixture) for v in (vertices,source))
            extra=art_depth-body_depth;worst=int(np.argmax(extra))
            if extra[worst]>fixture_max:
                fixture_max=extra[worst]
                result["fixture"]=dict(part=name,target=title,time_s=frames[worst]["time_s"],
                                       art_depth_mm=round(1000*art_depth[worst],6),
                                       reference_depth_mm=round(1000*body_depth[worst],6),
                                       additional_mm=round(1000*fixture_max,6))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    report=dict(schema="loadwise-scout-skin-clearance/1",mode="RECORDED REPLAY",
                geometry_page_sha256=hashlib.sha256(args.page.read_bytes()).hexdigest(),
                units="millimetres for reported penetration depths",
                method="Reference box corners and 36 by 20 sphere samples versus all unique rig vertices rounded to one micrometre; sampled source poses only.",
                trials=[])
    with tempfile.TemporaryDirectory(prefix="loadwise-scout-mesh-") as temp:
        subprocess.run(["node",str(Path(__file__).with_name("vertices.cjs")),str(args.page.resolve()),temp],cwd=ROOT,check=True)
        for index in range(23,30):
            report["trials"].append(examine(index,Path(temp)))
    report["samples"]=sum(r["samples"] for r in report["trials"])
    report["maximum_additional_floor_mm"]=max(r["floor"]["additional_mm"] for r in report["trials"])
    report["maximum_additional_fixture_mm"]=max(r["fixture"]["additional_mm"] for r in report["trials"])
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    print(report["samples"],"poses; max additional floor/fixture mm",
          report["maximum_additional_floor_mm"],report["maximum_additional_fixture_mm"])
    if report["maximum_additional_floor_mm"]>.01 or report["maximum_additional_fixture_mm"]>.10:
        raise SystemExit("Review the housing geometry against the recorded clearances")


if __name__=="__main__":
    main()
