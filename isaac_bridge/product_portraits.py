"""Photograph two recorded vehicle assemblies on an original seamless inspection floor.

The input is an evaluated Vehicle Studio frame. Retain only the measured links of the
vehicle and carried load for this product view. The warehouse and station are omitted.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.studio_atlas import make_meshes, verify


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assembly(data):
    import numpy as np
    scout = data["anchor"] == "body"
    ignored = {"floor", "source", "receiver", "shelf", "mother", "north_wall", "south_wall", "cart"}
    selected = [part for part in data["instances"] if part["link"] and part["link"] not in ignored
                and not (scout and part["link"].startswith("wheel_"))]
    if not selected or not any(p["link"] == data["anchor"] for p in selected):
        raise ValueError("Missing a measured primary body")
    lower, upper = np.full(3, np.inf), np.full(3, -np.inf)
    for part in selected:
        vertices = np.array(data["geometry"][part["geometry"]]["position"]).reshape(-1,3)
        transform = np.array(part["matrix"]).reshape(4,4)
        world = vertices @ transform[:3,:3] + transform[3,:3]
        lower = np.minimum(lower, world.min(axis=0))
        upper = np.maximum(upper, world.max(axis=0))
    return dict(data,instances=selected), lower, upper


def setup(stage, source, texture, shot, ground_z=0.):
    import numpy as np
    from pxr import Gf, UsdGeom, UsdLux
    from isaac_bridge.industrial_gallery import quad
    from isaac_bridge.finish import material
    clean, low, high = assembly(source)
    center = (low+high)/2
    length = float(max(high-low))
    if not .06 < length < 2.2:
        raise ValueError(f"Implausible vehicle bounding box {low} {high}")
    world = UsdGeom.Xform.Define(stage,"/World")
    stage.SetDefaultPrim(world.GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage,1.)
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    tris = make_meshes(stage,clean,texture)
    # The capture has no animated physics. Wheel height comes from the archived physics world.
    quad(stage,"/World/StudioFloor",[(-90,-90,ground_z),(90,-90,ground_z),(90,90,ground_z),(-90,90,ground_z)],
         material(stage,"PhotographyFloor",(.34,.375,.375),.77,.018))
    dome=UsdLux.DomeLight.Define(stage,"/World/Ambient")
    dome.CreateColorAttr((.87,.93,1.));dome.CreateIntensityAttr(195.)
    def lamp(name,where,size,energy,tint):
        rect=UsdLux.RectLight.Define(stage,"/World/"+name)
        rect.CreateWidthAttr(length*size[0]);rect.CreateHeightAttr(length*size[1])
        rect.CreateIntensityAttr(energy);rect.CreateColorAttr(tint)
        eye=center+length*np.array(where)
        rect.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*center),Gf.Vec3d(0,0,1)).GetInverse())
    lamp("Softbox",(.72,-1.05,1.5),(1.18,1.40),6600.,(1.,.92,.81))
    lamp("Edge",(-.73,.53,1.05),(.37,1.65),8200.,(.76,.91,1.))
    lamp("Bounce",(1.29,.85,.63),(1.18,.82),3650.,(.87,.95,1.))
    lamp("Strip",(-.40,-1.18,.56),(.18,.75),3300.,(1.,.94,.86))
    look=np.array([1.4,-.80,.53] if shot=="scout-grip" else ([.87,-1.12,.48] if shot!="scout-recovery" else [.85,-1.1,.71]))
    look/=np.linalg.norm(look)
    vertical=26.*math.pi/180
    side=np.cross([0.,0.,1.],look);side/=np.linalg.norm(side);up=np.cross(look,side)
    extent=0.
    for part in clean["instances"]:
        p=np.array(clean["geometry"][part["geometry"]]["position"]).reshape(-1,3)
        m=np.array(part["matrix"]).reshape(4,4)
        offset=p@m[:3,:3]+m[3,:3]-center
        fitted=offset@look+np.maximum(np.abs(offset@up)/math.tan(vertical/2),np.abs(offset@side)/(math.tan(vertical/2)*16/9))
        extent=max(extent,float(fitted.max()))
    eye=center+look*extent*1.12
    camera=UsdGeom.Camera.Define(stage,"/World/ProductCamera")
    camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*center),Gf.Vec3d(0,0,1)).GetInverse())
    camera.CreateFocalLengthAttr(.55)
    camera.CreateVerticalApertureAttr(2*.55*math.tan(vertical/2))
    camera.CreateHorizontalApertureAttr(2*.55*math.tan(vertical/2)*16/9)
    camera.CreateClippingRangeAttr(Gf.Vec2f(.001,300))
    camera.CreateFStopAttr(0.)
    return dict(eye_m=eye.tolist(),target_m=center.tolist(),field_of_view_deg=26.,bbox_m=[low.tolist(),high.tolist()],
                triangles=tris,links=sorted({p["link"] for p in clean["instances"]}),ground_z_m=ground_z)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames",type=Path,default=ROOT/"build/studio-frames")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--cases",type=int,nargs="+",choices=[0,8,23,26],default=[8,23,26])
    parser.add_argument("--width",type=int,choices=[1920,2560,3840],default=2560)
    parser.add_argument("--samples",type=int,default=128)
    args=parser.parse_args()
    if not 24<=args.samples<=512:parser.error("Use 24 to 512 samples")
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):parser.error("Choose an empty result directory")
    from isaacsim import SimulationApp
    height=args.width*9//16
    app=SimulationApp({"headless":True,"width":640,"height":360,"multi_gpu":False,"renderer":"RayTracedLighting"})
    try:
        import carb
        import numpy as np
        import omni.usd, omni.timeline
        import omni.replicator.core as rep
        from PIL import Image
        from pxr import UsdGeom
        from isaac_bridge.industrial_gallery import textures
        from isaac_bridge.render_replay import properties
        tex=textures(ROOT/"build/industrial-textures")
        settings=carb.settings.get_settings()
        rep.orchestrator.set_capture_on_play(False)
        for key,value in {"/rtx/post/tonemap/op":4,"/rtx/post/tonemap/filmIso":150.,"/rtx/post/tonemap/whitepoint":6200.,
                          "/rtx/post/motionblur/enabled":False,"/rtx/post/dof/enabled":False,"/rtx/pathtracing/totalSpp":args.samples,
                          "/rtx/pathtracing/spp":4,"/rtx/pathtracing/maxBounces":7,"/rtx/pathtracing/optixDenoiser/enabled":True}.items():
            settings.set(key,value)
        report=dict(mode="RECORDED REPLAY",purpose="Original studio lighting of archived vehicle and payload poses",renderer="Isaac Sim 6.2.0",
                    gpu=properties(),resolution=[args.width,height],requested_samples=args.samples,renderer_sha256=sha(Path(__file__)),photos=[])
        for i in args.cases:
            name={0:"cargo-rover",8:"four-wheel-lift",23:"scout-recovery",26:"scout-grip"}[i]
            framefile=args.frames/f"{i:02}.json"
            source,physical=verify(framefile)
            settings.set("/rtx/rendermode","RayTracedLighting")
            context=omni.usd.get_context();context.new_stage()
            timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit()
            geometry=setup(context.get_stage(),source,tex,name)
            camera=UsdGeom.Camera(context.get_stage().GetPrimAtPath("/World/ProductCamera"))
            across=2 if args.width==3840 else 1
            gutter=32 if across==2 else 0
            cw,ch=args.width//across,height//across
            tile_w,tile_h=cw+2*gutter,ch+2*gutter
            product=rep.create.render_product("/World/ProductCamera",(tile_w,tile_h))
            annotator=rep.AnnotatorRegistry.get_annotator("rgb");annotator.attach([product])
            try:
                for _ in range(32):app.update()
                settings.set("/rtx/rendermode","PathTracing");app.update()
                full_w=camera.GetHorizontalApertureAttr().Get()
                full_h=camera.GetVerticalApertureAttr().Get()
                rgb=np.empty((height,args.width,3),dtype=np.uint8)
                if across>1:
                    rep.orchestrator.step(rt_subframes=16,delta_time=0.,wait_for_render=True)
                    reference=np.asarray(annotator.get_data())[:,:,:3].copy()
                for row in range(across):
                    for col in range(across):
                        camera.GetHorizontalApertureAttr().Set(full_w*tile_w/args.width)
                        camera.GetVerticalApertureAttr().Set(full_h*tile_h/height)
                        camera.CreateHorizontalApertureOffsetAttr(full_w*((col+.5)/across-.5))
                        camera.CreateVerticalApertureOffsetAttr(full_h*(.5-(row+.5)/across))
                        app.update()
                        for _ in range(2):
                            rep.orchestrator.step(rt_subframes=max(8,args.samples//8),delta_time=0.,wait_for_render=True)
                        tile=np.asarray(annotator.get_data())[:,:,:3]
                        rgb[row*ch:(row+1)*ch,col*cw:(col+1)*cw]=tile[gutter:gutter+ch,gutter:gutter+cw]
                        print("Product tile",name,row,col,flush=True)
                reference_error=None
                if across>1:
                    def thumbnail(image):
                        return np.asarray(Image.fromarray(image).resize((192,108),Image.Resampling.BOX),dtype=float)
                    reference_error=float(np.abs(thumbnail(rgb)-thumbnail(reference)).mean())
                    if reference_error>12.0:
                        raise ValueError(f"Tiled optics differ from the full camera: {reference_error:.2f} mean RGB levels")
                if rgb.shape!=(height,args.width,3) or not 15<float(rgb.mean())<235 or float(rgb.std())<12:
                    raise ValueError(f"Invalid exposed portrait {name}, mean {rgb.mean()}")
                jpg=args.out/(name+".jpg");Image.fromarray(rgb).save(jpg,quality=96,subsampling=0)
                report["photos"].append(dict(file=jpg.name,sha256=sha(jpg),source_frame_sha256=sha(framefile),index=i,
                    directory=source["directory"],inputs=source["inputs"],run=source["run"],frame=source["frame"],
                    tiles_per_axis=across,guard_pixels=gutter,reference_rgb_mae=reference_error,
                    time_sim_s=physical["time_sim_s"],geometry=geometry,render_mode=settings.get("/rtx/rendermode")))
                print(name,jpg,round(float(rgb.mean()),2),flush=True)
            finally:
                annotator.detach([product]);product.destroy()
        (args.out/"portraits.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    finally:
        app.close()


if __name__=="__main__":
    main()
