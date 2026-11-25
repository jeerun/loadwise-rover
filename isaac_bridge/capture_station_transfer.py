"""Photograph a loose 1 kg case in transit and on its independent receiving stand."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_industrial_scout import ASSETS, CODE, EXTRA, SHOULDER, model_links
from isaac_bridge.check_endurance_media import jpeg_dimensions

SOURCE = ROOT / "results/shoulder-transfer/host-1ms"
ORIGINAL = ROOT / "results/scout-shoulder-v2"
SHOTS = {"carrying": 290, "delivered": 670}
# Set the tripod inside the stock aisle. The southern rack ends at y=-3.01 m.
CAMERA = dict(eye_m=[.43, -2.61, 1.075], target_m=[-.42, 0, .496], focal_length_mm=35.)
UHD = (3840, 2160)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def script_hashes():
    return {n: sha((ROOT/n).read_bytes().replace(b"\r\n", b"\n"))
            for n in (*CODE, *EXTRA, "isaac_bridge/capture_station_transfer.py", "isaac_bridge/product_motion.py")}


def inputs():
    blobs = {n: (SOURCE/n).read_bytes() for n in
             ("frames.ndjson.gz", "receipt.json", "world.sdf", "contact-times.json.gz")}
    report = json.loads(blobs["receipt.json"])
    assert all(report["gates"].values()) and report["model"] == SHOULDER and report["timestep_s"] == .001
    assert all(sha(v) == report["files_sha256"][n] for n, v in blobs.items() if n != "receipt.json")
    frames = [json.loads(line) for line in gzip.decompress(blobs["frames.ndjson.gz"]).splitlines()]
    contacts = json.loads(gzip.decompress(blobs["contact-times.json.gz"]))
    review = json.loads((SOURCE.parent/"review.json").read_bytes())
    actual, old = ET.fromstring(blobs["world.sdf"]), ET.parse(ORIGINAL/"native/motion/world.sdf")
    links = {}
    for name in ("balance_scout", "source_table", "specimen"):
        path = f".//model[@name='{name}']"
        ref = ET.tostring(old.find(path))
        assert ref == ET.tostring(actual.find(path))
        links[name] = sha(ref)
    mesh_path = ORIGINAL/"mechanism.json.gz"
    model = json.loads(gzip.decompress(mesh_path.read_bytes()))
    assert model["source_world_sha256"] == sha((ORIGINAL/"native/motion/world.sdf").read_bytes())
    shots = {}
    for name, seq in SHOTS.items():
        frame = frames[seq-1]
        row = review["frames"][seq-1]
        t = row["time_s"]
        assert frame["seq"] == row["seq"] == seq and frame["time_s"] == t
        assert frame["session_id"] == review["run_id"] == report["run_id"]
        active = {k for k, times in contacts.items() if "specimen::" in k and t in times}
        for flag, selector in (("left_pad", "::pad_l::face"), ("right_pad", "::pad_r::face"),
                               ("receiver_contact", "receiver_table::receiver::support"), ("source_contact", "source_table::")):
            assert row[flag] == any(selector in k for k in active)
        assert (row["left_pad"], row["right_pad"], row["source_contact"], row["receiver_contact"]) == (
            name == "carrying", name == "carrying", False, name == "delivered")
        assert row["case_xyz_m"] == frame["poses"][frame["links"].index("specimen")][:3]
        shots[name] = {**row, "contacts": sorted(active), "pose_sha256": sha(json.dumps(
            frame["poses"], separators=(",", ":")).encode())}
    proof = dict(run_id=report["run_id"], source=SOURCE.relative_to(ROOT).as_posix(), mode="HOST REFERENCE",
                 model_id=report["model"], mass_kg=review["mass_kg"], timestep_s=report["timestep_s"],
                 geometry_scope="Original optical Scout, case and source fixture on byte-identical SDF subtrees",
                 matching_sdf_sha256=links, mesh_sha256=sha(mesh_path.read_bytes()),
                 source_files_sha256={n:sha(v) for n,v in blobs.items()}, source_x_m=review["source_x_m"],
                 receiver_x_m=review["receiver_x_m"], support_z_m=review["support_z_m"])
    return frames, shots, model, actual, proof


def receiving_fixture(stage, world, ops):
    from pxr import UsdGeom
    from isaac_bridge.finish import material, shell
    from isaac_bridge.industrial_vehicle import cylinder
    parent = "/World/Rig/receiver"
    ops["receiver"] = UsdGeom.Xform.Define(stage, parent).AddTransformOp()
    steel = material(stage,"ReceivingStandPowder",(.095,.180,.163),.46,.55)
    zinc = material(stage,"ReceivingStandContact",(.36,.42,.40),.36,.78)
    for v in world.findall(".//model[@name='receiver_table']/link/visual"):
        center = [float(x) for x in v.findtext("pose").split()]
        size = [float(x) for x in v.findtext("geometry/box/size").split()]
        name = v.attrib["name"]
        assert center[3:] == [0,0,0]
        shell(stage,parent+"/"+name,center[:3],size,.0014 if name=="support" else .003,
              zinc if name=="support" or name.endswith("foot") else steel)
        if name.endswith("foot"):
            for i,(dx,dy) in enumerate(((-.051,-.050),(-.051,.050),(.051,-.050),(.051,.050))):
                cylinder(stage,parent+"/"+name+"Screw"+str(i),(center[0]+dx,center[1]+dy,center[2]+size[2]/2+.002),.0058,.004,"Z",zinc)


def capture(folder, preview):
    frames, shots, model, world, proof = inputs()
    code = script_hashes()
    from isaacsim import SimulationApp
    folder.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,disable_viewport_updates=True,width=640,height=360,
                           multi_gpu=False,renderer="PathTracing",fast_shutdown=False))
    try:
        import carb,numpy as np,omni.replicator.core as rep,omni.timeline,omni.usd
        from pxr import Gf,Usd,UsdGeom
        from PIL import Image
        from isaac_bridge.capture_scout_grip import assemble
        from isaac_bridge.scout_factory_station import station
        from isaac_bridge.industrial_shoulder_lighting import assembly_backdrop
        from isaac_bridge.product_motion import rigid
        ctx=omni.usd.get_context()
        ctx.new_stage()
        stage=ctx.get_stage()
        clock=omni.timeline.get_timeline_interface()
        clock.pause()
        clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        dim = (1440,810) if preview else UHD
        spp = 56 if preview else 320
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            ops,_,scene=assemble(stage,model,Path(tmp),model_links(SHOULDER),CAMERA)
            backdrop=station(stage,Path(tmp))
            assembly_backdrop(stage)
            receiving_fixture(stage,world,ops)
            settings={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/totalSpp":spp,
                      "pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True,
                      "post/tonemap/op":4,"post/tonemap/whitepoint":6200.,"post/tonemap/filmIso":230.,
                      "post/aa/op":0,"post/dof/enabled":False,"post/motionblur/enabled":False}
            for key,value in settings.items():carb.settings.get_settings().set("/rtx/"+key,value)
            prod=rep.create.render_product("/World/PickupCamera",dim)
            rgb=rep.AnnotatorRegistry.get_annotator("rgb")
            rgb.attach([prod])
            for name,row in shots.items():
                frame=frames[row["seq"]-1]
                assert set(frame["links"])==set(ops)|{"floor"}
                err=0.
                for key,op in ops.items():
                    matrix=rigid(frame["poses"][frame["links"].index(key)])
                    op.Set(Gf.Matrix4d(matrix.tolist()))
                    measured=UsdGeom.Xformable(op.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
                    err=max(err,float(np.max(abs(np.array(measured)-matrix))))
                assert err<1.e-8
                for _ in range(7):app.update()
                start=time.perf_counter()
                rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
                elapsed=time.perf_counter()-start
                px=np.ascontiguousarray(rgb.get_data()[:,:,:3])
                assert px.shape==(dim[1],dim[0],3) and px[::8,::8].std()>18 and not clock.is_playing()
                path=folder/(name+".jpg")
                Image.fromarray(px).save(path,quality=97,subsampling=0)
                row.update(file=path.name,sha256=sha(path.read_bytes()),width=dim[0],height=dim[1],
                           worst_transform_error=err,registered_links=sorted(ops),render_wall_s=elapsed)
            rgb.detach([prod])
            prod.destroy()
            if not preview:
                assert script_hashes()==code
                record=dict(**proof,schema="loadwise-shoulder-transfer-optics/1",shots=shots,
                            renderer="Isaac Sim 6.2 PathTracing",camera=CAMERA,settings=settings,backdrop=backdrop,
                            gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version","--format=csv,noheader"],text=True).strip(),
                            source_assets_sha256={s:sha((ROOT/s).read_bytes()) for s in ASSETS},code_sha256_lf=code)
                (folder/"camera.json").write_text(json.dumps(record,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        ctx.close_stage()
    except BaseException:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        raise
    finally:
        app.close()


def verify(folder):
    if not __debug__:raise RuntimeError("Run this verification with assertions enabled")
    frames,shots,_,_,proof=inputs()
    record=json.loads((folder/"camera.json").read_bytes())
    assert all(record[k]==v for k,v in proof.items()) and record["code_sha256_lf"]==script_hashes()
    assert record["camera"]==CAMERA and record["settings"]["pathtracing/totalSpp"]==320
    assert all(sha((ROOT/s).read_bytes())==v for s,v in record["source_assets_sha256"].items())
    for name,witness in shots.items():
        shot=record["shots"][name]
        assert all(shot[k]==v for k,v in witness.items()) and shot["worst_transform_error"]<1e-8
        assert set(shot["registered_links"]) | {"floor"} == set(frames[shot["seq"]-1]["links"])
        image=folder/shot["file"]
        assert jpeg_dimensions(image)==(shot["width"],shot["height"])==UHD and sha(image.read_bytes())==shot["sha256"]
    print(json.dumps({n:{k:s[k] for k in ("seq","time_s","sha256")} for n,s in record["shots"].items()}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--output",type=Path)
    group.add_argument("--verify",type=Path)
    p.add_argument("--preview",action="store_true")
    args=p.parse_args()
    if args.verify:verify(args.verify)
    else:capture(args.output,args.preview)
