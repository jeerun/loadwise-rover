"""Make native-resolution photographs and matched films from Endurance-v2 poses."""
import argparse
import bisect
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sim.endurance import MODEL_ID, SPEC, model_sha256

LINKS=('base','knuckle_fl','wheel_fl','knuckle_fr','wheel_fr','knuckle_rl','wheel_rl','knuckle_rr','wheel_rr')
SOURCES=('sim/endurance-v2.json','sim/endurance.py','isaac_bridge/endurance_vehicle.py','isaac_bridge/endurance_scene.py',
         'isaac_bridge/capture_endurance.py','isaac_bridge/finish.py','isaac_bridge/industrial_vehicle.py',
         'isaac_bridge/lifting_hardware.py','isaac_bridge/industrial_gallery.py','isaac_bridge/industrial_racks.py',
         'operator_ui/export_studio_assets.py','results/replay-cameras/industrial/gallery.json')


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def recording(folder):
    n=json.loads((folder/'native.json').read_bytes());m=json.loads((folder/'mission.json').read_bytes())
    poses=json.loads(gzip.decompress((folder/'poses.json.gz').read_bytes()))
    hashes={}
    for name,key in [('world.sdf','world_sha256'),('mission.json','mission_sha256'),('trace.csv','trace_sha256'),
                     ('poses.json.gz','poses_sha256'),('packets.csv.gz','wire_sha256')]:
        hashes[name]=sha(folder/name)
        if hashes[name]!=n[key]:
            raise ValueError(f'Native input changed: {name}')
    if (n['status']!='passed' or n['protocol']!='LW3' or n['guest_identity']['system']!='QNX'
        or list(poses['link_order'])!=list(LINKS)
        or any(value.get('model_id')!=MODEL_ID or value.get('model_sha256')!=model_sha256() for value in (n,m,poses))
        or any(value['run_id']!=n['run_id'] or value['profile']!=n['profile'] for value in (m,poses))):
        raise ValueError('Source is not the verified Endurance physical model')
    frames=poses['frames'];trace=list(csv.DictReader((folder/'trace.csv').open(encoding='utf8')))
    times=[f['time_s'] for f in frames]; command_times=[float(row['time_s']) for row in trace]
    def sample(t):
        i=bisect.bisect_left(times,t-1e-7)
        if i>=len(frames) or abs(times[i]-t)>.000001:
            raise ValueError(f'Missing exact physical sample {t:.3f}s')
        command=trace[max(0,bisect.bisect_right(command_times,t+1e-8)-1)]
        return frames[i],dict(command_seq=int(command['command_seq']),reason=command['reason'],
                              approved_mps=float(command['target_mps']),physical_step=frames[i]['step'],
                              sim_time_s=frames[i]['time_s'])
    return n,m,sample,trace,dict(files_sha256=hashes,native_sha256=sha(folder/'native.json'),
                                 folder=folder.relative_to(ROOT).as_posix(),run_id=n['run_id'],
                                 completed=m['completed'],guest=n['guest_identity'],profile=n['profile'],policy=n['policy'])


