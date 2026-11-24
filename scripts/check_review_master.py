"""Verify local 4K review media against the recorded physical frames and native receipts."""
import argparse
import gzip
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import struct
import statistics
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_platform_lift import native_journal
FULL = (3840, 2160)
WORKSPACE_CAP = 500_000_000_000
RESERVE_BYTES = 200_000_000_000
THUMB = (128, 72)
EXPECTED_CARGO = {'cargo': ('high','turn'), 'cargo-high-full': ('high','full'), 'cargo-low-full': ('low','full')}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        value = hashlib.sha256()
        for block in iter(lambda: stream.read(1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def member(folder, name):
    path = (folder/name).resolve()
    check(not Path(name).is_absolute() and path.is_relative_to(folder.resolve()) and path.is_file(),
          f'Missing or external review asset: {name}')
    return path


def asset(folder, item):
    path = member(folder, item['file'])
    check(digest(path) == item['sha256'] and item.get('bytes',path.stat().st_size) == path.stat().st_size,
          'Changed media bytes: '+item['file'])
    return path


def normalized_source(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def png_rgb(path):
    with path.open('rb') as stream:
        header = stream.read(33)
    check(len(header)==33 and header[:16] == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' and
          struct.unpack('>IIBB',header[16:26]) == (*FULL,8,2),
          'Expected a 3840×2160 RGB8 lossless source frame: '+path.name)


def tools_for(ffmpeg):
    ff = shutil.which(str(ffmpeg)) if ffmpeg else shutil.which('ffmpeg')
    if not ff and not ffmpeg:
        # Documented Windows simulation host environment, with no user-specific checkout path.
        installed = Path.home()/'AppData/Local/LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
        ff = str(installed) if installed.is_file() else None
    check(ff, 'Specify an installed FFmpeg binary with --ffmpeg')
    ff = Path(ff).resolve()
    probe = ff.with_name('ffprobe'+ff.suffix)
    check(probe.is_file(), 'Expected matching ffprobe beside '+str(ff))
    return str(ff), str(probe)


def probe_media(probe, path):
    cmd = [probe,'-v','error','-show_entries','stream=codec_name,codec_type,width,height,pix_fmt,r_frame_rate,nb_frames:format=duration',
           '-of','json',str(path)]
    return json.loads(subprocess.check_output(cmd))


def thumbnails(ff, *, movie=None, pictures=()):
    """Decode all input pixels with FFmpeg; retain spatially averaged RGB planes for comparison."""
    src = ['-i',str(movie)] if movie else ['-f','image2pipe','-c:v','png','-i','pipe:0']
    args = [ff,'-hide_banner','-v','error','-xerror','-threads','2','-filter_threads','1',*src,
            '-vf',f'scale={THUMB[0]}:{THUMB[1]}:flags=area,format=rgb24','-threads','1',
            '-fps_mode','passthrough','-f','rawvideo','pipe:1']
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        with subprocess.Popen(args,stdin=subprocess.PIPE if not movie else subprocess.DEVNULL,
                              stdout=output,stderr=errors) as proc:
            if not movie:
                try:
                    for path in pictures:
                        with path.open('rb') as image:
                            shutil.copyfileobj(image,proc.stdin)
                except BrokenPipeError:
                    pass
                finally:
                    try:
                        proc.stdin.close()
                    except BrokenPipeError:
                        pass
            status = proc.wait(timeout=300)
            errors.seek(0)
            check(status==0, 'FFmpeg full decode failed: '+errors.read(2000).decode(errors='replace'))
        output.seek(0)
        return output.read()


def pixel_check(source, encoded, count):
    span = THUMB[0]*THUMB[1]*3
    check(len(source)==len(encoded)==span*count,'Frame count from decoded RGB differs')
    errors = []
    for i in range(count):
        section = slice(i*span,(i+1)*span)
        a,b = source[section],encoded[section]
        check(max(a)-min(a)>8,'Almost uniform rendered frame')
        errors.append(sum(abs(x-y) for x,y in zip(a,b))/span)
    # A lossy YUV 4:2:0 delivery should preserve broad colors and composition.
    # Exact source-frame bindings and the encoder probe are checked separately.
    check(max(errors)<=8., 'Encoded image sequence differs visibly from the retained PNGs')
    return {'comparison_resolution':list(THUMB),'compared_frames':count,
            'max_mean_rgb_error_8bit':round(max(errors),4),'mean_rgb_error_8bit':round(sum(errors)/count,4)}


def movie_check(folder, movie, entries, fps, ff, probe):
    images = [asset(folder, entry) for entry in entries]
    check(len(images)==len(set(images)), 'Repeated source image filename')
    for image in images:
        png_rgb(image)
    path = asset(folder, movie)
    stream = probe_media(probe,path)
    check(len(stream['streams'])==1,'Expected a single video stream')
    media = stream['streams'][0]
    duration = float(stream['format']['duration'])
    check((media['codec_name'],media['codec_type'],media['width'],media['height'],media['pix_fmt'])
          == ('h264','video',*FULL,'yuv420p') and int(media['nb_frames'])==len(images)
          and media['r_frame_rate']==f'{fps}/1' and abs(duration-len(images)/fps)<.001,
          'Encoded movie format, frame count or playback clock differs')
    packets=json.loads(subprocess.check_output([probe,'-v','error','-select_streams','v:0','-show_packets',
        '-show_entries','packet=pts_time,duration_time','-of','json',str(path)]))['packets']
    presentation=sorted((float(p['pts_time']),float(p['duration_time'])) for p in packets)
    check(len(presentation)==len(images) and all(abs(t-i/fps)<1e-5 and abs(dt-1/fps)<1e-5
          for i,(t,dt) in enumerate(presentation)),'Incorrect presentation timestamp or frame duration')
    pixels = pixel_check(thumbnails(ff,pictures=images),thumbnails(ff,movie=path),len(images))
    return dict(movie=media,movie_sha256=movie['sha256'],duration_s=duration,
                verified_presentation_timestamps=len(presentation),**pixels)


def timeline(entries, raw, fps):
    check(entries and fps>0,'Missing capture sequence')
    prev = None
    names, ticks = set(), []
    for item in entries:
        tick = item['source_tick']
        check(type(tick) is int and 0<=tick<len(raw) and raw[tick]['tick']==tick and
              abs(raw[tick]['time_s']-item['sim_time_s'])<=1e-8,'Frame tick/time differs from Gazebo')
        check(item['file'] not in names and (prev is None or tick>ticks[-1] and
              math.isclose(item['sim_time_s']-prev,1/fps,abs_tol=1e-8)), 'Duplicate or discontinuous rendered sample')
        names.add(item['file'])
        ticks.append(tick)
        prev = item['sim_time_s']
    return ticks


def required_ticks(raw, shot, turn_time, fps):
    check(fps in (25,50), 'Unsupported recorded frame rate')
    turn = round(turn_time * 50)
    if shot == 'turn':
        start, end = (turn - 37) / 50, (turn + 83) / 50
    else:
        check(shot == 'full', 'Unknown cargo shot')
        start, end = 0, raw[-1]['time_s']
    return [frame['tick'] for frame in raw if start - 1e-8 <= frame['time_s'] <= end + 1e-8
            and math.isclose(frame['time_s'] * fps, round(frame['time_s'] * fps), abs_tol=1e-8)]


def cropped_pixels(ff, path, rect):
    x,y,width,height = rect
    opts = ['-vf', f'format=rgb24,crop={width}:{height}:{x}:{y}', '-frames:v','1',
            '-threads','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    return subprocess.check_output([ff,'-v','error','-xerror','-i',str(path),*opts])


def inspect_sheet(ff, folder, comparison, matched, profile):
    archived = ROOT/'results/lift-height-review'
    records = json.loads((archived/'media.json').read_bytes())['clips']
    prior = records['platform' if profile=='high' else 'platform-low']
    reference = member(archived,prior['poster'])
    check(comparison['source_1080p']==reference.relative_to(ROOT).as_posix() and
          comparison['source_1080p_sha256']==digest(reference)==prior['poster_sha256'] and
          comparison['source_2160p']==matched['file'] and comparison['source_tick']==matched['source_tick'] and
          math.isclose(matched['sim_time_s'],prior['poster_sim_time_s'],abs_tol=1e-8),
          'Comparison does not show the archived reference at the recorded pose')
    regions = comparison['crops_in_1080p_pixels']
    check(len(regions)==2,'Expected two mechanical inspection regions')
    for row, (left,top,right,bottom) in enumerate(regions.values()):
        width,height = right-left,bottom-top
        check((width,height)==(230,140) and 0<=left<right<=1920 and 0<=top<bottom<=1080,'Invalid comparison crop')
        dx,dy = 2*width,2*height
        origin = cropped_pixels(ff,folder/matched['file'],(2*left,2*top,dx,dy))
        current = cropped_pixels(ff,folder/comparison['file'],(484,42+row*320,dx,dy))
        check(len(origin)==len(current)==dx*dy*3 and origin==current,'4K detail sheet differs from original 1:1 pixels')
        small = cropped_pixels(ff,reference,(left,top,width,height))
        enlarged = cropped_pixels(ff,folder/comparison['file'],(12,42+row*320,dx,dy))
        # JPEG decoders can differ slightly; compare each original pixel to its upper-left copy.
        sampled = bytearray()
        for y in range(0,dy,2):
            for x in range(0,dx,2):
                offset = (y*dx+x)*3
                sampled.extend(enlarged[offset:offset+3])
        check(len(small)==len(sampled)==width*height*3 and
              sum(abs(a-b) for a,b in zip(small,sampled))/len(small)<3.0,
              'Full-HD inspection differs from the archived reference image')
    return prior


def hdr_report(folder, capture, ff, python, use_cache):
    if capture.get('hdr','off')=='off':
        check(capture['shot']=='turn','Missing full-mission native HDR capture')
        return None
    check(capture['hdr']=='all','Incomplete paired HDR capture')
    frames=[capture['hero'],capture['matched_still'],*capture['sequence']]
    files=[]
    for item in frames:
        exr=item['hdr']
        path=member(folder,exr['file'])
        check(path.suffix=='.exr' and path.with_suffix('.png')==member(folder,item['file'])
              and exr['source_tick']==item['source_tick'] and exr['aov']=='HdrColor'
              and exr['input_format']=='RGBA16F' and exr['stored_format']=='OpenEXR RGB HALF ZIP',
              'Floating-point AOV and tonemapped sample differ')
        files.append({**exr,'path':str(path)})
    check(len({f['path'] for f in files})==len(files) and
          all(files[i]['exact_full_pixel_readback'] for i in (0,1,2,-1)),'Missing capture-time float roundtrip')
    if python is None:
        if importlib.util.find_spec('numpy'):
            python=Path(sys.executable)
        else:
            # The team's Windows FFmpeg and NumPy share one conda environment.
            python=Path(ff).parents[2]/'python.exe'
    check(Path(python).is_file(),'Specify --hdr-python with NumPy for the optional full EXR numeric audit')
    job=files
    if (folder/'display/review.json').is_file():
        job={'files':files,'folder':str(folder),'ffmpeg':ff,'ffprobe':tools_for(ff)[1],'use_cache':use_cache}
    process=subprocess.run([str(python),str(ROOT/'scripts/check_master_hdr.py')],input=json.dumps(job),
                           text=True,capture_output=True)
    check(process.returncode==0,'HDR numeric audit failed: '+process.stderr[-2000:])
    return json.loads(process.stdout)


def guard_report(folder, capture):
    if capture['shot']!='full':
        return None
    file=asset(folder,capture['scene']['guard_meshes'])
    with gzip.open(file,'rt') as stream:
        data=json.load(stream)
    check(data['schema']=='loadwise-uhd-guard-readback/1' and data['coordinates']=='mesh-local meters',
          'Unsupported composed-geometry record')
    meshes=data['meshes']
    check({m['path'] for m in meshes}=={'/World/Rover/knuckle_'+wheel+'/TireGuard' for wheel in ('fl','fr','rl','rr')}
          and len(meshes)==4,'Missing composed optical wheel guard')
    results=[]
    for mesh in meshes:
        pts,norm,counts,indices=(mesh[key] for key in ('points','normals','face_counts','face_indices'))
        check(mesh['type']=='Mesh' and not any('collision' in a.lower() or 'rigidbody' in a.lower() for a in mesh['applied_schemas'])
              and mesh['normal_interpolation']=='vertex' and len(pts)==len(norm)==1980 and
              counts.count(4)==1920 and counts.count(20)==2 and len(counts)==1922
              and sum(counts)==len(indices) and min(indices)==0 and max(indices)==len(pts)-1,
              'Composed guarded surface topology differs')
        radii=[math.hypot(v[0],v[2]) for v in pts]
        axial=[v[1] for v in pts]
        check(all(all(math.isfinite(x) for x in p) for p in pts)
              and all(abs(math.hypot(*v)-1)<1e-5 for v in norm)
              and abs(min(radii)-.090)<1e-7 and abs(max(radii)-.093)<1e-7
              and abs(max(axial)-min(axial)-.049)<1e-7,'Actual guard envelope or normals differ')
        angles={round(math.degrees(math.atan2(v[2],v[0])),4) for v in pts}
        check(len(angles)==97 and min(angles)==32. and max(angles)==148.,'Missing smooth 116-degree sweep')
        rounded=[tuple(round(x,7) for x in p) for p in pts]
        edges={}
        start=0
        for count in counts:
            verts=[rounded[i] for i in indices[start:start+count]]
            for a,b in zip(verts,verts[1:]+verts[:1]):
                edges[(a,b)]=edges.get((a,b),0)+1
            start+=count
        check(all(a!=b and n==1 and edges.get((b,a))==1 for (a,b),n in edges.items()),
              'Guard readback has a hole or reversed face winding')
        results.append(dict(path=mesh['path'],vertices=len(pts),faces=len(counts),angular_segments=len(angles)-1))
    return {'source_sha256':digest(file),'optical_meshes':results}


def cargo(folder, ff, probe, hdr_python=None, use_cache=True):
    capture = json.loads((folder/'master.json').read_bytes())
    check(capture['schema']=='loadwise-review-master/1' and capture['mode']=='RECORDED REPLAY'
          and tuple(capture['dimensions'])==FULL,
          'Unexpected cargo master schema or dimensions')
    recorded = (ROOT/capture['source_dir']).resolve()
    check(recorded.parent==ROOT/'results/platform-lift' and recorded.name in ('qnx-high','qnx-low'),
          'Unrecognized onboard physical run')
    mission = json.loads((recorded/'mission.json').read_bytes())
    native_file = recorded/'native-session/native.json'
    receipt = json.loads(native_file.read_bytes())
    proof = json.loads((ROOT/'results/qnx_native/trial04/proof.json').read_bytes())
    replies = native_journal(recorded,mission,proof)
    poses = recorded/'poses.json.gz'
    check(digest(poses)==capture['pose_sha256']==mission['artifacts']['poses.json.gz']
          and digest(native_file)==capture['native_receipt_sha256']
          and receipt['physical_artifact_sha256']['mission.json']==digest(recorded/'mission.json')
          and receipt['physical_artifact_sha256']['poses.json.gz']==capture['pose_sha256']
          and receipt['guest_identity']['system']=='QNX' and receipt['guest_identity']['release']=='8.0.0'
          and receipt['status']=='passed' and receipt['run_id']==capture['run_id']==mission['run']
          and capture['profile']==mission['preset'] and capture['physical_source_sha256']==mission['artifacts'],
          'Wrong cargo source identity')
    with gzip.open(poses,'rt') as stream:
        journal = json.load(stream)
    check(journal['run_id']==mission['run'], 'Wrong pose run')
    fps, entries = capture['fps'], capture['sequence']
    ticks = timeline(entries,journal['frames'],fps)
    check(ticks==required_ticks(journal['frames'],capture['shot'],mission['turn']['time_s'],fps),
          'Master does not cover its exact requested physical trajectory and clock')
    check(capture['frames']==len(ticks) and len(replies)==len(journal['frames'])*2,
          'Receipt counts differ from the native and physical samples')
    snapshot=folder/'capture-snapshot.py'
    recipe=snapshot if snapshot.is_file() else ROOT/'isaac_bridge/capture_review_master.py'
    check(capture['source_script_sha256_lf']==normalized_source(recipe),
          'Cargo capture recipe differs from the recorded recipe')
    if 'source_snapshot' in capture:
        check(asset(folder,capture['source_snapshot']).resolve()==recipe.resolve(),'Wrong producing source snapshot')
    if 'component_sources_sha256_lf' in capture:
        for name,h in capture['component_sources_sha256_lf'].items():
            check(normalized_source(member(ROOT,name))==h,'Changed cargo renderer dependency: '+name)
    movie_mode=capture.get('movie_render_mode')
    if movie_mode is None and capture['renderer']=='Isaac Sim 6.2.0 PathTracing, native RGB8 render product':
        movie_mode='PathTracing'
    portrait_mode=capture.get('portrait_render_mode', movie_mode)
    check(movie_mode in ('PathTracing','RayTracedLighting','RealTimePathTracing') and portrait_mode=='PathTracing' and
          tuple(capture.get('render_product_dimensions',capture['dimensions']))==FULL and
          (capture['shot']!='turn' or movie_mode=='PathTracing') and
          all(capture[k]['samples_setting']==192 for k in ('hero','matched_still')),
          'Unrecognized film renderer or missing path-traced portrait quality')
    if 'journal' in capture:
        journal_file=asset(folder,capture['journal'])
        samples=[json.loads(line) for line in journal_file.read_text().splitlines()]
        check(samples==entries and all(e['render_mode']==movie_mode and
              e['aa_mode_setting']==capture['movie_aa_setting'] for e in entries)
              and capture['movie_aa_setting'] in (0,4),
              'Native resolution, render mode or frame journal mismatch')
    times=[e['render_wall_s'] for e in entries]
    check(all(math.isfinite(t) and t>0 for t in times)
          and math.isclose(statistics.median(times),capture['frame_render_wall_s_p50'],abs_tol=1e-8)
          and math.isclose(sorted(times)[math.ceil(.95*len(times))-1],capture['frame_render_wall_s_p95'],abs_tol=1e-8),
          'Cargo capture timing differs from logged frames')
    gpu=[]
    for line in member(folder,'gpu.csv').read_text().splitlines():
        fields=[s.strip() for s in line.split(',')]
        if len(fields)==2 and all(s.isdigit() for s in fields):
            gpu.append(tuple(map(int,fields)))
    check(gpu and len(gpu)==capture['gpu_samples'] and all(0<=g[1]<=100 for g in gpu)
          and max(g[0] for g in gpu)==capture['device_peak_used_mib']
          and max(g[1] for g in gpu)==capture['device_peak_util_percent']
          and capture['budget_bytes']==WORKSPACE_CAP and capture['minimum_free_reserve_bytes']==RESERVE_BYTES
          and capture['disk_free_before_bytes']>=RESERVE_BYTES
          and capture['workspace_bytes_before_receipt']<=WORKSPACE_CAP,
          'GPU sampling or capture storage record differs')
    optical = movie_check(folder,capture['movie'],entries,fps,ff,probe)
    stills = {}
    for label in ('hero','matched_still','comparison'):
        entry=capture[label]
        path=asset(folder,entry)
        point=journal['frames'][entry['source_tick']]
        check(point['tick']==entry['source_tick'] and math.isclose(point['time_s'],entry['sim_time_s'],abs_tol=1e-8),
              'Still inspection timestamp differs from raw trajectory')
        photo=probe_media(probe,path)['streams'][0]
        dimensions=[photo['width'],photo['height']]
        if label!='comparison':
            check(tuple(dimensions)==FULL,'Still is not full resolution: '+label)
            png_rgb(path)
        else:
            check(dimensions==[956,683], 'Wrong 1:1 comparison dimensions')
        subprocess.run([ff,'-v','error','-xerror','-i',str(path),'-frames:v','1','-f','null','-'],check=True)
        stills[label]={'file':entry['file'],'dimensions':dimensions,'sha256':entry['sha256'],'sim_time_s':entry['sim_time_s']}
    check(math.isclose(capture['hero']['sim_time_s'],mission['turn']['time_s'],abs_tol=1e-8),
          'Turn photograph does not depict the native turn-entry sample')
    prior=inspect_sheet(ff,folder,capture['comparison'],capture['matched_still'],mission['preset'])
    optics=('rig','camera','axes','scope','scissor_pin_spacing_m','hidden_original_rack_and_case')
    check(all(capture['scene'][key]==prior[key] for key in optics) and
          all(normalized_source(member(ROOT/'isaac_bridge',name))==h for name,h in prior['code_sha256_lf'].items()),
          'Cargo optical mechanism or matched original camera recipe differs')
    guard=capture['scene'].get('uhd_wheel_arches')
    if guard is not None:
        check(guard['guards']==4 and guard['angular_segments']>guard['original_segments']
              and guard['surface']=='optical mesh' and guard['radius_range_m']==[.090,.093],
              'Changed wheel-guard design envelope or model scope')
    return dict(run=mission['run'],preset=mission['preset'],shot=capture['shot'],native_guest=receipt['guest_identity'],
                package=folder.name,source_pose_sha256=capture['pose_sha256'],native_reply_count=len(replies),
                turn=mission['turn'],turn_route_reply=replies[2*capture['hero']['source_tick']]['reply'],
                ticks=[ticks[0],ticks[-1]],simulation_range_s=[entries[0]['sim_time_s'],entries[-1]['sim_time_s']],
                renderer=capture['renderer'],movie_render_mode=movie_mode,portrait_render_mode=portrait_mode,
                capture_source_sha256_lf=normalized_source(recipe),
                device=capture['device'],device_peak_used_mib=max(g[0] for g in gpu),
                render_wall_s_p50=capture['frame_render_wall_s_p50'],render_wall_s_p95=capture['frame_render_wall_s_p95'],
                stills=stills,guards=guard_report(folder,capture),hdr=hdr_report(folder,capture,ff,hdr_python,use_cache),**optical)


def scout(folder, ff, probe):
    manifest = json.loads((folder/'receipt.json').read_bytes())
    check(manifest['schema']=='loadwise-scout-uhd-review/1','Wrong Scout review schema')
    base = ROOT/'results/product-studio'
    archive = json.loads((base/'portraits.json').read_bytes())
    atlas = json.loads((ROOT/'results/vehicle-atlas/atlas.json').read_bytes())['shots']
    expected = {row['file']:row for row in archive['photos'] if row['file'].startswith('scout-')}
    check(manifest['mode']==archive['mode']=='RECORDED REPLAY' and
          manifest['portrait_manifest_sha256']==digest(base/'portraits.json') and
          manifest['atlas_manifest_sha256']==digest(ROOT/'results/vehicle-atlas/atlas.json'),
          'Wrong archived Scout manifest')
    check(set(expected)=={r['file'] for r in manifest['images']} and len(manifest['images'])==2,
          'Scout photo inventory differs')
    images=[]
    for entry in manifest['images']:
        path = asset(folder,entry)
        shot = expected[entry['file']]
        check(digest(base/path.name)==entry['sha256']==shot['sha256'] and
              shot['tiles_per_axis']==2 and shot['guard_pixels']==32 and shot['render_mode']=='PathTracing'
              and archive['requested_samples']==128, 'Changed original Scout portrait')
        recorded=ROOT/'results'/shot['directory']
        for name,value in shot['inputs'].items():
            check(digest(recorded/name)==value,'Scout evidence differs: '+name)
        native=json.loads((recorded.parent/'native.json').read_bytes())
        check(native['session_id']==entry['run_id']==shot['run'] and native['status']=='completed'
              and native['guest_identity']['release']=='8.0.0' and native['guest_identity']['system']=='QNX',
              'Scout native run mismatch')
        check(entry['native_receipt_sha256']==digest(recorded.parent/'native.json') and entry['source_files']==shot['inputs']
              and entry['source_dir']==recorded.relative_to(ROOT).as_posix() and entry['frame_index']==shot['frame'],
              'Scout receipt does not bind the expected native or physical source')
        with gzip.open(recorded/'frames.ndjson.gz','rt') as stream:
            frames=[json.loads(line) for line in stream]
        found=[f for f in frames if abs(f['time_s']-shot['time_sim_s'])<=1e-8]
        check(len(found)==1 and found[0]['session_id']==shot['run'] and entry['source_seq']==found[0]['seq']
              and abs(entry['simulation_time_s']-found[0]['time_s'])<=1e-8,'Scout physical frame mismatch')
        atlas_shot=atlas[shot['index']]
        body = found[0]['poses'][found[0]['links'].index(atlas_shot['physical']['anchor'])]
        check(body == atlas_shot['physical']['anchor_pose_m_xyzw'] == entry['anchor_pose_m_xyzw']
              and found[0]['phase'] == entry['phase'] and shot['source_frame_sha256']==atlas_shot['evaluated_frame_sha256']
              and all(native['artifact_sha256']['motion/'+k]==h for k,h in entry['source_files'].items()),
              'Scout body and frame identity differ from native evidence')
        format=probe_media(probe,path)['streams'][0]
        check((format['codec_name'],format['width'],format['height'])==('mjpeg',*FULL)
              and tuple(entry['resolution'])==FULL,'Wrong Scout image dimensions')
        subprocess.run([ff,'-v','error','-xerror','-i',str(path),'-frames:v','1','-f','null','-'],check=True)
        images.append(dict(file=entry['file'],sha256=entry['sha256'],raw_seq=found[0]['seq'],
                           display_frame=shot['frame'],time_s=found[0]['time_s'],run=shot['run'],width=FULL[0],height=FULL[1]))
    return dict(renderer=archive['renderer'],samples=archive['requested_samples'],images=images)


def scout_action(folder, ff, probe):
    receipt=json.loads((folder/'receipt.json').read_bytes())
    check(receipt['schema']=='loadwise-scout-uhd-action/1' and receipt['mode']=='RECORDED REPLAY' and
          receipt['render_mode']=='PathTracing' and receipt['fps']==25 and tuple(receipt['dimensions'])==FULL,
          'Unexpected Scout recovery format')
    archived=ROOT/'results/scout-balanced/native/fall/front/lever-1ms'
    native_file=archived/'native.json'
    native=json.loads(native_file.read_bytes())
    atlas=json.loads((ROOT/'results/vehicle-atlas/atlas.json').read_bytes())['shots'][23]
    check(receipt['source_dir']==(archived/'motion').relative_to(ROOT).as_posix() and
          native['status']=='completed' and native['session_id']==atlas['run']==receipt['run_id'] and
          native['guest_identity']==receipt['guest_identity'] and native['guest_identity']['system']=='QNX'
          and native['guest_identity']['release']=='8.0.0' and native['events']==receipt['native_events'] and
          digest(native_file)==receipt['native_receipt_sha256'] and receipt['source_files']==atlas['inputs'] and
          digest(member(folder,receipt['evaluated_geometry_file']))==receipt['source_frame_sha256']==atlas['evaluated_frame_sha256'],
          'Scout recovery source identity differs')
    for name,h in receipt['source_files'].items():
        check(h==native['artifact_sha256']['motion/'+name]==digest(member(archived/'motion',name)), 'Changed Scout source '+name)
    resource_source=None
    for name,h in receipt['render_sources_sha256_lf'].items():
        current=normalized_source(member(ROOT/'isaac_bridge',name))
        if name=='capture_review_master.py' and h!=current:
            snapshot=folder/'source'/name
            check(snapshot.is_file(), 'Missing historical resource-check source '+name)
            current=normalized_source(snapshot)
            resource_source=dict(file=snapshot.relative_to(folder).as_posix(),sha256_lf=current)
        check(h==current,'Scout renderer source differs: '+name)
    with gzip.open(archived/'motion/frames.ndjson.gz','rt') as stream:
        frames = [json.loads(line) for line in stream]
    recorded = [f for f in frames if 16.88-1e-8<=f['time_s']<=20.56+1e-8]
    images=receipt['frames']
    check(len(recorded)==len(images)==93,'Incomplete physical recovery sequence')
    phases={}
    for i,(frame,image) in enumerate(zip(recorded,images)):
        pose=hashlib.sha256(json.dumps(frame['poses'],separators=(',',':')).encode()).hexdigest()
        check(frame['session_id']==native['session_id'] and i==image['frame'] and frame['seq']==image['source_seq']
              and math.isclose(frame['time_s'],(422+i)/25,abs_tol=1e-8)
              and math.isclose(frame['time_s'],image['time_sim_s'],abs_tol=1e-8) and frame['phase']==image['phase']
              and pose==image['poses_sha256'],'Scout movie sample differs from measured phase or link poses')
        phases.setdefault(frame['phase'],frame['time_s'])
    check(list(phases)==['transfer','fall','deploy','wheel_catch','recovered'] and
          math.isclose(phases['recovered'],native['events']['recovered_s'],abs_tol=1e-8), 'Missing actual recovery event')
    return dict(run=native['session_id'],native_guest=native['guest_identity'],phase_start_s=phases,
                resource_helper_snapshot=resource_source,
                source_range=[recorded[0]['seq'],recorded[-1]['seq']],**movie_check(folder,receipt['movie'],images,25,ff,probe))


def atlas(folder, ff, probe):
    from isaac_bridge.check_atlas import validate

    origin=ROOT/'results/vehicle-atlas'
    old_path=origin/'atlas.json'
    old=json.loads(old_path.read_bytes())
    masters=json.loads((folder/'atlas.json').read_bytes())
    original_checks=validate(origin,old)
    check(masters['schema']=='loadwise-uhd-atlas/1' and masters['mode']=='RECORDED REPLAY'
          and masters['render_mode']=='PathTracing' and tuple(masters['dimensions'])==FULL
          and masters['hd_atlas_sha256']==digest(old_path) and
          [r['index'] for r in masters['shots']]==list(range(30)) and original_checks['source_pose_checks']==30,
          'UHD atlas inventory differs from the verified simulation library')
    for name,h in masters['render_sources_sha256_lf'].items():
        check(h==normalized_source(member(ROOT/'isaac_bridge',name)),'Atlas source differs: '+name)
    geometry=json.loads(member(folder.parent,'stockroom-cpu.json').read_bytes())
    check(len(geometry['shots'])==30 and geometry['status']=='PASS' and geometry['hd_atlas_sha256']==digest(old_path),
          'Missing before/after optical assembly and camera evidence')
    shots=[]
    textures={}
    for shot,prior,witness in zip(masters['shots'],old['shots'],geometry['shots']):
        keys=('index','run','title','family','file','time_sim_s','directory','inputs','frame','camera',
              'eye_m','target_m','vertical_fov_deg','presentation_sha256','triangles','physical')
        check(all(shot[k]==prior[k] for k in keys) and shot['hd_evaluated_frame_sha256']==prior['evaluated_frame_sha256']
              and shot['hd_image_sha256']==prior['sha256'], 'Changed physical pose, camera or optical scene')
        if shot['source_page_sha256']==prior['source_page_sha256']:
            check(shot['evaluated_frame_sha256']==prior['evaluated_frame_sha256'], 'Evaluated scene hash differs')
        finish=shot['stockroom_finish']
        check((witness['index'],witness['run'])==(shot['index'],shot['run']) and witness['frozen_meshes']>0
              and finish==witness['stockroom_finish'] and finish['schema']=='loadwise-stockroom-finish/1'
              and finish['rounded_prototypes']==20 and finish['wood_and_carton_instances']==2344
              and finish['printed_stock_labels']==238 and len(finish['texture_sha256'])==32,
              'Stockroom optical placements or material identities differ')
        if not textures:
            textures={k:digest(member(folder/'textures/stockroom',k)) for k in finish['texture_sha256']}
        check(textures==finish['texture_sha256'],'Changed stockroom texture bytes')
        path=asset(folder,shot)
        info=probe_media(probe,path)['streams'][0]
        check((info['codec_name'],info['width'],info['height'])==('mjpeg',*FULL),'UHD atlas photograph dimensions differ')
        hd=thumbnails(ff,movie=origin/prior['file'])
        uhd=thumbnails(ff,movie=path)
        check(len(hd)==len(uhd)==THUMB[0]*THUMB[1]*3,'Atlas still did not decode')
        mae=sum(abs(x-y) for x,y in zip(hd,uhd))/len(hd)
        check(mae<=17.,'UHD composition differs from the archived plate '+prior['file'])
        shots.append(dict(index=shot['index'],run=shot['run'],time_s=shot['time_sim_s'],file=shot['file'],
                          sha256=shot['sha256'],rgb_mae_vs_hd=round(mae,4)))
    sheet=asset(folder,masters['contact_sheet'])
    sheet_info=probe_media(probe,sheet)['streams'][0]
    check(sheet_info['codec_name']=='mjpeg' and bool(thumbnails(ff,movie=sheet)), 'Invalid atlas contact sheet')
    return dict(shots=shots,families=len({s['family'] for s in masters['shots']}),source_pose_checks=30,
                unchanged_stage_witness_sha256=digest(folder.parent/'stockroom-cpu.json'),verified_stockroom_textures=len(textures),
                contact_sheet=dict(file=sheet.name,sha256=digest(sheet),width=sheet_info['width'],height=sheet_info['height']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,default=ROOT/'build/master-4k')
    parser.add_argument('--ffmpeg',type=Path)
    parser.add_argument('--hdr-python',type=Path,help='Python interpreter with NumPy for optional OpenEXR readback')
    parser.add_argument('--fresh-hdr',action='store_true',help='Decode every float image again without the local numerical cache')
    parser.add_argument('--package',choices=[*EXPECTED_CARGO,'scout','scout-action','trials-uhd'],
                        help='Inspect a single completed package; omit for the complete independent handoff')
    parser.add_argument('--output',type=Path,help='Write the combined verifier report')
    args=parser.parse_args()
    where=args.workspace.resolve()
    ff,probe=tools_for(args.ffmpeg)
    disk=sum(p.stat().st_size for p in where.rglob('*') if p.is_file())
    free=shutil.disk_usage(where).free
    check(disk<=WORKSPACE_CAP and free>=RESERVE_BYTES,'Local review footprint exceeds 500 GB or free space is below 200 GB')
    selected=[args.package] if args.package else [*EXPECTED_CARGO,'scout','scout-action']
    if not args.package and (where/'trials-uhd/atlas.json').is_file():
        selected.append('trials-uhd')
    for name in selected:
        manifest='master.json' if name in EXPECTED_CARGO else 'atlas.json' if name=='trials-uhd' else 'receipt.json'
        member(where,name+'/'+manifest)
    report=dict(schema='loadwise-independent-uhd-review/1',packages_selected=selected,cargo={},
                workspace_bytes_at_start=disk,workspace_limit_bytes=WORKSPACE_CAP,
                free_volume_bytes_at_start=free,min_free_volume_bytes=RESERVE_BYTES,
                ffmpeg=subprocess.check_output([ff,'-version'],text=True).splitlines()[0],passed=True)
    for name in selected:
        if name=='scout':
            report['scout']=scout(where/name,ff,probe)
        elif name=='scout-action':
            report['scout_action']=scout_action(where/name,ff,probe)
        elif name=='trials-uhd':
            report['atlas']=atlas(where/name,ff,probe)
        else:
            run=cargo(where/name,ff,probe,args.hdr_python,not args.fresh_hdr)
            check((run['preset'],run['shot'])==EXPECTED_CARGO[name], 'Wrong optional capture for '+name)
            report['cargo'][name]=run
            if run['shot']=='full':
                display=run['hdr']['display']
                if display is not None:
                    report['passed'] &= display['registered_visual_gates_pass']
                elif args.package is None:
                    raise ValueError('Missing final graded display for '+name)
    raw=json.dumps(report,indent=2,allow_nan=False)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        stage=args.output.with_suffix(args.output.suffix+'.tmp')
        stage.write_text(raw,encoding='utf8',newline='\n')
        os.replace(stage,args.output)
    print(raw)
    if not report['passed']:
        sys.exit('Registered visual criteria missed; see measured gates in the report')


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
