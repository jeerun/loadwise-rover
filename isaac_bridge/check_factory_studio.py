"""Verify the studio captures with Python's standard library and the original journals."""
import argparse
import base64
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.check_endurance_media import digest, jpeg_dimensions


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def project(camera, pos):
    """Map a world point to the fixed camera using Three.js column-major matrices."""
    world = camera["matrixWorld"]
    relative = [x-t for x, t in zip(pos, world[12:15])]
    local = [sum(relative[i]*world[axis*4+i] for i in range(3)) for axis in range(3)] + [1]
    projection = camera["projectionMatrix"]
    clip = [sum(projection[4*k+i]*local[k] for k in range(4)) for i in range(4)]
    x, y, z = [v/clip[3] for v in clip[:3]]
    return [(1+x)/2, (1-y)/2], clip[3] > 0 and all(abs(v) <= 1 for v in (x,y,z))


def inspect_patch(patch):
    h, w = patch["shape"]
    assert 0 < h <= 41 and 0 < w <= 41
    bits = zlib.decompress(base64.b64decode(patch["packed_msb_zlib_b64"], validate=True))
    assert len(bits) == (h*w+7)//8
    pixels = [(i%w, i//w) for i in range(w*h) if bits[i//8] & (128 >> (i%8))]
    assert len(pixels) >= 25
    measured = [patch["origin"][k]+sum(p[k] for p in pixels)/len(pixels) for k in (0,1)]
    return measured, len(pixels)


def rotation(pose):
    x,y,z,w = pose[3:]
    return [1-2*(y*y+z*z), 2*(x*y+w*z), 2*(x*z-w*y), 0,
            2*(x*y-w*z), 1-2*(x*x+z*z), 2*(y*z+w*x), 0,
            2*(x*z+w*y), 2*(y*z-w*x), 1-2*(x*x+y*y), 0]


def scout_sightline(model):
    """Trace a camera-centre ray to the measured Scout through all registered source triangles."""
    camera=model["cameras"]["inspection"]
    cam=camera["matrixWorld"]
    source=model["sources"]["inspection"]
    scout=read(ROOT/source["run_id"]/"poses.json.gz")["frames"][source["frame"]]["poses"][0]
    R=rotation(scout)
    target=[x+d+.037*R[8+i] for i,(x,d) in enumerate(zip(scout[:3],(-5,-1.23,0)))]
    def dot(a,b):
        return sum(x*y for x,y in zip(a,b))
    def sub(a,b):
        return tuple(x-y for x,y in zip(a,b))
    def cross(a,b):
        return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
    ray_to_eye=sub(cam[12:15],target)
    perspective=camera["projectionMatrix"][11]==-1
    direction=([v/math.dist(cam[12:15],target) for v in ray_to_eye] if perspective else cam[8:11])
    depth_limit=(dot(ray_to_eye,cam[8:11])-camera["near"])/dot(direction,cam[8:11])
    solids={}
    for k,geometry in model["geometry"].items():
        p=geometry["positions"];xyz=list(zip(p[::3],p[1::3],p[2::3]))
        idx=geometry["indices"] or list(range(len(xyz)))
        solids[k]=(xyz,idx,[(min(p[j::3]),max(p[j::3])) for j in range(3)])
    first=None
    for item in model["instances"]:
        if "inspection" not in item["views"]:
            continue
        xyz,idx,bounds=solids[item["geometry"]]
        m=item["matrix"];position=[];velocity=[]
        enter=0.;exit=depth_limit
        for j,(lo,hi) in enumerate(bounds):
            axis=m[j*4:j*4+3];n=dot(axis,axis)
            p=dot(sub(target,m[12:15]),axis)/n;v=dot(direction,axis)/n
            position.append(p);velocity.append(v)
            if abs(v)<1.e-10:
                if p<lo or p>hi:
                    exit=-1.
            else:
                near,far=sorted(((lo-p)/v,(hi-p)/v))
                enter=max(enter,near);exit=min(exit,far)
        if enter>exit:
            continue
        for i in range(0,len(idx),3):
            a,b,c=(xyz[idx[i+j]] for j in range(3))
            ab=sub(b,a);ac=sub(c,a);h=cross(velocity,ac);det=dot(ab,h)
            if abs(det)<1.e-13:continue
            ah=sub(position,a);u=dot(ah,h)/det
            if not 0<=u<=1:continue
            q=cross(ah,ab);v=dot(velocity,q)/det
            if v<0 or u+v>1:continue
            t=dot(ac,q)/det
            if 0<=t<=depth_limit and (first is None or t>first[0]):
                first=(t,item)
    assert first, "No measured Scout geometry on the camera centre ray"
    distance,item=first
    assert distance<.10 and item["views"]==["inspection"], (
        "Scout occluded",round(distance,3),model["materials"][item["material"]]["name"],item["matrix"][12:15])
    return round(distance,6)


def scout_framing(model):
    camera=model["cameras"]["inspection"]
    source=model["sources"]["inspection"]
    poses=read(ROOT/source["run_id"]/"poses.json.gz")["frames"][source["frame"]]["poses"]
    points=[]
    for idx,pose in enumerate(poses):
        axes=rotation(pose)
        if idx==0:
            local=itertools.product((-.038,.038),(-.064,.064),(.004,.070))
        else:
            local=[tuple((.024 if side else -.024) if i==axis else 0 for i in range(3))
                   for axis in range(3) for side in range(2)]
        for corner in local:
            pos=[pose[i]+(-5,-1.23,0)[i]+sum(axes[4*k+i]*corner[k] for k in range(3)) for i in range(3)]
            uv,inside=project(camera,pos)
            assert inside, "Physical Scout or its wheel extremes were cropped"
            points.append(uv)
    spans=[(max(p[i] for p in points)-min(p[i] for p in points))*n for i,n in enumerate((2560,1440))]
    if camera["projectionMatrix"][11]==-1:
        assert spans[0]>=.13*2560 and spans[1]>=.06*1440, ("Scout underfills service photograph",spans)
    return [round(n) for n in spans]


def verify_actors(name, shot, model):
    source = shot["pose_source"]
    scout = name == "inspection"
    trial = ROOT / (source["run_id"] if scout else source["source"])
    hashes = shot["source_files_sha256"]
    assert all(digest(trial/file) == given for file,given in hashes.items())
    journal = read(trial/"poses.json.gz")
    if scout:
        mission = read(trial/"mission.json")
        assert mission["artifact_sha256"]["poses.json.gz"] == hashes["poses.json.gz"]
        assert "host" in source["mode"].lower()
    else:
        native = read(trial/"native.json")
        assert native["run_id"] == journal["run_id"] == source["run_id"]
        assert native["model_sha256"] == journal["model_sha256"] == source["model_sha256"]
        assert native["status"] == "passed" and native["guest_identity"]["system"] == "QNX"
        assert native["poses_sha256"] == hashes["poses.json.gz"]
    frame, = [r for r in journal["frames"] if abs(r["time_s"]-source["simulation_s"])<1.e-7]
    assert len(frame["poses"]) == (3 if scout else 9)
    authored=scout and any(v["name"].startswith("Scout ") for v in model["materials"].values())
    instances = [i["matrix"] for i in model["instances"] if name in i["views"] and
                 (model["materials"][i["material"]]["name"].startswith("Scout ") if authored else
                  (scout or model["materials"][i["material"]]["name"].startswith("GuardianFinish_Endurance")))]
    max_residual = 0
    for idx, pose in enumerate(frame["poses"]):
        axes = rotation(pose)
        xyz = pose[:3]
        if scout:
            xyz = [x+d for x,d in zip(xyz,(-5,-1.23,0))]
            if idx==0 and not authored:
                xyz = [x+.037*axes[8+k] for k,x in enumerate(xyz)]
        expected = axes+xyz+[1]
        if authored:
            link=("body","left","right")[idx]
            if "link_matrices" in source:
                official=source["link_matrices"][link]
                assert max(abs(x-y) for x,y in zip(expected,official))<1.e-5,link
                owned=[i for i in model["instances"] if i.get("actor_link")==link and "inspection" in i["views"]]
                assert owned, ("Missing physical visual assembly",link)
                errors=[]
                for item in owned:
                    local=item["link_local_matrix"]
                    composed=[sum(official[4*k+r]*local[4*c+k] for k in range(4))
                              for c in range(4) for r in range(4)]
                    errors.append(max(abs(a-b) for a,b in zip(composed,item["matrix"])))
                assert max(errors)<2.e-6,(link,max(errors))
                max_residual=max(max_residual,max(errors))
                continue
            # Authored components are in millimetres. Preserve original precision
            # when matching their scaled basis to their physical link frame.
            def optical_residual(m):
                scales=[math.dist((0,0,0),m[i:i+3]) for i in (0,4,8)]
                projected=[expected[j]*(scales[j//4] if j<12 else 1) for j in range(16)]
                return max(abs(x-y) for x,y in zip(projected,m))
            error=min(optical_residual(m) for m in instances)
        else:
            error=min(max(abs(x-y) for x,y in zip(expected,m)) for m in instances)
        assert error < .00004, (name,idx,error)
        max_residual = max(error,max_residual)
    return len(frame["poses"]),max_residual


def check(folder):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    receipt=read(folder/"studio.json")
    packed=folder/"layout.json.gz"
    model=read(packed)
    assert receipt["schema"] == "loadwise-factory-studio/1"
    assert digest(packed) == receipt["source"]["packed_layout_sha256"]
    assert hashlib.sha256(gzip.decompress(packed.read_bytes())).hexdigest() == receipt["source"]["layout_sha256"]
    assert receipt["definition"]["source_instances"] == len(model["instances"])
    assert receipt["definition"]["geometry_count"] == len(model["geometry"])
    assert set(receipt["views"]) == set(model["cameras"])
    assert {"hall","storage","outfeed","inspection"}.issubset(receipt["views"])
    assert receipt["samples_setting"] == 192 and "PathTracing" in receipt["renderer"]
    for name,given in receipt["environment_sha256"].items():
        assert digest(ROOT/name) == given
    assert (receipt["definition"]["inspection_wheel_hubs"] == 2 or
            receipt["definition"].get("inspection_source_components",0)>3)
    assert receipt["definition"]["packed_cartons"] > 2
    for filename,given in receipt["code_sha256_lf"].items():
        raw=(ROOT/filename).read_bytes().replace(b"\r\n",b"\n")
        assert hashlib.sha256(raw).hexdigest() == given, filename
    comparison=receipt.get("comparison")
    if comparison:
        assert digest(folder/comparison["file"]) == comparison["sha256"]
        assert digest(folder/comparison["browser_file"]) == comparison["browser_sha256"]
    sheet=receipt.get("camera_comparison")
    if sheet:
        assert digest(folder/sheet["file"]) == sheet["sha256"] and set(sheet["pairs"]) == set(receipt["views"])
        for name,pair in sheet["pairs"].items():
            assert pair["photo_sha256"] == receipt["views"][name]["sha256"]
            assert pair["browser_dimensions"] == [1600,900]
    counts = {"photos":0,"joined_links":0,"sensor_marks":0,"worst_reprojection_px":0.0}
    counts["scout_surface_to_body_center_m"]=scout_sightline(model)
    counts["scout_body_and_wheel_span_px"]=scout_framing(model)
    for name, shot in receipt["views"].items():
        path=folder/shot["file"]
        assert digest(path) == shot["sha256"] and jpeg_dimensions(path) == (2560,1440)
        assert [shot["width"],shot["height"]] == receipt["native_resolution"] == [2560,1440]
        assert shot["pose_source"] == model["sources"][name]
        assert shot["camera"] == model["cameras"][name]
        n,_=verify_actors(name,shot,model)
        counts["joined_links"]+=n
        counts["photos"]+=1
        for key,mark in shot["anchors"].items():
            assert mark["world_m"] == model["anchors"][key]
            uv, visible=project(shot["camera"],model["anchors"][key])
            assert math.dist(uv,mark["uv"]) < 1.e-7 and visible == mark["visible"]
            if not visible:
                continue
            center,n=inspect_patch(mark["sensor_patch"])
            assert n == mark["pixel_count"] and math.dist(center,mark["measured_px"]) < 1.e-8
            error=math.dist(center,[uv[0]*2560-.5,uv[1]*1440-.5])
            assert abs(error-mark["error_px"]) < 1.e-6 and error <= 3
            counts["worst_reprojection_px"]=max(error,counts["worst_reprojection_px"])
            counts["sensor_marks"]+=1
        target={"hall":"cell-a","storage":"cell-a","outfeed":"cell-b"}.get(name)
        if name=="inspection" and shot["camera"]["projectionMatrix"][11]==0:
            target="service"
        if target:
            assert shot["anchors"][target]["visible"]
        elif name in ("aisle","line","inspection"):
            assert math.isclose(shot["camera"]["projectionMatrix"][11],-1)
        else:
            raise ValueError("Unknown photographic view "+name)
    return counts


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",nargs="?",type=Path,default=ROOT/"results/factory-studio")
    print(json.dumps(check(parser.parse_args().folder),indent=2))