def render(args):
    from isaacsim import SimulationApp
    size=(1600,900) if args.preview else (1920,1080)
    app=SimulationApp({'headless':True,'width':640,'height':360,'multi_gpu':False,'disable_viewport_updates':True,
                       'renderer':'PathTracing','fast_shutdown':False})
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from pxr import Gf,UsdGeom
        from PIL import Image
        from isaac_bridge.endurance_scene import aim,test_bay
        from isaac_bridge.endurance_vehicle import author_vehicle
        from sim.endurance import wheel_center
        cfg=carb.settings.get_settings();ctx=omni.usd.get_context()
        timeline=omni.timeline.get_timeline_interface()
        rep.orchestrator.set_capture_on_play(False)
        out=args.output
        receipt=dict(schema='loadwise-endurance-optical/1',mode='DESIGN INSPECTION' if args.preview else 'RECORDED REPLAY',
                     vehicle_id=MODEL_ID,model_sha256=model_sha256(),renderer='Isaac Sim 6.2.0',dimensions=list(size),
                     fps=25,physics_timeline='paused',photos={},movies={},inputs={},sources_sha256_lf={
                         s:hashlib.sha256((ROOT/s).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for s in SOURCES})
        smi=shutil.which('nvidia-smi')
        if smi:
            receipt['render_device']=subprocess.check_output([smi,'--id=0','--query-gpu=name,driver_version,memory.total',
                '--format=csv,noheader'],text=True).strip()
        receipt['use']='Optical rendering of measured factory-carrier poses; the visual stage is inert.'
        cases=[(args.profile,'inspection')] if args.preview else [('low_centered','adaptive'),('raised_offset','adaptive'),
                                                                  ('raised_offset','nominal')]
        then=time.monotonic()
        for profile,policy in cases:
            folder=ROOT/'results/endurance-v2/native'/(profile+'-'+policy)
            if not args.preview:
                n,m,sample,trace,metadata=recording(folder)
                receipt['inputs'][profile if policy=='adaptive' else profile+'-'+policy]=metadata
            ctx.new_stage();stage=ctx.get_stage()
            stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,'/World').GetPrim())
            UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
            author_vehicle(stage,profile);test_bay(stage,args.cache);aim(stage,(0,0,0,0,0,0,1),'hero')
            timeline.pause();timeline.commit()
            transforms=[UsdGeom.Xformable(stage.GetPrimAtPath('/World/Rover/'+link)).GetOrderedXformOps() for link in LINKS]
            def place(f,view,still=False):
                for (loc,orient),p in zip(transforms,f['poses'],strict=True):
                    x,y,z,qx,qy,qz,qw=p
                    if abs(sum(v*v for v in p[3:])-1)>.00005 or not all(math.isfinite(v) for v in p):
                        raise ValueError('Invalid measured link transform')
                    loc.Set(Gf.Vec3d(x,y,z));orient.Set(Gf.Quatd(qw,Gf.Vec3d(qx,qy,qz)))
                centre=(.215 if profile=='low_centered' else .421) if still else None
                aim(stage,f['poses'][0],view,centre)
            for k,v in {'post/tonemap/op':4,'post/tonemap/filmIso':200.,'post/tonemap/whitepoint':6400.,
                        'post/motionblur/enabled':False,'post/dof/enabled':False,'post/aa/op':0,
                        'pathtracing/totalSpp':128,'pathtracing/spp':8,'pathtracing/maxBounces':6,
                        'pathtracing/optixDenoiser/enabled':True}.items():cfg.set('/rtx/'+k,v)
            cfg.set('/rtx/rendermode','PathTracing')
            prod=rep.create.render_product('/World/EnduranceCamera',size)
            rgb=rep.AnnotatorRegistry.get_annotator('rgb');rgb.attach([prod])
            def photo(subframes):
                app.update();rep.orchestrator.step(rt_subframes=subframes,delta_time=0,wait_for_render=True)
                pix=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3]); sub=pix[::8,::8]
                if pix.shape!=(size[1],size[0],3) or timeline.is_playing() or sub.std()<15 or not 14<sub.mean()<226:
                    raise ValueError('Unexpected output from the paused optical render')
                return pix
            for _ in range(12):app.update()
            if args.preview:
                f=dict(poses=[[*(wheel_center(link[-2:]) if link!='base' else [0.,0.,0.]),0,0,0,1] for link in LINKS]); witness={}
            else:
                turns=[r for r in trace if r['reason']=='TURN' and int(r['command_seq'])>0 and
                       abs(float(r['fl_steer_rad']))>=.34]
                event=m['terminal']['time_s'] if policy=='nominal' else float(turns[0]['time_s'])
                f,witness=sample(event)
                if policy=='nominal' and not m['terminal']['rollover']:
                    raise ValueError('Nominal end-state photograph requires a recorded physical rollover')
            views=('fall',) if policy=='nominal' else ('hero','side','overhead')
            for view in views:
                place(f,view,True);pic=photo(16)
                name='rollover' if policy=='nominal' else view if args.preview or profile=='raised_offset' else 'low-'+view
                path=out/(name+'.jpg');Image.fromarray(pic).save(path,quality=95,subsampling=0)
                receipt['photos'][name]=dict(file=path.name,sha256=sha(path),profile=profile,view=view,policy=policy,render_mode='PathTracing',
                                             samples_setting=128,**witness)
                if name=='hero' and not args.preview:
                    receipt['hero']=dict(file=path.name,profile=profile,run_id=metadata['run_id'],sha256=sha(path),
                                         time_s=witness['sim_time_s'],physical_step=witness['physical_step'],
                                         command_seq=witness['command_seq'])
                print('PHOTO',profile,name,witness,flush=True)
            if not args.preview:
                cfg.set('/rtx/rendermode','RealTimePathTracing');cfg.set('/rtx/post/aa/op',4)
                jobs=[]
                if policy=='adaptive':
                    jobs.append(('low' if profile=='low_centered' else 'high','hero',args.start_s,round(args.duration_s*25)))
                if profile=='raised_offset':
                    jobs.append((policy+'_crossing','crossing',.96,50))
                for label,view,start_s,count in jobs:
                    f0,_=sample(start_s);place(f0,view)
                    for _ in range(3):
                        rep.orchestrator.step(rt_subframes=4,delta_time=0,wait_for_render=True)
                    if cfg.get('/rtx/rendermode')!='RealTimePathTracing' or cfg.get('/rtx/post/aa/op')!=4:
                        raise ValueError('Unexpected motion display renderer')
                    path=out/(label.replace('_','-')+'.mp4')
                    seq=[];fps=25
                    cmd=[str(args.ffmpeg),'-hide_banner','-loglevel','error','-n','-f','rawvideo','-pixel_format','rgb24',
                         '-video_size',f'{size[0]}x{size[1]}','-framerate',str(fps),'-i','pipe:0','-an','-c:v','libx264','-preset','fast',
                         '-crf','17','-threads','6','-pix_fmt','yuv420p','-g','25','-movflags','+faststart',str(path)]
                    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
                    try:
                        for i in range(count):
                            f,witness=sample(round(start_s+i/fps,6));place(f,view);pix=photo(4)
                            proc.stdin.write(memoryview(pix));seq.append(witness)
                        proc.stdin.close()
                        if proc.wait()!=0:raise RuntimeError('Movie encoder failed')
                    finally:
                        if proc.poll() is None:proc.kill();proc.wait()
                    stream=json.loads(subprocess.check_output([str(args.ffmpeg.with_name('ffprobe'+args.ffmpeg.suffix)),'-v','error',
                        '-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames,r_frame_rate,duration',
                        '-of','json',str(path)]))['streams'][0]
                    if int(stream['nb_read_frames'])!=count or stream['width']!=size[0] or stream['r_frame_rate']!='25/1':
                        raise ValueError('Movie failed full decode')
                    receipt['movies'][label]=dict(file=path.name,sha256=sha(path),profile=profile,policy=policy,source=metadata['run_id'],
                        view=view,render_mode='RealTimePathTracing',aa='DLAA native',ffprobe=stream,sequence=seq)
                    print('FILM',label,len(seq),flush=True)
            rgb.detach([prod]);prod.destroy()
        receipt['elapsed_s']=round(time.monotonic()-then,3)
        (out/'media.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    except Exception:
        print(traceback.format_exc(),flush=True);raise
    finally:
        app.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--cache',type=Path,default=ROOT/'build/endurance-capture/textures')
    p.add_argument('--preview',action='store_true',help='Label a static bind-pose appearance inspection in build/.')
    p.add_argument('--profile',choices=('low_centered','raised_centered','raised_offset'),default='low_centered')
    p.add_argument('--ffmpeg',type=Path);p.add_argument('--start-s',type=float,default=.80);p.add_argument('--duration-s',type=float,default=4.)
    a=p.parse_args();a.output=a.output.resolve();a.cache=a.cache.resolve()
    if a.preview and not a.output.is_relative_to(ROOT/'build'):p.error('Design previews belong in ignored build/ until native evidence exists')
    if not a.preview and (not a.ffmpeg or not a.ffmpeg.is_file()):p.error('A local FFmpeg binary is required for the native films')
    if a.output.exists():p.error('Choose a fresh output folder')
    if not 0<=a.start_s<25 or not .5<=a.duration_s<=12:p.error('Clip range outside the recorded mission budget')
    a.output.mkdir(parents=True);render(a)


if __name__=='__main__':main()
