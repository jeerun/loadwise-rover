"""Registered empty shipping-aisle RGB/depth backplates and an HDR reflection probe."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge import capture_square_factory as studio

ARCHIVE = ROOT / "results/endurance-review/factory-square/drive-plates"
SIGNED = ROOT / "results/endurance-review/factory-square/isaac"
STATIONS = {"start": 39.60, "gate": 42.60, "dock": 46.30}
SIZE = (1920, 1080)
GEOMETRY = "ab8190636c34a9aee35ee0c6b5bbf33f026bae76b76e1e18ad7ae1f86a5f1ec8"
PAGE = "6334c0d6c1dd553e7b9dd4a4bf027b9fc8ff12892ab137493a0d6c5eac5a5865"
HERE = ("isaac_bridge/capture_square_drive_plates.py", "isaac_bridge/export_drive_owners.mjs")
FACE_SIZE = 256


def file_hash(data):
    return hashlib.sha256(data).hexdigest()


def project(p, eye, aim, np):
    forward = np.array(aim) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    delta = p - eye
    z = delta @ forward
    return np.c_[960 + (delta @ right) * (1920*39.5/36) / z,
                 540 - (delta @ up) * (1080*39.5/20.25) / z], z


def pack_depth(depth,np):
    valid=np.isfinite(depth)&(depth>0)&(depth<65.535)
    mm=np.full(depth.shape,65535,dtype=np.uint16)
    mm[valid]=np.rint(np.clip(depth[valid]*1000,1,65534)).astype(np.uint16)
    packed=np.zeros((*depth.shape,3),dtype=np.uint8);packed[:,:,0]=mm>>8;packed[:,:,1]=mm&255
    return mm,packed,valid


def restore_for_depth(stage,geometry,instances,np):
    from pxr import Gf, UsdGeom, Vt
    for idx,(_,gi,mi,mat) in enumerate(instances):
        g=geometry[gi]; target=UsdGeom.Mesh.Define(stage,"/World/DonorDepth/Part"+str(idx))
        target.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(g["p"]).reshape(-1,3)))
        indices=g["i"].astype(np.int32)
        target.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(indices))
        target.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(indices)//3,3,dtype=np.int32)))
        target.CreateSubdivisionSchemeAttr("none");target.CreateDoubleSidedAttr(True)
        target.AddTransformOp().Set(Gf.Matrix4d(*mat))


def render_probe(app, rep, stage, out, config, np):
    import cv2
    from pxr import Gf, UsdGeom
    probe = [42.60, 1.50, .48]
    cam = UsdGeom.Camera.Define(stage,"/World/LaneProbe")
    cam.CreateHorizontalApertureAttr(36.); cam.CreateVerticalApertureAttr(36.); cam.CreateFocalLengthAttr(18.)
    cam.CreateClippingRangeAttr((.025,350.)); op = cam.AddTransformOp()
    product = rep.create.render_product(str(cam.GetPath()),(FACE_SIZE,FACE_SIZE))
    hdr = rep.AnnotatorRegistry.get_annotator("HdrColor"); hdr.attach([product])
    config.set("/rtx/pathtracing/totalSpp",96)
    # In Three's equirectUV shader longitude is atan(z,x), latitude asin(y).
    # Author each pinhole in the same world axes as the WebGL rover (Z is up).
    u=(np.arange(1024)+.5)*(2*math.pi/1024)-math.pi
    latitude=math.pi/2-(np.arange(512)+.5)*math.pi/512
    cs=np.cos(latitude)[:,None]
    dirs=np.stack(np.broadcast_arrays(cs*np.cos(u),np.sin(latitude)[:,None],cs*np.sin(u)),axis=2)
    result=np.zeros((512,1024,3),dtype=np.float32)
    major=np.argmax(np.abs(dirs),axis=2); touched=np.zeros(major.shape,dtype=bool); faces={}
    for axis in range(3):
        for sign in (1,-1):
            forward=np.eye(3)[axis]*sign
            preferred_up=np.array([0.,0.,1.] if axis!=2 else [0.,1.,0.])
            right=np.cross(forward,preferred_up);up=np.cross(right,forward)
            target=np.asarray(probe)+forward
            op.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*probe),Gf.Vec3d(*target),Gf.Vec3d(*up)).GetInverse())
            for _ in range(5): app.update()
            rep.orchestrator.step(rt_subframes=12,delta_time=0,wait_for_render=True)
            frame=np.asarray(hdr.get_data())
            studio.require(frame.shape==(FACE_SIZE,FACE_SIZE,4) and frame.dtype==np.float16,"Probe requires native RGBA16F")
            rgb=np.maximum(frame[:,:,:3].astype(np.float32),0)
            studio.require(np.isfinite(rgb).all() and rgb.max()>0,"Invalid probe color")
            name=("+" if sign>0 else "-")+"XYZ"[axis]
            faces[name]=dict(rgba16f_sha256=file_hash(frame.tobytes()),min_rgb=float(rgb.min()),max_rgb=float(rgb.max()),up=up.tolist())
            mask=(major==axis)&((dirs[:,:,axis]*sign)>0)
            v=dirs[mask];z=v@forward
            # Bilinear sampling inside the same original 90-degree shutter.
            x=np.clip((.5+.5*(v@right)/z)*FACE_SIZE-.5,0,FACE_SIZE-1)
            y=np.clip((.5-.5*(v@up)/z)*FACE_SIZE-.5,0,FACE_SIZE-1)
            x0=x.astype(int);y0=y.astype(int);x1=np.minimum(x0+1,FACE_SIZE-1);y1=np.minimum(y0+1,FACE_SIZE-1)
            fx=(x-x0)[:,None];fy=(y-y0)[:,None]
            result[mask]=(1-fy)*((1-fx)*rgb[y0,x0]+fx*rgb[y0,x1])+fy*((1-fx)*rgb[y1,x0]+fx*rgb[y1,x1])
            touched|=mask
    hdr.detach([product]);product.destroy()
    studio.require(touched.all() and result.max()>1.0,"Missing full angular or HDR coverage")
    path=out/"square-drive.hdr"
    studio.require(cv2.imwrite(str(path),np.ascontiguousarray(result[:,:,::-1])),"RGBE encoding failed")
    back=cv2.imread(str(path),cv2.IMREAD_UNCHANGED)[:,:,::-1]
    error=np.abs(back-result).max(axis=2)/np.maximum(result.max(axis=2),1e-8)
    studio.require(float(error.max())<.009,"Decoded probe exceeds RGBE quantization")
    return dict(file=path.name,sha256=studio.sha(path),bytes=path.stat().st_size,eye_m=probe,dimensions=[1024,512],
                face_dimensions=[FACE_SIZE,FACE_SIZE],faces=faces,renderer_aov="HdrColor RGBA16F",projection="Three equirectUV; u=.5 at +X, u=.75 at +Z, top at +Y",
                encoding="Radiance RGBE",min_rgb=float(back.min()),max_rgb=float(back.max()),p99_rgb=float(np.percentile(back,99)),
                capture_spp=96,max_relative_rgbe_error=float(error.max()))


def produce(args):
    import numpy as np
    from isaacsim import SimulationApp
    model=studio.read(args.scene); owners=studio.read(args.owners); photo=studio.read(SIGNED/"camera.json")
    studio.require(owners["source_page_sha256"]==model["source_page_sha256"]==PAGE and owners["geometry_sha256"]==GEOMETRY
                   and owners["stage_sha256"]==studio.sha(args.scene)==photo["scene_sha256"],"Unregistered donor scene")
    studio.require(owners["poses"]==model["shipping_poses"] and len(owners["remove"])==9,"Rover identities differ")
    indices=[i for values in owners["remove"].values() for i in values]; excluded=set(indices)
    studio.require(len(indices)==len(excluded)==201 and owners["total_instances"]==len(model["instances"])==9663,"Incomplete optical exclusion")
    site,_=studio.registration(model)
    rover_instances=[model["instances"][i] for i in sorted(excluded)]
    model["instances"]=[v for i,v in enumerate(model["instances"]) if i not in excluded]
    studio.decode(model,np)
    args.out.mkdir(parents=True,exist_ok=True)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,renderer="PathTracing",fast_shutdown=False))
    try:
        import carb, omni.replicator.core as rep, omni.timeline, omni.usd
        from PIL import Image
        from pxr import Gf, Usd, UsdGeom
        from isaac_bridge.capture_mobile_battery import world
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        cache=args.scene.resolve().parent/"square-textures"
        stage_info=world(stage,cache,model,{},{"poses":{}})
        studio.survey_finishes(stage,cache,model,np);studio.workshop_materials(stage,cache,model,np);studio.lighting(stage,site)
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        settings=photo["settings"].copy();cfg=carb.settings.get_settings()
        for k,v in settings.items(): cfg.set("/rtx/"+k,v)
        cam=UsdGeom.Camera.Define(stage,"/World/DriveCamera");op=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateFocalLengthAttr(39.5)
        cam.CreateClippingRangeAttr((.045,350.))
        product=rep.create.render_product(str(cam.GetPath()),SIZE)
        hero=photo["views"]["carrier"]; views={}
        # Keep the original LDR-only AOV for the photograph. Depth is captured
        # separately with the scene clock paused, then the two pinholes are joined.
        for channel in ("rgb","distance_to_image_plane"):
            annot=rep.AnnotatorRegistry.get_annotator(channel);annot.attach([product])
            for name,x in STATIONS.items():
                offset=np.array([x-STATIONS["gate"],0.,0.])
                eye=np.asarray(hero["camera"]["eye_m"])+offset;aim=np.asarray(hero["camera"]["aim_m"])+offset
                matrix=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse()
                op.Set(matrix)
                for _ in range(5):app.update()
                rep.orchestrator.step(rt_subframes=(settings["pathtracing/totalSpp"]//8 if channel=="rgb" else 8),delta_time=0,wait_for_render=True)
                frame=np.asarray(annot.get_data())
                if channel=="rgb":
                    rgb=frame[:,:,:3];studio.require(rgb.shape==(1080,1920,3) and rgb.std()>18,"Invalid empty camera")
                    path=args.out/(name+".jpg");Image.fromarray(rgb).save(path,quality=95,subsampling=0)
                    view=cam.GetCamera(Usd.TimeCode.Default()).frustum
                    views[name]=dict(id=name,file=path.name,sha256=studio.sha(path),bytes=path.stat().st_size,
                        width=SIZE[0],height=SIZE[1],eye_m=eye.tolist(),aim_m=aim.tolist(),up=[0,0,1],station_x_m=x,
                        focal_mm=39.5,horizontal_aperture_mm=36.,vertical_aperture_mm=20.25,
                        vertical_fov_deg=math.degrees(2*math.atan(20.25/(2*39.5))),principal_point_px=[960,540],off_axis_shift=[0,0],
                        clip_m=[.045,350.],world_from_camera_row_matrix=np.asarray(matrix).tolist(),
                        usd_row_projection_matrix=np.asarray(view.ComputeProjectionMatrix()).tolist())
                    if name=="gate":
                        original=np.asarray(Image.open(SIGNED/hero["file"]).convert("RGB").resize(SIZE,Image.Resampling.LANCZOS))
                        sep=np.abs(original.astype(float)-rgb)
                        outside=sep[:int(.105*SIZE[1])]
                        inside=sep[int(.55*SIZE[1]):int(.84*SIZE[1]),int(.35*SIZE[0]):int(.68*SIZE[0])]
                        views[name]["source_comparison"]=dict(original_sha256=hero["sha256"],outside_top_mean_mae=float(outside.mean()),
                            former_vehicle_mean_mae=float(inside.mean()),former_vehicle_changed_fraction=float((inside.mean(axis=2)>10).mean()))
                else:
                    depth=np.squeeze(frame);studio.require(depth.shape==(1080,1920),"Invalid distance-to-image-plane buffer")
                    mm,packed,valid=pack_depth(depth,np)
                    if name=="gate": clean_depth=mm.copy()
                    path=args.out/(name+"-depth.png");Image.fromarray(packed).save(path,compress_level=9)
                    # Datum on aisle slab. The bottom ray reaches the unobstructed
                    # floor well inside this model's central 1.50 m transport lane.
                    floor=np.array([[x,1.50,.0014],[x+.15,1.50,.0014],[x+.3,1.50,.0014]])
                    uv,z=project(floor,eye,aim,np); witnesses=[]
                    for point,pixel,expected in zip(floor,uv,z):
                        px,py=np.floor(pixel).astype(int)
                        if 0<=px<1920 and 0<=py<1080:
                            witnesses.append(dict(world_m=point.tolist(),pixel_xy=[int(px),int(py)],projected_m=float(expected),measured_m=float(mm[py,px])*.001))
                    views[name].update(depth_file=path.name,depth_sha256=studio.sha(path),depth_bytes=path.stat().st_size,
                       valid_fraction=float(valid.mean()),min_depth_m=float(depth[valid].min()),depth_sha256_float32=file_hash(depth.astype("<f4").tobytes()),
                       registered_floor=witnesses)
                print("Captured",channel,name,flush=True)
            annot.detach([product])
        product.destroy()
        env=render_probe(app,rep,stage,args.out,cfg,np)
        restore_for_depth(stage,model["geometry"],rover_instances,np)
        op.Set(Gf.Matrix4d(*np.asarray(hero["matrix"]).ravel()))
        product=rep.create.render_product(str(cam.GetPath()),SIZE)
        full=rep.AnnotatorRegistry.get_annotator("distance_to_image_plane");full.attach([product])
        for _ in range(8):app.update()
        rep.orchestrator.step(rt_subframes=8,delta_time=0,wait_for_render=True)
        depth,packed,_=pack_depth(np.squeeze(np.asarray(full.get_data())),np)
        mask=depth.astype(np.int32)+2<clean_depth.astype(np.int32)
        studio.require(.035<mask.mean()<.38,"Missing depth silhouette of attended reference rover")
        full_path=args.out/"gate-with-car-depth.png";mask_path=args.out/"gate-car-mask.png"
        Image.fromarray(packed).save(full_path,compress_level=9);Image.fromarray(np.uint8(mask)*255).save(mask_path)
        registered_car=dict(depth_file=full_path.name,depth_sha256=studio.sha(full_path),mask_file=mask_path.name,
            mask_sha256=studio.sha(mask_path),mask_criterion="car-present forward distance >2mm closer than empty environment",
            mask_pixel_count=int(mask.sum()),native_rgb_sha256=hero["sha256"],restored_instances=len(rover_instances))
        full.detach([product]);product.destroy()
        result=dict(schema="loadwise-square-drive-plates/1",source_page_at_capture=PAGE,geometry_sha256=GEOMETRY,
            geometry_identity="SHA256(JSON.stringify([geometry,materials,instances])) of the frozen original square scene.",
            depth_encoding="distance_to_image_plane in metres from the pinhole; PNG RGB8 red=high byte green=low byte blue=0; 65535 = unknown/beyond 65.534m; rows top down",
            renderer="Isaac Sim 6.2 PathTracing",settings=settings,views=views,environment=env,
            gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
            removal=owners,reference_car=registered_car,remaining_instances=stage_info["instances"],stage_triangles=stage_info["triangles"],
            original_native_carrier=hero["source"],lighting_source_sha256_lf=studio.sha(ROOT/"isaac_bridge/capture_square_factory.py",True),
            source_sha256_lf={k:studio.sha(ROOT/k,True) for k in HERE},optical_physics_steps=0)
        (args.out/"plates.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    finally:
        app.close()


def verify(folder):
    from isaac_bridge.square_optical_provenance import source_matches
    r=studio.read(folder/"plates.json")
    studio.require(r['schema']=="loadwise-square-drive-plates/1" and r['geometry_sha256']==GEOMETRY and r['source_page_at_capture']==PAGE,"Unknown scene")
    witness=r["removal"]; groups=witness["remove"]; ids=[i for values in groups.values() for i in values]
    studio.require(set(groups)==set(witness["poses"]) and len(groups)==9 and all(groups.values()) and len(ids)==len(set(ids))==201
       and r["remaining_instances"]+len(ids)==witness["total_instances"]==9663 and r["optical_physics_steps"]==0,"Incomplete rover removal")
    for name in HERE:studio.require(source_matches(name,r["source_sha256_lf"][name]),"Capture script changed")
    studio.require(source_matches("isaac_bridge/capture_square_factory.py",r["lighting_source_sha256_lf"]),"Different studio lighting source")
    native=studio.read(ROOT/"results/endurance-v2/shipping-door/nominal/poses.json.gz")
    frame=next(v for v in native["frames"] if v["tick"]==528)
    for link,v in zip(native["link_order"]["rover"],frame["poses"]["rover"]):
        shift=witness["poses"][link]
        studio.require(max(abs(a-b) for a,b in zip(v[:3],shift[:3]))<1e-8 and abs(1-abs(sum(a*b for a,b in zip(v[3:],shift[3:]))))<1e-8,"Unbound source pose")
    studio.require(set(r["views"])==set(STATIONS),"Missing stations")
    for name,x in STATIONS.items():
        v=r["views"][name]; photo=folder/v["file"];depth=folder/v["depth_file"]
        studio.require(studio.sha(photo)==v["sha256"] and list(studio.jpeg_dimensions(photo))==list(SIZE),"Invalid photograph")
        blob=depth.read_bytes();studio.require(file_hash(blob)==v["depth_sha256"] and blob[:8]==b"\x89PNG\r\n\x1a\n" and
               struct.unpack(">IIBB",blob[16:26])==(*SIZE,8,2) and v["valid_fraction"]>.70,"Invalid depth attachment")
        studio.require(v["station_x_m"]==x and math.dist(v["eye_m"],[44.91+x-42.6,.29,.66])<1e-8 and
                       math.dist(v["aim_m"],[42.57+x-42.6,1.51,.405])<1e-8 and v["focal_mm"]==39.5 and v["off_axis_shift"]==[0,0],"Unmatched optical camera")
        studio.require(sum(abs(p["projected_m"]-p["measured_m"])<.04 for p in v["registered_floor"])>=2,"Unregistered depth datum")
    match=r["views"]["gate"]["source_comparison"]
    studio.require(match["outside_top_mean_mae"]<8 and match["former_vehicle_mean_mae"]>13 and match["former_vehicle_changed_fraction"]>.5,"Clean shutter registration failed")
    env=r["environment"];hdr=folder/env["file"]
    studio.require(studio.sha(hdr)==env["sha256"] and hdr.read_bytes().startswith(b"#?RADIANCE") and
       len(env["faces"])==6 and all(len(v["rgba16f_sha256"])==64 for v in env["faces"].values()) and env["max_rgb"]>1 and env["max_relative_rgbe_error"]<.009,"Invalid lighting probe")
    car=r["reference_car"];studio.require(car["restored_instances"]==201 and car["mask_pixel_count"]>70000 and
       studio.sha(folder/car["mask_file"])==car["mask_sha256"] and studio.sha(folder/car["depth_file"])==car["depth_sha256"],"Unbound car depth")
    print("PASS three native RGB/depth camera pairs, HUD-free room, 201 meshes removed from all nine source links, native six-face HDR probe.")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene",type=Path);ap.add_argument("--owners",type=Path)
    ap.add_argument("--out",type=Path,default=ARCHIVE);ap.add_argument("--check",action="store_true")
    args=ap.parse_args()
    if args.check:verify(args.out)
    elif not(args.scene and args.owners): ap.error("Capture requires --scene and --owners")
    else:produce(args)
