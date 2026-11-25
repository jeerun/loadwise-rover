"""Photograph the two measured industrial foot experiments inside the real-scale optical workcell."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_scout_grip import ASSETS, CODE, assemble, digest, jpeg_dimensions
from operator_ui.bake_industrial_scout import matrix, produced_boxes, radial

TRIAL=ROOT/"results/industrial-retention/active-1ms"
HOP=ROOT/"results/industrial-linear-hop/active-1ms"
ASSET=ROOT/"results/scout-industrial-grip/mechanism.json.gz"
SCRIPTS=(*CODE,"operator_ui/bake_industrial_scout.py","isaac_bridge/industrial_racks.py",
         "isaac_bridge/scout_factory_station.py","isaac_bridge/capture_recovery_contact.py")


def source(hop=False):
    folder=HOP if hop else TRIAL
    receipt=json.loads((folder/"receipt.json").read_bytes())
    assert receipt["mode"]=="HOST REFERENCE" and all(digest(folder/n)==h for n,h in receipt["recorded_sha256"].items())
    rows=[json.loads(s) for s in gzip.decompress((folder/"frames.ndjson.gz").read_bytes()).splitlines()]
    geometry=json.loads((folder/"geometry.json").read_bytes())
    if hop:
        assert receipt["outcome"]["whole_machine_airborne"] and receipt["outcome"]["terminal_balance"] and receipt["enabled"]
        row=max(rows,key=lambda f:f["telemetry"]["minimum_collider_z_m"])
        assert any(a<=row["time_s"]<=b for a,b in receipt["outcome"]["full_vehicle_airborne_intervals_s"])
        assert row["telemetry"]["min_foot_z_m"]>0 and row["telemetry"]["min_tire_z_m"]>0
        return receipt,row,geometry
    assert all(receipt["gates"].values()) and receipt["recovery"]=="active"
    contacts=json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes()))
    def supported(row):
        return all(any(abs(t-row["time_s"])<.0001 for a,ts in contacts.items()
                       if n+"_lever::foot" in a and "floor" in a for t in ts) for n in ("left","right"))
    candidate=[r for r in rows if r["telemetry"]["phase"]=="deploy" and abs(r["telemetry"]["pitch_deg"]+60)<5 and supported(r)]
    row=min(candidate,key=lambda r:abs(r["telemetry"]["pitch_deg"]+60))
    return receipt,row,geometry


def rig(physics,hop=False):
    asset=json.loads(gzip.decompress(ASSET.read_bytes())); shapes=asset["geometry"];parts=asset["instances"]
    parts[:]=[p for p in parts if p["link"] not in (("source","specimen") if hop else ("source",))]
    scene={q["name"]:q["visuals"] for q in physics["links"]}
    def add(link,name,geo,mat,pos,dims=(1,1,1)):
        parts.append(dict(link=link,part=name,material=mat,geometry=geo,matrix=matrix(*pos,dims)))
    def plate(link,name,center,dims,mat):
        g="guard_"+"_".join(str(x) for x in dims)
        if g not in shapes:shapes[g]=produced_boxes(*dims,.0015,.003)
        add(link,name,g,mat,center)
    if hop:
        for component in scene["body"][1:]:
            name=component["name"];x,y,z=component["pose"][:3];dx,dy,dz=component["size"]
            mat="powder" if "mount" in name else ("iron" if "motor" in name else "service")
            plate("body",name,(x,y,z),(dx,dy,dz),mat)
            if "guide" in name:
                plate("body","Wiper seal",(x,y,z-dz/2+.006),(dx+.001,dy+.001,.011),"charcoal")
            if "motor" in name:
                for ox in (-.040,.040):
                    for oy in (-.024,.024):
                        parts.append(dict(link="body",part="Captive motor screw",material="silver",geometry="servo_socket",
                                          matrix=matrix(x+ox,y+oy,z+dz/2+.0002,(.003,.001,.003),"Z")))
        for link in ("left_foot","right_foot"):
            shoe,shaft=scene[link]
            plate(link,"Machined square ram",shaft["pose"][:3],shaft["size"],"silver")
            x,y,z=shoe["pose"][:3];dx,dy,dz=shoe["size"]
            plate(link,"Shoe backing",(x,y,z+.0025),(dx,dy,dz-.005),"service")
            plate(link,"Sole at recorded lower face",(x,y,z-dz/2+.0025),(dx,dy,.005),"charcoal")
        assert {q["link"] for q in parts}==set(scene)-{"floor"}
        return asset
    for part in scene["body"][1:]:
        x,y,z=part["pose"][:3];dx,dy,dz=part["size"];name=part["name"]
        if name in ("keeper_left","keeper_right"):
            plate("body",name,(x,y,z),(dx,dy,dz),"service")
            for sign in (-1,1):
                plate("body","Bolted keeper edge",(x+sign*(dx/2-.005),y,z),(.010,dy+.001,dz),"iron")
                plate("body","Keeper clamp edge",(x,y,z+sign*(dz/2-.003)),(dx,dy+.001,.006),"silver")
                for zsign in (-1,1):
                    add("body","Panel through bolt","servo_socket","iron",(x+sign*(dx/2-.006),y,z+zsign*(dz/2-.009)),
                        (.0027,dy+.002,.0027))
        else:plate("body",name,(x,y,z),(dx,dy,dz),"iron" if "band" in name else "service")
    for side in ("left","right"):
        link=side+"_lever";beam,foot=scene[link]
        x,y,z=beam["pose"][:3];dx,dy,dz=beam["size"];radius=foot["radius"];end=foot["pose"][2]
        plate(link,"Folded ground strut",(x,y,z),(dx,dy,dz),"service")
        for sign in (-1,1):
            plate(link,"Stamped stiffener",(0,sign*(dy/2+.0004),z),(.024,.0014,.70*dz),"powder")
            add(link,"Ground lever pivot","round_boss","iron",(0,sign*dy/2,0),(.033,.010,.033))
            add(link,"Sealed pin","round_boss","silver",(0,sign*(dy/2+.006),0),(.019,.004,.019))
            add(link,"Pivot bolt","servo_socket","iron",(0,sign*(dy/2+.008),0),(.006,.003,.006))
            plate(link,"Strut inspection mark",(0,sign*(dy/2+.001),dz*.75),(.028,.001,.020),"accent")
        shapes["hemispherical_foot"]=radial([(radius*math.sin(a*math.pi/36),radius*math.cos(a*math.pi/36)) for a in range(-18,19)],64)
        add(link,"Spherical ground pad","hemispherical_foot","charcoal",tuple(foot["pose"][:3]))
    for part in scene["bumper_cart"]:
        plate("bumper_cart",part["name"],part["pose"][:3],part["size"],"orange" if part["name"]=="nose" else "powder")
    assert {q["link"] for q in parts}==set(scene)-{"floor"}
    return asset


def capture(out,hop=False):
    receipt,row,geom=source(hop);asset=rig(geom,hop)
    hashes={n:hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for n in SCRIPTS}
    out.mkdir(parents=True,exist_ok=False)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb,numpy as np,omni.usd,omni.timeline,omni.replicator.core as rep
        from pxr import Gf
        from PIL import Image
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.scout_factory_station import station
        from isaac_bridge.finish import material,shell
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        for k,v in {"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/totalSpp":320,"pathtracing/maxBounces":8,
                    "pathtracing/optixDenoiser/enabled":True,"post/tonemap/op":4,"post/tonemap/whitepoint":6200.,
                    "post/tonemap/filmIso":225.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0}.items():cfg.set("/rtx/"+k,v)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as temp:
            camera=(dict(eye_m=(2.10,-1.06,.385),target_m=(.02,0,.437),focal_length_mm=43.) if hop else
                    dict(eye_m=(-2.11,-1.78,1.03),target_m=(-.72,0,.290),focal_length_mm=41.))
            ops,_,scene=assemble(stage,asset,Path(temp),set(row["links"])-{"floor"},camera)
            stage_info=station(stage,Path(temp))
            for link,pose in zip(row["links"],row["poses"],strict=True):
                if link in ops:ops[link].Set(Gf.Matrix4d(rigid(pose).tolist()))
            # The real cart is constrained by a world-fixed X-axis prismatic
            # joint. This stationary fixture illustrates its guide rails.
            mat=material(stage,"ImpactGuide",(.25,.31,.32),.36,.68)
            if hop:
                # Separate low staff bolted to the floor outside the rig
                # footprint. Its 10 mm graduations are visual scale cues.
                x,y=-.16,1.03
                shell(stage,"/World/FloorStaffFoot",(x,y,.006),(.085,.074,.012),.002,mat)
                staff=material(stage,"StaffCoating",(.37,.39,.38),.61,.28)
                black=material(stage,"StaffInk",(.035,.045,.040),.65)
                shell(stage,"/World/FloorStaff",(x,y,.149),(.007,.055,.274),.001,staff)
                for i in range(2,29):
                    wide=.034 if i%5==0 else .015
                    shell(stage,f"/World/StaffGrad{i}",(x+.0037,y+.027-wide/2,i*.010),
                          (.0006,wide,.0012 if i%5==0 else .0007),.0001,black)
            else:
                for i,y in enumerate((-.132,.132)):
                    shell(stage,"/World/ImpactRail"+str(i),(.70,y,.285),(1.20,.046,.058),.004,mat)
                    for j,x in enumerate((.26,1.14)):
                        shell(stage,f"/World/ImpactLeg{i}{j}",(x,y,.13),(.054,.046,.258),.004,mat)
            prod=rep.create.render_product("/World/PickupCamera",(3840,2160));rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([prod])
            for _ in range(7):app.update()
            rep.orchestrator.step(rt_subframes=40,delta_time=0.,wait_for_render=True)
            pixels=np.asarray(rgb.get_data())[:,:,:3]
            assert pixels.shape==(2160,3840,3) and pixels.std()>15 and not clock.is_playing()
            key="apex" if hop else "recovery"
            dest=out/(key+".jpg");Image.fromarray(pixels).save(dest,quality=97,subsampling=0)
            data=dict(run_id=receipt["run_id"],seq=row["seq"],time_s=row["time_s"],width=3840,height=2160,file=dest.name,sha256=digest(dest),
                      mode=receipt["mode"],source=(HOP if hop else TRIAL).relative_to(ROOT).as_posix(),source_files_sha256=receipt["recorded_sha256"],
                      mechanism_sha256=digest(ASSET),source_code_sha256_lf=hashes,optical_assets={n:digest(ROOT/n) for n in ASSETS},
                      renderer="Isaac Sim 6.2 PathTracing",samples_setting=320,camera=scene,station=stage_info,telemetry=row["telemetry"],
                      pose_sha256=hashlib.sha256(json.dumps(row["poses"],separators=(",",":")).encode()).hexdigest())
            if hop:data.update(full_resolution_solver=receipt["outcome"],photographic_gap_m=row["telemetry"]["minimum_collider_z_m"])
            else:data["keeper_side_material"]="Opaque folded steel; the two recorded lid straps leave an inspection opening."
            rgb.detach([prod]);prod.destroy()
            if hop:
                frames=[json.loads(line) for line in gzip.decompress((HOP/"frames.ndjson.gz").read_bytes()).splitlines()]
                start,finish=receipt["outcome"]["full_vehicle_airborne_intervals_s"][0]
                drive=max((r for r in frames if r["time_s"]<start and r["telemetry"]["phase"]=="push"
                           and r["telemetry"]["min_foot_z_m"]<.0001),key=lambda r:r["time_s"])
                landed=next(r for r in frames if r["time_s"]>finish and r["telemetry"]["min_tire_z_m"]<.0001)
                prod=rep.create.render_product("/World/PickupCamera",(1280,720))
                rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([prod])
                cfg.set("/rtx/pathtracing/totalSpp",96)
                montage=Image.new("RGB",(3840,720));sampled=[]
                for index,f in enumerate((drive,row,landed)):
                    for link,pose in zip(f["links"],f["poses"],strict=True):
                        if link in ops:ops[link].Set(Gf.Matrix4d(rigid(pose).tolist()))
                    for _ in range(3):app.update()
                    rep.orchestrator.step(rt_subframes=12,delta_time=0.,wait_for_render=True)
                    p=np.asarray(rgb.get_data())[:,:,:3]
                    assert p.shape==(720,1280,3) and not clock.is_playing()
                    montage.paste(Image.fromarray(p),(1280*index,0))
                    sampled.append(dict(seq=f["seq"],time_s=f["time_s"],telemetry=f["telemetry"],
                                        pose_sha256=hashlib.sha256(json.dumps(f["poses"],separators=(",",":")).encode()).hexdigest()))
                strip=out/"jump-sequence.jpg";montage.save(strip,quality=96,subsampling=0)
                data["sequence"]=dict(file=strip.name,sha256=digest(strip),width=3840,height=720,panel_size=[1280,720],
                                      sequence="Powered feet / highest sampled flight / wheel landing",frames=sampled)
                rgb.detach([prod]);prod.destroy()
            (out/(key+"-camera.json")).write_text(json.dumps(data,indent=2)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:app.close()


def verify(folder,hop=False):
    receipt,row,geom=source(hop);rig(geom,hop)
    d=json.loads((folder/("apex-camera.json" if hop else "recovery-camera.json")).read_bytes())
    assert d["run_id"]==receipt["run_id"] and row["seq"]==d["seq"] and row["time_s"]==d["time_s"]
    assert d["source_files_sha256"]==receipt["recorded_sha256"] and d["telemetry"]==row["telemetry"]
    assert d["source_code_sha256_lf"]=={n:hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for n in SCRIPTS}
    assert d["optical_assets"]=={n:digest(ROOT/n) for n in ASSETS} and d["mechanism_sha256"]==digest(ASSET)
    assert d["pose_sha256"]==hashlib.sha256(json.dumps(row["poses"],separators=(",",":")).encode()).hexdigest()
    assert jpeg_dimensions(folder/d["file"])==(3840,2160) and digest(folder/d["file"])==d["sha256"]
    if hop:
        assert d["full_resolution_solver"]==receipt["outcome"] and d["photographic_gap_m"]==row["telemetry"]["minimum_collider_z_m"]
        seq=d["sequence"];assert digest(folder/seq["file"])==seq["sha256"] and jpeg_dimensions(folder/seq["file"])==(3840,720)
        raw=[json.loads(line) for line in gzip.decompress((HOP/"frames.ndjson.gz").read_bytes()).splitlines()]
        for sample in seq["frames"]:
            f=raw[sample["seq"]-1]
            assert f["time_s"]==sample["time_s"] and f["telemetry"]==sample["telemetry"]
            assert f["session_id"]==d["run_id"] and sample["pose_sha256"]==hashlib.sha256(json.dumps(f["poses"],separators=(",",":")).encode()).hexdigest()
    print(d["run_id"],d["seq"],d["time_s"],d["telemetry"]["pitch_deg"])


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--output",type=Path);g.add_argument("--verify",type=Path);ap.add_argument("--hop",action="store_true");args=ap.parse_args()
    if args.output:capture(args.output,args.hop)
    else:verify(args.verify,args.hop)
