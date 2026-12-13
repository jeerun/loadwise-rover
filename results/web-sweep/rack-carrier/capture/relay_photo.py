"""LoadWise studio. Render the factory and the browser relay's machine poses.
Use the supplied json shot list. Never play Kit physics or send a vehicle command.
Run the installed Isaac Sim python from the project root. Output must be a new folder.
"""
import os,sys,time,json,hashlib,subprocess,itertools,math,traceback,re
from pathlib import Path
ROOT=Path(os.environ.get('LW_REPO',os.getcwd())).resolve()
sys.path.insert(0,str(ROOT))
from isaac_bridge import capture_square_factory as square
from isaac_bridge.capture_mobile_battery import sha,world
HERE=Path(__file__).resolve().parent
def write(p,d):
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(d,f,indent=2,allow_nan=False);f.write('\n')

def load_scout_normals(stage, cache, model, np):
    # The live order desk has the Scout and uses the real Shipping F stock.
    # It has no standalone atlas for the archived Packing D load.
    import base64
    from pxr import Gf, UsdGeom, UsdShade, Vt
    from isaac_bridge.finish import LOOKS
    from isaac_bridge.scout_material_studio import normal_input
    library=square.read(ROOT/'results/endurance-review/mixed-floor/orbit/scene.json.gz')
    keys={'c2ffbba2a00791a5f356','6ce520021a6eded16a3a','e281275ce058687c25b6'}
    records={}
    for i,mat in enumerate(model["materials"]):
        assert not mat.get("source_albedo")
        key=mat.get('source_normal')
        if key is None:continue
        assert key in keys and library['materials'][mat['name']]['normal']==key
        pixels=base64.b64decode(library['images'][key])
        digest=hashlib.sha256(pixels).hexdigest()
        assert digest.startswith(key)
        path=cache/(key+'.jpg')
        path.write_bytes(pixels)
        records[key]=digest
        dest=UsdShade.Material.Get(stage,f'{LOOKS}/M{i:03d}')
        sh=UsdShade.Shader.Get(stage,dest.GetPath().AppendChild("Surface"))
        normal_input(dest,stage,sh,path)
        mapped=UsdShade.Shader.Get(stage,dest.GetPath().AppendChild("MappedSurfaceNormal"))
        a,b=mat["normal_scale"]
        mapped.GetInput("scale").Set(Gf.Vec4f(2*a,2*b,2,1))
        mapped.GetInput("bias").Set(Gf.Vec4f(-a,-b,-1,0))
        sh.GetInput("roughness").DisconnectSource()
        sh.GetInput("roughness").Set(mat["rough"])
        uv=np.concatenate([np.asarray(model["geometry"][g]["uv"],np.float32).reshape(-1,2)
                           for _,g,j,_ in model['instances'] if j==i])
        surface=UsdGeom.Mesh.Get(stage,f'/World/Hall/Material_{i:03d}')
        assert len(surface.GetPointsAttr().Get())==len(uv)
        UsdGeom.PrimvarsAPI(surface).GetPrimvar("st").Set(Vt.Vec2fArray.FromNumpy(uv))
    assert set(records)==keys
    return records

