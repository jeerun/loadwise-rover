"""Produce the default display copy from measured native half-float review frames."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_review_master import BUDGET, FREE_RESERVE, SIZE, contents, digest, pixel_sheet, record_file


def source_file(take, item):
    path=(take/item['file']).resolve()
    if not path.is_relative_to(take) or path.stat().st_size!=item['bytes'] or digest(path)!=item['sha256']:
        raise ValueError(f"Unverified source file: {item['file']}")
    return path


def display_table():
    import numpy as np
    # Every finite native HALF code maps through the same neutral-exposure
    # Hejl/Burgess-Dawson operator, including highlights beyond 1.0.
    radiance=np.arange(65536,dtype=np.uint16).view(np.float16).astype(np.float64)
    radiance[~np.isfinite(radiance)]=0
    x=np.maximum(0,radiance-.004)
    return np.rint(255*(x*(6.2*x+.5))/(x*(6.2*x+1.7)+.06)).astype(np.uint8)


def grade(take,item,table):
    import cv2
    import numpy as np
    src=item['hdr']
    if src['source_tick']!=item['source_tick'] or src['aov']!='HdrColor' or src['input_format']!='RGBA16F':
        raise ValueError('The native color source does not belong to this physical sample')
    buf=cv2.imread(str(source_file(take,src)),cv2.IMREAD_UNCHANGED)
    if buf is None or buf.shape!=(SIZE[1],SIZE[0],3) or buf.dtype!=np.float32:
        raise ValueError('Expected native UHD RGB half OpenEXR decoded by OpenCV')
    if not np.isfinite(buf).all():
        raise ValueError('Invalid radiance in the native frame')
    return table[buf.astype(np.float16).view(np.uint16)]


def check_reference(take,image,raw,ref):
    import cv2
    import numpy as np
    # Equal-area averaging compares the common field of view across native UHD
    # and archived Full HD. Camera and physical sample are checked by the caller.
    def small(x):
        return cv2.resize(x,(960,540),interpolation=cv2.INTER_AREA).astype(np.float32)
    full_reference=cv2.imread(str(ref))
    target=small(full_reference)
    native_rgb=cv2.imread(str(source_file(take,raw)))
    before=small(native_rgb)
    after=small(image)
    hdr=cv2.imread(str(source_file(take,raw['hdr'])),cv2.IMREAD_UNCHANGED)[::4,::4]
    clipped=np.rint(255*np.clip(hdr,0.,1.))
    raw_error=np.abs(clipped-native_rgb[::4,::4])
    return dict(reference=ref.name,reference_sha256=digest(ref),comparison_dimensions=[960,540],
                reference_native_dimensions=list(full_reference.shape[1::-1]),
                reference_mean_rgb=float(target.mean()),raw_mean_rgb=float(before.mean()),
                display_mean_rgb=float(after.mean()),raw_mae_255=float(np.abs(before-target).mean()),
                display_mae_255=float(np.abs(after-target).mean()),
                display_p95_absolute_error_255=float(np.percentile(np.abs(after-target),95)),
                native_rgb8_vs_clipped_hdr_stride=4,native_rgb8_vs_clipped_hdr_mae_255=float(raw_error.mean()),
                native_rgb8_vs_clipped_hdr_max_error_255=float(raw_error.max()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('take',type=Path)
    parser.add_argument('--ffmpeg',type=Path,required=True)
    args=parser.parse_args()
    os.environ.setdefault('OPENCV_IO_ENABLE_OPENEXR','1')
    import cv2
    cv2.setNumThreads(2)
    take=args.take.resolve()
    ws=take.parent
    native=take/'master.json'
    rec=json.loads(native.read_bytes())
    if rec['schema']!='loadwise-review-master/1' or rec['shot']!='full' or rec['hdr']!='all' or rec['dimensions']!=list(SIZE):
        raise ValueError('A completed native UHD RGB+HDR mission is required')
    if not args.ffmpeg.is_file() or not args.ffmpeg.with_name('ffprobe'+args.ffmpeg.suffix).is_file():
        raise ValueError('Install FFmpeg and ffprobe alongside each other')
    probe=args.ffmpeg.with_name('ffprobe'+args.ffmpeg.suffix)
    fps=rec['fps']
    count=rec['frames']
    if len(rec['sequence'])!=count or count==0:
        raise ValueError('Missing native frame sequence')
    cap=int(15_000_000*(2+count/fps))
    reserve=2*cap+90_000_000
    # One full 50 Hz dual-buffer native mission reserves less than 80 GB. Keep
    # 100 GB available for a concurrent GPU writer while grading on CPU.
    concurrent_reserve=100_000_000_000 if (ws/'.capture.lock').is_file() else 0
    if contents(ws)+reserve+concurrent_reserve>BUDGET or shutil.disk_usage(ws).free<FREE_RESERVE+reserve+concurrent_reserve:
        raise ValueError('Insufficient budget for CPU grade alongside an active capture')
    out=take/'display'
    out.mkdir()
    table=display_table()
    prior=ROOT/rec['comparison']['source_1080p']
    if digest(prior)!=rec['comparison']['source_1080p_sha256']:
        raise ValueError('Archive reference differs from the capture receipt')
    result=dict(schema='loadwise-uhd-display/1',mode='RECORDED REPLAY',run_id=rec['run_id'],
                native_master_sha256=digest(native),dimensions=list(SIZE),fps=fps,frames=count,
                transfer='Hejl/Burgess-Dawson, neutral exposure, zero black cutoff at 0.004, no additional gamma',
                lookup_u8_65536_sha256=hashlib.sha256(table).hexdigest(),
                generator_sha256_lf=hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
                source='RGB HALF OpenEXR from the measured native HdrColor AOV',
                first_sim_time_s=rec['first_sim_time_s'],last_sim_time_s=rec['last_sim_time_s'])
    for name in ('hero','matched_still'):
        source=rec[name]
        frame=grade(take,source,table)
        path=out/('hero.png' if name=='hero' else 'matched.png')
        if not cv2.imwrite(str(path),frame,[cv2.IMWRITE_PNG_COMPRESSION,3]):
            raise RuntimeError('Unable to write display still')
        result[name]=record_file(take,path,source_tick=source['source_tick'],sim_time_s=source['sim_time_s'],
                                 source_exr_sha256=source['hdr']['sha256'])
        refs={}
        if name=='matched_still':
            refs['archive_1080p']=check_reference(take,frame,source,prior)
            if rec.get('direct_reference'):
                direct=rec['direct_reference']
                if (direct['source_tick']!=source['source_tick'] or direct['camera']!=source['camera']
                        or direct['attached_color_aovs']!=['LdrColor']):
                    raise ValueError('Direct optical source has a different camera, tick or color buffer')
                refs['independent_2160p']=check_reference(take,frame,source,source_file(take,direct))
        if rec['profile']=='high':
            pilot=ws/'cargo'
            pilot_receipt=json.loads((pilot/'master.json').read_bytes())
            match=pilot_receipt[name]
            if (match['source_tick']!=source['source_tick'] or pilot_receipt['run_id']!=rec['run_id']
                or match['camera']!=source['camera']):
                raise ValueError('Independent native UHD camera calibration source differs')
            refs['independent_2160p']=check_reference(take,frame,source,source_file(pilot,match))
        result[name]['checks']=refs
    sheet=out/'inspection.png'
    boxes=pixel_sheet(prior,take/result['matched_still']['file'],sheet,rec['profile'])
    result['comparison']=record_file(take,sheet,source_1080p=rec['comparison']['source_1080p'],
                                     source_1080p_sha256=digest(prior),source_2160p=result['matched_still']['file'],
                                     crops_in_1080p_pixels=boxes,source_tick=rec['matched_still']['source_tick'])
    video=out/'review-4k.mp4'
    command=[str(args.ffmpeg),'-hide_banner','-loglevel','error','-n','-f','rawvideo','-pixel_format','bgr24',
             '-video_size','3840x2160','-framerate',str(fps),'-i','pipe:0','-frames:v',str(count),'-an',
             '-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p',
             '-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','iec61966-2-1',
             '-c:v','libx264','-preset','fast','-crf','17','-maxrate','80M','-bufsize','80M','-g',str(fps),
             '-threads','6','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=13:matrix_coefficients=1',
             '-movflags','+write_colr+faststart','-fs',str(cap),str(video)]
    encoder=subprocess.Popen(command,stdin=subprocess.PIPE)
    then=time.monotonic()
    sequence=[]
    try:
        for item in rec['sequence']:
            bgr=grade(take,item,table)
            encoder.stdin.write(memoryview(bgr))
            sequence.append(dict(source_tick=item['source_tick'],sim_time_s=item['sim_time_s'],
                                 source_exr_sha256=item['hdr']['sha256'],graded_bgr24_sha256=hashlib.sha256(bgr).hexdigest()))
        encoder.stdin.close()
        if encoder.wait()!=0:
            raise RuntimeError('FFmpeg encoding failed')
    finally:
        if encoder.poll() is None:
            encoder.kill()
            encoder.wait()
    stream=json.loads(subprocess.check_output([str(probe),'-v','error','-count_frames','-select_streams','v:0',
                       '-show_entries','stream=width,height,nb_read_frames,r_frame_rate,codec_name,pix_fmt,duration,color_space,color_transfer,color_primaries',
                       '-of','json',str(video)]))['streams'][0]
    if ((stream['width'],stream['height'])!=SIZE or int(stream['nb_read_frames'])!=count
            or stream['r_frame_rate']!=f'{fps}/1' or abs(float(stream['duration'])-count/fps)>.001
            or stream['codec_name']!='h264' or stream['pix_fmt']!='yuv420p' or stream['color_space']!='bt709'
            or stream['color_primaries']!='bt709' or stream['color_transfer']!='iec61966-2-1'):
        raise ValueError(f'Incomplete display master: {stream}')
    result['movie']=record_file(take,video,ffprobe=stream)
    result['sequence']=sequence
    result['movie_conversion_wall_s']=round(time.monotonic()-then,3)
    (out/'review.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    print(f"READY {video}: {count} native EXR samples mapped for display")


if __name__=='__main__':
    main()
