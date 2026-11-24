"""Check the full factory carrier against its actual fixed camera frustum."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

from pxr import Gf, Usd, UsdGeom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.endurance_scene import aim
from isaac_bridge.endurance_vehicle import LINKS, stage_for_profile


def framing(folder):
    if not __debug__:
        raise RuntimeError("Run the optical bound check with Python assertions enabled.")
    media = json.loads((folder/"media.json").read_bytes())
    for source in ("isaac_bridge/endurance_scene.py","isaac_bridge/endurance_vehicle.py"):
        observed = hashlib.sha256((ROOT/source).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        assert observed == media["sources_sha256_lf"][source], f"Capture used another optical revision: {source}"
    stage = stage_for_profile("raised_offset")
    bounds = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default","render"])
    corners = []
    for link in LINKS:
        prim = stage.GetPrimAtPath("/World/Rover/"+link)
        local = bounds.ComputeUntransformedBound(prim).ComputeAlignedBox()
        corners.append([Gf.Vec3d(x,y,z) for x in (local.GetMin()[0],local.GetMax()[0])
            for y in (local.GetMin()[1],local.GetMax()[1]) for z in (local.GetMin()[2],local.GetMax()[2])])
    results = {}
    for key in ("nominal_crossing","adaptive_crossing"):
        movie = media["movies"][key]
        src = next(source for source in media["inputs"].values() if source["run_id"] == movie["source"])
        journal = json.loads(gzip.decompress((ROOT/src["folder"]/"poses.json.gz").read_bytes()))
        assert journal["link_order"] == list(LINKS)
        mins = [math.inf,math.inf]; maxs = [-math.inf,-math.inf]
        for row in movie["sequence"]:
            frame = journal["frames"][row["physical_step"]]
            aim(stage,frame["poses"][0],movie["view"])
            cam = UsdGeom.Camera.Get(stage,"/World/EnduranceCamera").GetCamera(0).frustum
            vp = cam.ComputeViewMatrix()*cam.ComputeProjectionMatrix()
            for pts,pose in zip(corners,frame["poses"],strict=True):
                q = Gf.Quatd(pose[6],Gf.Vec3d(*pose[3:6]));xyz = Gf.Vec3d(*pose[:3])
                for local in pts:
                    x,y,_ = vp.Transform(xyz+q.Transform(local))
                    mins = [min(mins[0],x),min(mins[1],y)]
                    maxs = [max(maxs[0],x),max(maxs[1],y)]
        # NDC spans two units horizontally and vertically. Five percent
        # of the image on every side provides clearance for the whole case.
        margins = [(1+mins[0])/2,(1-maxs[0])/2,(1+mins[1])/2,(1-maxs[1])/2]
        assert min(margins) >= .05, (key,margins)
        results[key] = dict(frames=len(movie["sequence"]),min_edge_margin_fraction=round(min(margins),5),
                            viewport_fraction_left_right_bottom_top=[round(x,5) for x in margins])
    return dict(schema="loadwise-factory-framing/1",status="PASS",method="Project the eight optical bounds corners of each of nine recorded links at every movie time. Conservative geometry containment only.",movies=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT/"results/endurance-review")
    print(json.dumps(framing(parser.parse_args().folder),indent=2))