def take():
    args=sys.argv[1:]
    scene=Path(args[0]).resolve()
    out=Path(args[1]).resolve()
    plan=Path(args[2]).resolve()
    more='--hold' in args
    assert (ROOT/'sim/factory_square.json').is_file()
    out.mkdir(parents=True,exist_ok=False)
    m=square.read(scene)
    assert m['schema']=='loadwise-browser-relay-optics/1'
    site=square.read(ROOT/'sim/factory_square.json')
    assert m['site_sha256']==sha(ROOT/'sim/factory_square.json')
    assert m['source_page_sha256']==m['inputs']['submission/Fleet-Orders.html']
    for filename,expected in m['inputs'].items():
        directory=Path(os.environ.get('LW_ASSETS',ROOT)).resolve() if filename.startswith(('results/','submission/')) else ROOT
        path=(directory/filename).resolve()
        assert path.is_relative_to(directory) and sha(path)==expected,path
    assert m['relay']['phase']==m['expected_phase']
    assert m['relay']['authority']=='browser kinematics'
    assert m['relay']['unit_id']=='F-N2-L3-B5'
    import numpy as np
    square.decode(m,np)
    from isaacsim import SimulationApp
    print('STUDIO opening layout',flush=True)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,renderer="RayTracedLighting",fast_shutdown=False))
    try:
        import carb,omni.replicator.core as rep,omni.timeline,omni.usd
        from PIL import Image
        from pxr import Gf,Sdf,Usd,UsdGeom,UsdLux,UsdShade
        from isaac_bridge.finish import LOOKS
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        clock=omni.timeline.get_timeline_interface()
        clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        cache=out/'surfaces'
        info=world(stage,cache,m,{},{"poses":{}})
        tex=load_scout_normals(stage,cache,m,np)
        grain,coats=square.workshop_materials(stage,cache,m,np)
        fittings=square.lighting(stage,site)
        print('STUDIO loaded',info['instances'],info['triangles'],flush=True)
        cfg=carb.settings.get_settings()
        cam=UsdGeom.Camera.Define(stage,'/World/Photographer')
        op=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.)
        cam.CreateClippingRangeAttr((.025,450.))
        z=Gf.Vec3d(0,0,1)
        def matrix(eye,aim):
            return Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),z).GetInverse()
        sun=UsdLux.DistantLight.Get(stage,"/World/ClerestorySun")
        direct=sun.GetOrderedXformOps()[0]
        dome=UsdLux.DomeLight.Get(stage,"/World/Overhead")
        rooflights={}
        for path in ("/World/WorkLights","/World/EyeLevelLamps"):
            for p in stage.GetPrimAtPath(path).GetChildren():
                l=UsdLux.RectLight(p)
                if l:rooflights[p.GetName()]=(l,float(l.GetIntensityAttr().Get()))
        modifiers=[]
        for i in range(7):
            p=UsdLux.RectLight.Define(stage,"/World/StudioLamps/Panel"+str(i))
            p.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
            modifiers.append((p,p.AddTransformOp()))
        mats=[]
        for i,s in enumerate(m['materials']):
            if not (s['name'].endswith('sealed workbay') or s['name'] in ('Sealed facility floor','SHIPPING F DISPATCH FLOOR','Court / asphalt')):continue
            shader=UsdShade.Shader.Get(stage,f'{LOOKS}/M{i:03d}/Surface')
            a=shader.CreateInput("clearcoat",Sdf.ValueTypeNames.Float)
            b=shader.CreateInput("clearcoatRoughness",Sdf.ValueTypeNames.Float)
            mats.append((a,b))
        revision=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD']).decode().strip()
        meta=dict(mode="Browser rack relay optics",notice="Shipping F to West. Browser kinematics only. No controller, contact solution or physics validation.",base_revision=revision,source_inputs=m['inputs'],pose=m['relay'],extractor_sha256=m['extractor_sha256'],export_sha256=sha(scene),page=m["source_page_sha256"],gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),kit=os.environ.get('LW_KIT','unknown'),script_sha256=sha(Path(__file__)),instances=info['instances'],triangles=info['triangles'],textures=info['texture_sha256'],machine_textures=tex,grain=grain,coats=coats,layout={k:m[k] for k in ('site_sha256','agent','id')},optical_physics_steps=0)
        write(out/'manifest.json',meta)
        dim=product=rgb=None
        def configure(v):
            nonlocal dim,product,rgb
            new=tuple(v['size'])
            assert 480<=new[0]<=6400 and 360<=new[1]<=5760 and new[0]*new[1]<=19000000
            pt=v.get("mode","RayTracedLighting")=="PathTracing"
            spp=int(v.get('spp',64))
            assert spp%8==0 and 8<=spp<=2048
            settings={'rendermode':'PathTracing' if pt else 'RayTracedLighting','post/tonemap/op':4,'post/tonemap/enabled':True,
            'post/tonemap/filmIso':float(v.get('iso',200)),'post/tonemap/whitepoint':float(v.get('white',6300)),
            'post/aa/op':0 if pt else 3,'post/motionblur/enabled':False,'post/dof/enabled':bool(v.get('fstop')),
            'pathtracing/totalSpp':spp,'pathtracing/spp':8,'pathtracing/maxBounces':7,'pathtracing/optixDenoiser/enabled':True}
            for k,value in settings.items():cfg.set('/rtx/'+k,value)
            for f in fittings:
                if v.get('roof',True):f.MakeVisible()
                else:f.MakeInvisible()
            sun.CreateIntensityAttr(float(v.get('sun',1080)))
            sun.CreateColorAttr(Gf.Vec3f(*v.get('sunColor',[1.,.86,.70])))
            sun.CreateAngleAttr(float(v.get('angle',2.25)))
            direct.Set(matrix(v.get('sunEye',[11.,2.,23.]),[40.8,12.45,0.]))
            dome.CreateIntensityAttr(float(v.get('dome',145)))
            dome.CreateColorAttr(Gf.Vec3f(*v.get('sky',[.85,.93,1.])))
            for a,b in mats:
                a.Set(float(v.get('finish',.25)));b.Set(float(v.get('gloss',.27)))
            for name,(p,org) in rooflights.items():
                p.CreateIntensityAttr(org*float(v.get('lights',1))*v.get('dim',{}).get(name,1.))
            ls=v.get('soft',[])
            assert len(ls)<=len(modifiers)
            for i,(p,xform) in enumerate(modifiers):
                if i>=len(ls):
                    p.CreateIntensityAttr(0.);p.MakeInvisible();continue
                eye,aim,w,h,lvl,col=ls[i]
                p.MakeVisible();p.CreateIntensityAttr(float(lvl));p.CreateColorAttr(Gf.Vec3f(*col))
                p.CreateWidthAttr(float(w));p.CreateHeightAttr(float(h));xform.Set(matrix(eye,aim))
            lens=matrix(v['eye'],v['aim'])
            op.Set(lens)
            cam.CreateFocalLengthAttr(float(v["mm"]))
            cam.CreateVerticalApertureAttr(36.*new[1]/new[0])
            cam.CreateFStopAttr(float(v.get('fstop',0)))
            cam.CreateFocusDistanceAttr(float(v.get('focus',math.dist(v['eye'],v['aim']))))
            if new!=dim:
                if product is not None:
                    rgb.detach([product]);product.destroy()
                    for _ in range(4):app.update()
                product=rep.create.render_product(str(cam.GetPath()),new)
                rgb=rep.AnnotatorRegistry.get_annotator('rgb');rgb.attach([product]);dim=new
            return pt,settings,lens
        def expose(v):
            name=v['id']
            assert re.fullmatch(r'[0-9a-zA-Z_-]{1,70}',name)
            path=out/(name+'.jpg')
            assert not path.exists()
            start=time.monotonic()
            pt,settings,lens=configure(v)
            frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum
            proj=np.asarray(frustum.ComputeViewMatrix())@np.asarray(frustum.ComputeProjectionMatrix())
            def bounds(low,hi):
                c=np.array([[*p,1.] for p in itertools.product(*zip(low,hi))])@proj
                if c[:,3].min()<=0:return None
                uv=.5+(c[:,:2]/c[:,3,None])*[.5,-.5]
                return [uv.min(0).tolist(),uv.max(0).tolist()]
            x0,x1,y0,y1=site['bounds_xy_m']
            ext=bounds([x0,y0,-.55],[x1,y1,4.60])
            subject=m['equipment'].get(v.get('subject'))
            visible=bounds(*subject['bounds']) if subject else None
            count=int(v.get('warmup',16 if pt else (500 if v.get('roof',True) else 200)))
            for _ in range(count):app.update()
            print('STUDIO exposure',name,dim,settings['rendermode'],count,flush=True)
            rep.orchestrator.step(rt_subframes=(settings['pathtracing/totalSpp']//8 if pt else int(v.get('subframes',16))),delta_time=0,wait_for_render=True)
            px=np.ascontiguousarray(rgb.get_data()[:,:,:3])
            assert px.shape==(dim[1],dim[0],3) and not clock.is_playing()
            samples=px[::3,::3].astype('float32')
            vals=dict(mean=float(samples.mean()),std=float(samples.std()),max=float(samples.max()),rgb=samples.mean((0,1)).tolist(),percentiles=np.percentile(samples.mean(2),[.1,1,5,50,95,99,99.9]).tolist(),saturated=float((samples>253).all(2).mean()))
            raw=Image.fromarray(px)
            raw.save(path,quality=97,subsampling=0)
            record=dict(shot=v,settings=settings,usd_matrix=np.asarray(lens).tolist(),pixels=vals,file=path.name,jpeg_sha256=sha(path),source=subject,screen_bounds=visible,floor_bounds=ext,seconds=round(time.monotonic()-start,3),timeline=clock.get_current_time(),playing=clock.is_playing(),actual_renderer=cfg.get('/rtx/rendermode'))
            if v.get('lossless'):
                png=path.with_suffix('.png')
                raw.save(png,compress_level=2)
                record.update(png=png.name,png_sha256=sha(png))
            write(path.with_suffix('.json'),record)
            print('STUDIO captured',name,'mean',round(vals['mean'],2),'std',round(vals['std'],2),'time',record['seconds'],'renderer',record['actual_renderer'],flush=True)
        def shoot(doc):
            print('STUDIO list',len(doc),flush=True)
            for shot in doc:expose(shot)
        shoot(square.read(plan))
        print('STUDIO list complete',flush=True)
        if more:
            for i in range(1,41):
                cue=out/('list-%02d.json'%i)
                print('STUDIO awaiting',cue.name,flush=True)
                start=time.monotonic()
                while not cue.exists() and time.monotonic()-start<720:time.sleep(.45)
                if not cue.exists():break
                doc=square.read(cue)
                if not doc:break
                shoot(doc)
        if product is not None:rgb.detach([product]);product.destroy()
        print('STUDIO complete',flush=True)
    except BaseException:
        traceback.print_exc();raise
    finally:app.close()
if __name__=='__main__':take()
