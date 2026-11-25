"""Film an independent cargo body, station pusher and receiving cell from a physical handoff."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_endurance import LINKS, SOURCES, sha
from sim.endurance import SPEC, model_sha256


def read_trial(folder):
    trial = json.loads((folder/'trial.json').read_bytes())
    native = json.loads((folder/'receipt.json').read_bytes())
    journal = json.loads(gzip.decompress((folder/'poses.json.gz').read_bytes()))
    with (folder/'trace.csv').open(encoding='utf8',newline='') as stream:
        rows = list(csv.DictReader(stream))
    wires = [json.loads(line) for line in gzip.decompress((folder/'exchange.ndjson.gz').read_bytes()).splitlines()]
    frames = journal['frames']
    run_id = trial['run_id']
    if (trial['status'] != 'PASS' or not trial['transfer_completed'] or trial['control'] != 'QNX 8.0'
        or native['execution'] != 'LIVE QNX' or native['status'] != 'passed'
        or native['guest_identity']['system'] != 'QNX' or native['run_id'] != run_id
        or journal['run_id'] != run_id or journal['link_order'] != [*LINKS,'case','pusher','shelf']
        or trial['model_sha256'] != model_sha256() or native['model_sha256'] != model_sha256()
        or journal['model_sha256'] != model_sha256() or not rows or len(rows) != len(wires) or len(rows) != len(frames)
        or sha(folder/'exchange.ndjson.gz') != native['exchange_sha256']
        or trial['source_dock']['run_id'] != native['arrival_run_id']):
        raise ValueError('Need a passed native free-case transfer and its measured link records')
    for filename, digest in trial['files'].items():
        if sha(folder/filename) != digest:
            raise ValueError(f'Physical file changed: {filename}')
    for index,(row,frame,exchange) in enumerate(zip(rows,frames,wires,strict=True)):
        p = frame['poses']
        reply = exchange['reply'].split()
        if (frame['seq'] != int(row['seq']) or frame['seq'] != exchange['seq']
            or abs(frame['time_s'] - float(row['time_s'])) > 1.e-7 or abs(frame['time_s']-index*.02)>1.e-7
            or reply[:3] != ['LWHANDOFF1','C',run_id] or int(reply[3]) != frame['seq']
            or reply[5] != native['arrival_run_id'] or reply[6] != row['phase']
            or len(p) != 12 or any(len(t)!=7 or not all(math.isfinite(a) for a in t)
                or abs(sum(a*a for a in t[3:])-1)>1.e-5 for t in p)
            or math.dist(p[9][:3], [float(row[f'case_{k}_m']) for k in 'xyz'])>1.e-6):
            raise ValueError(f'Unjoined native reply, observation or pose at {index}')
    sdf = ET.parse(folder/'world.sdf')
    def box(model,link,name):
        c = sdf.find(f".//world/model[@name='{model}']/link[@name='{link}']/collision[@name='{name}']")
        if c is None or any(float(n) for n in c.findtext('pose','0 0 0 0 0 0').split()):
            raise ValueError(f'Unrecognised physical collision origin for {model}/{name}')
        return [float(n) for n in c.findtext('geometry/box/size').split()]
    dims = dict(shelf_size_m=box('receiver','shelf','support'),
                pusher_size_m=box('station_drive','pad','pusher'),
                case_size_m=box('free_case','parcel','case'),
                powered=trial['receiver']=='conveyor',
                receiver=trial['receiver'],base_station_xy_m=trial['source_dock']['registered_dock_xy_m'])
    if dims['case_size_m'] != SPEC['payload']['dimensions_m'] or abs(
        frames[0]['poses'][11][2]+dims['shelf_size_m'][2]/2-trial['shelf_top_m'])>1.e-6:
        raise ValueError('Authored station surface does not match its measured contact plane')
    return trial, rows, frames, dims


def capture(args):
    trial, rows, frames, fixture = read_trial(args.source)
    from isaacsim import SimulationApp
    app = SimulationApp(dict(headless=True, width=640, height=360, disable_viewport_updates=True,
                             multi_gpu=False, fast_shutdown=False, renderer='PathTracing'))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Gf, UsdGeom
        from isaac_bridge.endurance_vehicle import author_vehicle, metalwork
        from isaac_bridge.endurance_scene import test_bay
        from isaac_bridge.handoff_camera import fitted_camera
        from isaac_bridge.handoff_fixture import movable_case, pusher_face, receiving_surface, pusher_drive
        ctx = omni.usd.get_context()
        ctx.new_stage()
        stage = ctx.get_stage()
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, '/World').GetPrim())
        UsdGeom.SetStageMetersPerUnit(stage, 1.)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        build_dir = ROOT/'build'
        build_dir.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=build_dir, prefix='factory-handoff-', ignore_cleanup_errors=True) as cache:
            test_bay(stage, Path(cache)/'textures')
            author_vehicle(stage, trial['profile'])
            mats = metalwork(stage)
            transforms = [UsdGeom.Xformable(stage.GetPrimAtPath('/World/Rover/'+link)).GetOrderedXformOps()
                          for link in LINKS]
            shelf_center = frames[0]['poses'][11]
            additions = [movable_case(stage, mats, SPEC['payload']['dimensions_m']),
                         pusher_face(stage, mats, fixture['pusher_size_m']),
                         receiving_surface(stage, mats, fixture['shelf_size_m'], shelf_center[2], fixture['powered'])]
            drive = pusher_drive(stage, mats, frames[0]['poses'][10], fixture['pusher_size_m'][1])
            drive(frames[0]['poses'][10])
            for xf in additions:
                transforms.append([xf.AddTranslateOp(), xf.AddOrientOp(UsdGeom.XformOp.PrecisionDouble)])
            if stage.GetPrimAtPath('/World/Rover/base/CargoFixture/TransitCase'):
                raise ValueError('A second, fixed case would obscure the independently measured load')
            final_retreat = float(rows[-1]['retreat_m'])
            if final_retreat < .25:
                raise ValueError('A deposited case and a retreating carrier are required')
            settled = next(i for i,row in enumerate(rows)
                           if row['phase']=='COMPLETE' and float(row['retreat_m']) >= final_retreat-.015)
            source_frames = list(range(0, min(len(frames),settled+16), 2))
            if len(source_frames) < 25:
                raise ValueError('Need at least one second of recorded transfer history')
            start_case = frames[0]['poses'][9]
            end_case = frames[-1]['poses'][9]
            eye,target,focal,framing = fitted_camera(stage,transforms,frames,source_frames)
            camera = UsdGeom.Camera.Define(stage,'/World/HandoffCamera')
            camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
            camera.CreateHorizontalApertureAttr(36.)
            camera.CreateVerticalApertureAttr(20.25)
            camera.CreateFocalLengthAttr(focal)
            camera.CreateClippingRangeAttr((.025,100.))
            timeline = omni.timeline.get_timeline_interface()
            timeline.pause()
            timeline.commit()
            rep.orchestrator.set_capture_on_play(False)
            cfg = carb.settings.get_settings()
            for name, value in {'post/tonemap/op':4, 'post/tonemap/filmIso':200., 'post/tonemap/whitepoint':6400.,
                                'post/motionblur/enabled':False, 'post/dof/enabled':False, 'post/aa/op':0,
                                'pathtracing/totalSpp':128, 'pathtracing/spp':8, 'pathtracing/maxBounces':6,
                                'pathtracing/optixDenoiser/enabled':True}.items():
                cfg.set('/rtx/'+name, value)
            product = rep.create.render_product(str(camera.GetPath()), (1920,1080))
            rgb = rep.AnnotatorRegistry.get_annotator('rgb')
            rgb.attach([product])

            def photograph(index, samples):
                for ops, pose in zip(transforms,frames[index]['poses'],strict=True):
                    ops[0].Set(Gf.Vec3d(*pose[:3]))
                    ops[1].Set(Gf.Quatd(pose[6],Gf.Vec3d(*pose[3:6])))
                drive(frames[index]['poses'][10])
                app.update()
                rep.orchestrator.step(rt_subframes=samples,delta_time=0,wait_for_render=True)
                pixels = np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                if pixels.shape != (1080,1920,3) or timeline.is_playing() or pixels[::8,::8].std() < 15:
                    raise ValueError('Expected a populated paused native-resolution image')
                return pixels

            for _ in range(12):
                app.update()
            # Choose a measured photograph where the case has travelled 85%
            # of its full recorded horizontal displacement. This also works for a belt outlet.
            total = math.dist(end_case[:2], start_case[:2])
            key = min(source_frames, key=lambda i: abs(math.dist(frames[i]['poses'][9][:2],start_case[:2])-.85*total))
            poster, film = args.output/'handoff.jpg', args.output/'handoff.mp4'
            Image.fromarray(photograph(key,16)).save(poster,quality=95,subsampling=0)
            cfg.set('/rtx/rendermode','RealTimePathTracing')
            cfg.set('/rtx/post/aa/op',4)
            photograph(source_frames[0],8)
            cmd = [str(args.ffmpeg),'-v','error','-n','-f','rawvideo','-pixel_format','rgb24','-video_size','1920x1080',
                   '-framerate','25','-i','pipe:0','-an','-c:v','libx264','-preset','fast','-crf','17',
                   '-threads','6','-pix_fmt','yuv420p','-g','25','-movflags','+faststart',str(film)]
            proc = subprocess.Popen(cmd,stdin=subprocess.PIPE)
            try:
                for index in source_frames:
                    proc.stdin.write(memoryview(photograph(index,4)))
                proc.stdin.close()
                if proc.wait() != 0:
                    raise RuntimeError('FFmpeg could not encode the full measured sequence')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            rgb.detach([product])
            product.destroy()
            stream = json.loads(subprocess.check_output([str(args.ffmpeg.with_name('ffprobe'+args.ffmpeg.suffix)),
                '-v','error','-count_frames','-select_streams','v:0','-show_entries',
                'stream=width,height,r_frame_rate,nb_read_frames,duration','-of','json',str(film)]))['streams'][0]
            if (stream['width'],stream['height'],stream['r_frame_rate'],int(stream['nb_read_frames'])) != (
                    1920,1080,'25/1',len(source_frames)):
                raise ValueError('Encoded frames disagree with the original trajectory')
            files = [p for p in args.source.iterdir() if p.is_file() and p.suffix in ('.sdf','.json','.gz','.csv')]
            def witness(i):
                return dict(seq=frames[i]['seq'],time_s=frames[i]['time_s'],phase=rows[i]['phase'],
                            receiver_contact=rows[i]['receiver_contact']=='True',retreat_m=float(rows[i]['retreat_m']),
                            pusher_q_m=float(rows[i]['pusher_q_m']),case_xyz_m=frames[i]['poses'][9][:3])
            receipt = dict(schema='loadwise-station-handoff-film/1', mode='RECORDED REPLAY', run_id=trial['run_id'],
                           model_sha256=model_sha256(), profile=trial['profile'], source_folder=args.source.relative_to(ROOT).as_posix(),
                           source_sha256={p.name:sha(p) for p in sorted(files)}, fixture=fixture, poses_per_frame=12,
                           capture_sources_sha256_lf={p:hashlib.sha256((ROOT/p).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
                                for p in (*SOURCES,'isaac_bridge/handoff_fixture.py','isaac_bridge/handoff_camera.py',
                                          'isaac_bridge/capture_station_handoff.py')},
                           optical_engine='Isaac Sim 6.2.0, recorded Gazebo poses, physics paused',
                           physics_authority=trial['control'],source_dock=trial['source_dock']['run_id'],
                           setup=trial['stage'],
                           camera=dict(eye_m=list(eye),target_m=list(target),focal_mm=focal,aperture_mm=36.,
                                       framing=framing),
                           photo=dict(file=poster.name,sha256=sha(poster),render_mode='128-sample PathTracing',**witness(key)),
                           movie=dict(file=film.name,sha256=sha(film),stream=stream,render_mode='RTX real time, native DLAA',
                                      sequence=[witness(i) for i in source_frames]))
            smi = shutil.which('nvidia-smi')
            if smi:
                receipt['gpu'] = subprocess.check_output([smi,'--id=0','--query-gpu=name,driver_version,memory.total',
                                                         '--format=csv,noheader'],text=True).strip()
            (args.output/'media.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
            ctx.close_stage()
    finally:
        app.close()


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--ffmpeg',type=Path,required=True)
    args=parser.parse_args()
    args.source=args.source.resolve()
    args.output=args.output.resolve()
    if not args.ffmpeg.is_file():
        parser.error('Supply an existing FFmpeg executable')
    read_trial(args.source)
    args.output.mkdir(exist_ok=False,parents=True)
    capture(args)
