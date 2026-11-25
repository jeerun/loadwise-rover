"""Photograph the actual dispatch scene and verify each camera against three physical marker positions."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
WIDTH,HEIGHT=2560,1440
VIEWS=('hall','storage','outfeed','inspection')
DETAIL_VIEWS=('aisle','line')
KEYS=('cell-a','cell-b','service')
CODE=('isaac_bridge/capture_factory_hall.py','isaac_bridge/factory_survey_mesh.py',
      'isaac_bridge/factory_studio_finishes.py','isaac_bridge/finish.py','operator_ui/export_studio_assets.py')
ENVIRONMENT='assets/factory-optics/machine_shop_01_1k.hdr'
FLOOR_COLOR='assets/factory-optics/concrete_floor_02_diff_1k.jpg'
FLOOR_NORMAL='assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg'
PALLET_COLOR='assets/factory-optics/plywood_diff_1k.jpg'


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def read_layout(path):
    model=json.loads(layout_bytes(path))
    cameras=set(model['cameras'])
    if not (set(VIEWS)<=cameras<=set(VIEWS+DETAIL_VIEWS)) or set(model['anchors'])!=set(KEYS):
        raise ValueError('Expected four survey cameras, optional aisle/machining photographs and three departments')
    if not model['instances'] or not model['geometry'] or not model['materials']:
        raise ValueError('Dispatch export contains no inspectable surface geometry')
    return model


def layout_bytes(path):
    raw=path.read_bytes()
    return gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw


def linear(c):
    return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4


def surface_finishes(stage,model,temporary):
    import numpy as np
    from PIL import Image
    from pxr import Sdf,UsdShade
    from isaac_bridge.finish import material
    from isaac_bridge.factory_studio_finishes import microfinish,pendant
    from operator_ui.export_studio_assets import texture_images
    textures=texture_images()
    (temporary/'epoxy-roughness.png').write_bytes(base64.b64decode(textures['epoxy-roughness'].split(',',1)[1]))
    scanned=np.asarray(Image.open(ROOT/FLOOR_COLOR).convert('RGB'),dtype=float)/255
    luminance=scanned@np.array((.2126,.7152,.0722))
    # Remove the old floor's green cast while retaining aggregate, pits and mottling.
    neutral=(luminance-np.median(luminance))*.36
    plywood=Image.open(ROOT/PALLET_COLOR).convert('RGB')
    rng=np.random.default_rng(23061)
    def grain(samples):
        seed=rng.integers(0,256,(samples,samples),dtype=np.uint8)
        tile=Image.fromarray(np.tile(seed,(3,3))).resize((1536,1536),Image.Resampling.BICUBIC)
        return np.asarray(tile.crop((512,512,1024,1024))).astype(float)/255-.5
    # Sealed concrete has a small-scale aggregate and rolled, mottled pigment;
    # the four coats use their own visual albedo and share the same metre UVs.
    aggregate=.018*grain(26)+.018*grain(512)
    aggregate=np.asarray(Image.fromarray(aggregate.astype(np.float32)).resize(plywood.size,Image.Resampling.BICUBIC))
    if aggregate.shape!=neutral.shape:
        aggregate=np.asarray(Image.fromarray(aggregate).resize((neutral.shape[1],neutral.shape[0]),Image.Resampling.BICUBIC))
    base_coats={'b9beb4':(.405,.422,.419),'535f56':(.319,.359,.321),
                '475e64':(.290,.354,.367),'65807b':(.344,.400,.384)}
    mats={}
    coatings={'b9beb4','535f56','475e64','65807b'}
    descriptions=list(model['materials'].items())
    descriptions.extend((key+'::floor',dict(d,name='epoxy')) for key,d in model['materials'].items()
                        if ''.join(f'{round(v*255):02x}' for v in d['color_srgb']) in coatings)
    descriptions.extend((key+'::pallet',dict(d,name='plywood')) for key,d in model['materials'].items() if d['name']=='wood')
    for j,(key,d) in enumerate(descriptions):
        color=d.get('color_srgb',d['color'])
        rgb=tuple(linear(c) for c in color)
        # The exporter converts base colour to sRGB; Three's emissive.toArray()
        # already returns linear energy, including the architectural luminaires.
        em=tuple(d.get('emissive',[0,0,0]))
        if 'emissive_srgb' in d:em=tuple(linear(c) for c in d['emissive_srgb'])
        name=str(d.get('name',key)).lower()
        calibrated={'zinc':(.29,.83),'steel':(.42,.52),'beam':(.39,.49),
                    'motor':(.36,.41),'wood':(.72,0.),'carton':(.88,0.),
                    'kraft':(.84,0.),'glass':(.20,.13),'graphite':(.43,.22)}
        rough,metal=calibrated.get(name,(float(d.get('roughness',.6)),float(d.get('metalness',0))))
        mat=material(stage,'Dispatch_%03d'%j,rgb,rough,metal,em if max(em)>.002 else None)
        if key.endswith('::floor'):
            shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild('Surface'))
            uv=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild('FloorCoordinates'))
            uv.CreateIdAttr('UsdPrimvarReader_float2')
            uv.CreateInput('varname',Sdf.ValueTypeNames.Token).Set('st')
            uv.CreateOutput('result',Sdf.ValueTypeNames.Float2)
            coat=base_coats[''.join(f'{round(v*255):02x}' for v in d['color_srgb'])]
            pigment=np.asarray(coat).reshape(1,1,3)+(neutral+aggregate)[:,:,None]
            name='concrete-'+key.split(':')[0]
            Image.fromarray((255*np.clip(pigment,0,1)).round().astype(np.uint8)).save(temporary/(name+'.png'))
            for field,source,datatype in [('diffuseColor',name,Sdf.ValueTypeNames.Color3f),
                                           ('normal','concrete-normal',Sdf.ValueTypeNames.Normal3f),
                                           ('roughness','epoxy-roughness',Sdf.ValueTypeNames.Float)]:
                tex=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild('Epoxy'+field))
                tex.CreateIdAttr('UsdUVTexture')
                texture_path=ROOT/FLOOR_NORMAL if field=='normal' else temporary/(source+'.png')
                tex.CreateInput('file',Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(texture_path.as_posix()))
                tex.CreateInput('sourceColorSpace',Sdf.ValueTypeNames.Token).Set('sRGB' if field=='diffuseColor' else 'raw')
                tex.CreateInput('st',Sdf.ValueTypeNames.Float2).ConnectToSource(uv.ConnectableAPI(),'result')
                for axis in 'ST':tex.CreateInput('wrap'+axis,Sdf.ValueTypeNames.Token).Set('repeat')
                rgb_output=field!='roughness'
                if field!='diffuseColor':
                    tex.CreateInput('scale',Sdf.ValueTypeNames.Float4).Set((.66,.66,2,1) if rgb_output else (.44,1,1,1))
                    tex.CreateInput('bias',Sdf.ValueTypeNames.Float4).Set((-.33,-.33,-1,0) if rgb_output else (.27,0,0,0))
                out=tex.CreateOutput('rgb' if rgb_output else 'r',Sdf.ValueTypeNames.Float3 if rgb_output else Sdf.ValueTypeNames.Float)
                shader.CreateInput(field,datatype).ConnectToSource(out)
        elif name=='plywood':
            from isaac_bridge.factory_studio_finishes import texture_input
            shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild('Surface'))
            texture_input(stage,mat,shader,'diffuseColor',ROOT/PALLET_COLOR,True)
        else:
            microfinish(stage,mat,temporary,key,name,color,rough)
        mats[key]=mat
    mats['pendant']=pendant(stage,temporary)
    return mats


def lighting(stage):
    from pxr import Gf,Sdf,UsdGeom,UsdLux
    from isaac_bridge.finish import bind,material
    backdrop=UsdGeom.Cube.Define(stage,'/World/Studio/Ground')
    backdrop.CreateSizeAttr(1)
    backdrop.AddTranslateOp().Set(Gf.Vec3d(3,2,-.475))
    backdrop.AddScaleOp().Set(Gf.Vec3f(165,165,.23))
    bind(backdrop.GetPrim(),material(stage,'StudioGraphite',(.013,.021,.026),.68,.10))
    ceiling=UsdLux.DomeLight.Define(stage,'/World/Studio/DiffuseSky')
    ceiling.CreateTextureFileAttr(Sdf.AssetPath((ROOT/ENVIRONMENT).as_posix()))
    ceiling.CreateTextureFormatAttr('latlong')
    ceiling.GetPrim().CreateAttribute('visibleInPrimaryRay',Sdf.ValueTypeNames.Bool).Set(False)
    ceiling.CreateIntensityAttr(620.)
    ceiling.CreateColorAttr((.97,.98,1.))
    sun=UsdLux.DistantLight.Define(stage,'/World/Studio/Afternoon')
    sun.CreateIntensityAttr(1320.)
    sun.CreateAngleAttr(3.2)
    sun.CreateColorAttr((1.,.885,.73))
    sun.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(-10,5,12),Gf.Vec3d(2,1,0),Gf.Vec3d(0,0,1)).GetInverse())
    panels=[((-1,-5,8),(0,3,.6),9,4,880,(.88,.93,1.)),((9,7,6),(5,2,.6),6,2.5,1700,(1.,.91,.77)),
            ((-5,7,6),(-2,4,1),4.7,1.7,1050,(1.,.87,.68)),((5,-3,4.2),(4,2,.4),4.5,1.45,1050,(.84,.92,1.))]
    for i,(eye,target,width,height,power,tint) in enumerate(panels):
        panel=UsdLux.RectLight.Define(stage,f'/World/Studio/Softbox{i}')
        panel.CreateWidthAttr(width);panel.CreateHeightAttr(height)
        panel.CreateIntensityAttr(power);panel.CreateColorAttr(tint)
        panel.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse())


def set_camera(cam, spec):
    import numpy as np
    from pxr import Gf,Usd,UsdGeom
    world=np.asarray(spec['matrixWorld']).reshape(4,4).T
    projection=np.asarray(spec['projectionMatrix']).reshape(4,4).T
    perspective=np.allclose(projection[3],(0,0,-1,0))
    if not (perspective or np.allclose(projection[3],(0,0,0,1))) or not np.isclose(
            projection[0,0]/projection[1,1],HEIGHT/WIDTH,atol=1.e-6):
        raise ValueError('Expected a registered 16:9 orthographic or perspective camera')
    cam.GetOrderedXformOps()[0].Set(Gf.Matrix4d(*world.T.ravel().tolist()))
    if perspective:
        cam.CreateProjectionAttr(UsdGeom.Tokens.perspective)
        cam.CreateHorizontalApertureAttr(36.)
        cam.CreateVerticalApertureAttr(36.*HEIGHT/WIDTH)
        cam.CreateFocalLengthAttr(18.*projection[0,0])
        cam.CreateHorizontalApertureOffsetAttr(18.*projection[0,2])
        cam.CreateVerticalApertureOffsetAttr(18.*HEIGHT/WIDTH*projection[1,2])
    else:
        width=2/projection[0,0];height=2/projection[1,1]
        cam.CreateProjectionAttr(UsdGeom.Tokens.orthographic)
        cam.CreateHorizontalApertureAttr(width*10)
        cam.CreateVerticalApertureAttr(height*10)
        cam.CreateHorizontalApertureOffsetAttr(-projection[0,3]*width*5.)
        cam.CreateVerticalApertureOffsetAttr(-projection[1,3]*height*5.)
    cam.CreateClippingRangeAttr((spec['near'],spec['far']))
    frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum
    vp=projection@np.linalg.inv(world)
    native=np.asarray(frustum.ComputeProjectionMatrix()).T@np.asarray(frustum.ComputeViewMatrix()).T
    if not np.allclose(vp[:2],native[:2],atol=2.e-6):
        raise ValueError(f'USD camera projection diverged from Three.js by {np.max(abs(vp[:2]-native[:2])):.6g}')
    return vp,2/projection[0,0]


def photos(args):
    model=read_layout(args.layout)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,
                           fast_shutdown=False,renderer='PathTracing'))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image,ImageDraw,ImageOps
        from pxr import Gf,UsdGeom
        from isaac_bridge.factory_survey_mesh import geometry_batches
        from isaac_bridge.factory_studio_finishes import inspection_lights,machine_lights
        from isaac_bridge.finish import bind,material
        ctx=omni.usd.get_context()
        ctx.new_stage();stage=ctx.get_stage()
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,'/World').GetPrim())
        UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
        factory=UsdGeom.Xform.Define(stage,'/World/Factory')
        studio=UsdGeom.Xform.Define(stage,'/World/Studio')
        probes=UsdGeom.Xform.Define(stage,'/World/Registration')
        osource=dict(layout_sha256=hashlib.sha256(layout_bytes(args.layout)).hexdigest(),
                     schema=model.get('schema'),source=model.get('source',{}))
        (ROOT/'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/'build',prefix='studio-layout-',ignore_cleanup_errors=True) as scratch:
            paints=surface_finishes(stage,model,Path(scratch))
            show,definition=geometry_batches(stage,model,paints)
            lighting(stage)
            definition['cnc_task_lights']=machine_lights(stage,model)
            service_lamps=inspection_lights(stage,model)
            dots={}
            for i,key in enumerate(KEYS):
                dot=UsdGeom.Sphere.Define(stage,'/World/Registration/Anchor'+str(i))
                point=model['anchors'][key]
                dot.AddTranslateOp().Set(Gf.Vec3d(*point))
                colors=tuple(2.2 if j==i else .002 for j in range(3))
                bind(dot.GetPrim(),material(stage,'Registration'+str(i),(.004,.004,.004),1.,0.,colors))
                dots[key]=dot
            cam=UsdGeom.Camera.Define(stage,'/World/SurveyCamera')
            cam.AddTransformOp()
            timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit()
            rep.orchestrator.set_capture_on_play(False)
            settings=carb.settings.get_settings()
            for name,val in {'post/tonemap/op':4,'post/tonemap/filmIso':200.,'post/tonemap/whitepoint':6400.,
                             'post/aa/op':0,'post/motionblur/enabled':False,'post/dof/enabled':False,
                             'pathtracing/totalSpp':192,'pathtracing/spp':8,'pathtracing/maxBounces':6,
                             'pathtracing/optixDenoiser/enabled':True}.items():settings.set('/rtx/'+name,val)
            product=rep.create.render_product(str(cam.GetPath()),(WIDTH,HEIGHT))
            rgb=rep.AnnotatorRegistry.get_annotator('rgb');rgb.attach([product])
            def exposure(samples):
                app.update();rep.orchestrator.step(rt_subframes=samples,delta_time=0,wait_for_render=True)
                px=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                if px.shape!=(HEIGHT,WIDTH,3) or timeline.is_playing():
                    raise ValueError('Unexpected native output shape or simulation advancement')
                return px
            for _ in range(12):app.update()
            receipt=dict(schema='loadwise-factory-studio/1',mode='ILLUSTRATIVE LAYOUT / RECORDED ROBOT POSES',
                         source=osource,definition=definition,views={},renderer='Isaac Sim 6.2 PathTracing',
                         code_sha256_lf={p:hashlib.sha256((ROOT/p).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in CODE},
                         samples_setting=192,native_resolution=[WIDTH,HEIGHT],timeline='paused',
                         capture=dict(beauty_subframes=24,spp_per_step=8,max_bounces=6,
                                      temporal_aa=False,depth_of_field=False,motion_blur=False))
            receipt['environment_sha256']={path:digest(ROOT/path) for path in (ENVIRONMENT,FLOOR_COLOR,FLOOR_NORMAL,PALLET_COLOR)}
            for name in args.views or model['cameras']:
                spec=model['cameras'][name]
                vp,view_width=set_camera(cam,spec)
                factory.MakeVisible();studio.MakeVisible();probes.MakeInvisible();show(name)
                if name=='inspection':service_lamps.MakeVisible()
                else:service_lamps.MakeInvisible()
                start=time.perf_counter()
                px=exposure(24)
                capture_seconds=time.perf_counter()-start
                contrast=float(px[::8,::8].std())
                if contrast<17:
                    Image.fromarray(px).save(args.output/(name+'-rejected.jpg'),quality=94)
                    raise ValueError(f'{name}: near-empty beauty pass, contrast {contrast:.1f}')
                path=args.output/(name+'.jpg')
                Image.fromarray(px).save(path,quality=96,subsampling=0)
                factory.MakeInvisible();studio.MakeInvisible();probes.MakeVisible()
                for key,dot in dots.items():
                    clip=vp@np.array([*model['anchors'][key],1.])
                    dot.GetRadiusAttr().Set(8*view_width*max(.0001,clip[3])/WIDTH)
                mask=exposure(3)
                anchors={}
                for i,k in enumerate(KEYS):
                    point=model['anchors'][k]
                    clip=vp@np.array([*point,1.]);ndc=clip[:3]/clip[3]
                    uv=[.5+ndc[0]*.5,.5-ndc[1]*.5]
                    visible=clip[3]>0 and all(0<=value<=1 for value in uv) and abs(ndc[2])<=1
                    entry=dict(world_m=point,uv=uv,visible=bool(visible))
                    if visible:
                        predicted=np.array(uv)*[WIDTH,HEIGHT]-.5
                        x0,y0=np.maximum(np.floor(predicted-20).astype(int),0)
                        roi=mask[y0:min(y0+41,HEIGHT),x0:min(x0+41,WIDTH)].astype(np.int16)
                        m=(roi[:,:,i]>100)&(roi[:,:,i]-np.max(np.delete(roi,i,axis=2),axis=2)>45)
                        ys,xs=np.nonzero(m)
                        if len(xs)<25:raise ValueError(f'{name}/{k}: registration mark missing near {predicted}')
                        measured=np.array([xs.mean()+x0,ys.mean()+y0]);delta=float(np.linalg.norm(measured-predicted))
                        if delta>3.:raise ValueError(f'{name}/{k} actual sensor error {delta:.3f}px')
                        # Archive the sensor's thresholded per-colour patch. This permits
                        # a portable checker to recompute the measured centroid independently.
                        patch=dict(origin=[int(x0),int(y0)],shape=list(m.shape),
                            packed_msb_zlib_b64=base64.b64encode(zlib.compress(np.packbits(m).tobytes())).decode('ascii'))
                        entry.update(measured_px=measured.tolist(),error_px=delta,pixel_count=len(xs),sensor_patch=patch)
                    anchors[k]=entry
                source=model['sources'][name]
                folder=ROOT/(source['run_id'] if name=='inspection' else source['source'])
                inputs=['poses.json.gz','world.sdf','mission.json']
                if name!='inspection':inputs.append('native.json')
                receipt['views'][name]=dict(file=path.name,width=WIDTH,height=HEIGHT,sha256=digest(path),camera=spec,
                    anchors=anchors,pose_source=source,beauty_wall_s=round(capture_seconds,3),
                    source_files_sha256={p:digest(folder/p) for p in inputs})
            rgb.detach([product]);product.destroy()
            smi=shutil.which('nvidia-smi')
            if smi:receipt['gpu']=subprocess.check_output([smi,'--id=0','--query-gpu=name,driver_version,memory.total',
                                                           '--format=csv,noheader'],text=True).strip()
            if args.before and 'hall' in receipt['views']:
                original=Image.open(args.before).convert('RGB')
                if abs(original.width/original.height-WIDTH/HEIGHT)>.01:raise ValueError('Matched browser image must be 16:9')
                before_path=args.output/'browser-hall.jpg'
                original.save(before_path,quality=94,subsampling=0)
                board=Image.new('RGB',(1280,391),(29,36,37))
                for x,(im,title) in enumerate(((original,'Browser camera'),(Image.open(args.output/'hall.jpg'),'Isaac Sim studio camera'))):
                    board.paste(ImageOps.fit(im,(640,360)),(x*640,0))
                    ImageDraw.Draw(board).text((x*640+12,368),title,fill=(239,238,231))
                board.save(args.output/'comparison.jpg',quality=92,subsampling=0)
                receipt['comparison']=dict(file='comparison.jpg',sha256=digest(args.output/'comparison.jpg'),
                                           browser_source_sha256=digest(args.before),browser_file=before_path.name,
                                           browser_sha256=digest(before_path),original_size=list(original.size))
                references={name:args.before.with_name('before-'+name+'.png') for name in receipt['views']}
                if all(path.is_file() for path in references.values()):
                    w,h=560,315
                    sheet=Image.new('RGB',(2*w,34+len(references)*(h+24)),(28,37,40))
                    draw=ImageDraw.Draw(sheet)
                    draw.text((12,10),'ORBIT CAMERA',fill=(234,232,217))
                    draw.text((w+12,10),'ISAAC SIM  /  PATH TRACING',fill=(234,232,217))
                    pair={}
                    for j,(name,ref) in enumerate(references.items()):
                        after=args.output/(name+'.jpg');y=34+j*(h+24)
                        with Image.open(ref) as a, Image.open(after) as b:
                            sheet.paste(a.convert('RGB').resize((w,h),Image.Resampling.LANCZOS),(0,y))
                            sheet.paste(b.resize((w,h),Image.Resampling.LANCZOS),(w,y))
                            pair[name]=dict(browser_sha256=digest(ref),browser_dimensions=list(a.size),
                                            photo_sha256=digest(after))
                        draw.text((12,y+h+5),name.upper(),fill=(234,232,217))
                    sheetpath=args.output/'camera-comparison.jpg'
                    sheet.save(sheetpath,quality=92,subsampling=0)
                    receipt['camera_comparison']=dict(file=sheetpath.name,sha256=digest(sheetpath),pairs=pair)
            archive=args.output/'layout.json.gz'
            with archive.open('wb') as f:
                f.write(gzip.compress(layout_bytes(args.layout),mtime=0))
            receipt['source']['packed_layout_sha256']=digest(archive)
            (args.output/'studio.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
            ctx.close_stage()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--layout',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--views',nargs='+',choices=VIEWS+DETAIL_VIEWS,help='Inspect selected cameras during commissioning')
    p.add_argument('--before',type=Path,help='Browser rendering of the same complete orthographic hall at 16:9')
    a=p.parse_args();read_layout(a.layout);a.output.mkdir(exist_ok=False,parents=True);photos(a)
