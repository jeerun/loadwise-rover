"""Compare UHD viewing media to a neutral filmic mapping of the native half-float source."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.check_master_hdr import demand, samples
from scripts.check_review_master import asset, digest, inspect_sheet, member, normalized_source, probe_media, thumbnails


def filmic_lut():
    values=np.arange(65536,dtype=np.uint16).view(np.float16).astype(np.float64)
    values[~np.isfinite(values)]=0  # The independent decoder rejects a frame containing any such sample.
    x=np.maximum(values-.004,0)
    return np.rint(255*(6.2*x*x+.5*x)/(6.2*x*x+1.7*x+.06)).astype(np.uint8)


def rgb8(ff,path):
    data=subprocess.check_output([ff,'-v','error','-xerror','-i',str(path),'-frames:v','1',
                                  '-f','rawvideo','-pix_fmt','rgb24','-threads','1','pipe:1'])
    demand(len(data)==3840*2160*3,'Expected native UHD RGB8 display image')
    return np.frombuffer(data,dtype=np.uint8).reshape(2160,3840,3)


def small(image):
    # Exact 30×30 area reduction. Each thumbnail comparison uses all native pixels.
    result=image.reshape(72,30,128,30,3).sum(axis=(1,3),dtype=np.uint32)
    return ((result+450)//900).astype(np.uint8)


def fractions(image):
    return dict(shadow=float(np.count_nonzero(image<=16)/image.size),
                highlight=float(np.count_nonzero(image>=250)/image.size))


def verify_display(job):
    ff,probe=job['ffmpeg'],job['ffprobe']
    folder=Path(job['folder'])
    capture=json.loads((folder/'master.json').read_bytes())
    receipt=json.loads((folder/'display/review.json').read_bytes())
    plan=json.loads((ROOT/'results/uhd-review/display-plan.json').read_bytes())['checks']
    demand(receipt['schema']=='loadwise-uhd-display/1' and receipt['run_id']==capture['run_id'] and
           receipt['native_master_sha256']==digest(folder/'master.json') and receipt['dimensions']==[3840,2160]
           and receipt['generator_sha256_lf']==normalized_source(ROOT/'isaac_bridge/grade_review_master.py'),
           'Unexpected display recipe or source manifest')
    movie=asset(folder,receipt['movie'])
    media=probe_media(probe,movie)['streams']
    count=len(capture['sequence'])
    fps=capture['fps']
    demand(len(media)==1 and (media[0]['codec_name'],media[0]['width'],media[0]['height'],media[0]['pix_fmt'])
           ==('h264',3840,2160,'yuv420p') and int(media[0]['nb_frames'])==count
           and media[0]['r_frame_rate']==f'{fps}/1','Wrong display-film stream')
    stamps=json.loads(subprocess.check_output([probe,'-v','error','-select_streams','v:0','-show_packets',
        '-show_entries','packet=pts_time,duration_time','-of','json',str(movie)]))['packets']
    pts=sorted((float(p['pts_time']),float(p['duration_time'])) for p in stamps)
    demand(len(pts)==count and all(abs(t-i/fps)<1e-5 and abs(dt-1/fps)<1e-5 for i,(t,dt) in enumerate(pts)),
           'Display playback clock differs from the recorded timebase')
    delivery=np.frombuffer(thumbnails(ff,movie=movie),np.uint8).reshape(count,72,128,3)
    lookup=filmic_lut()
    demand(len(receipt['sequence'])==count and receipt['lookup_u8_65536_sha256']==hashlib.sha256(lookup).hexdigest(),
           'Display curve or graded sequence changed')
    asset(folder,receipt['comparison'])
    inspect_sheet(ff,folder,receipt['comparison'],receipt['matched_still'],capture['profile'])

    def grade(index_spec):
        index,spec=index_spec
        path=Path(spec['path'])
        demand(path.stat().st_size==spec['bytes'] and digest(path)==spec['sha256'],'HDR identity differs')
        pixels=np.empty((2160,3840,3),dtype=np.uint8)
        numeric=samples(path.read_bytes(),3840,2160,image=pixels,lookup=lookup)
        demand(numeric[:2]==(spec['min_rgb'],spec['max_rgb']),'Decoded display-input range differs')
        thumb=small(pixels)
        if index>=2:
            sample=receipt['sequence'][index-2]
            origin=capture['sequence'][index-2]
            demand(sample['source_tick']==spec['source_tick'] and sample['sim_time_s']==origin['sim_time_s']
                   and sample['source_exr_sha256']==spec['sha256'] and
                   hashlib.sha256(np.ascontiguousarray(pixels[:,:,::-1])).hexdigest()==sample['graded_bgr24_sha256'],
                   'Graded raster or time does not match the original EXR')
            err=float(np.abs(thumb.astype(np.int16)-delivery[index-2]).mean())
            demand(err<=8.,f'Graded delivery differs from independent HDR transform at frame {index-2}: {err}')
            return numeric,err,None
        label=('hero','matched_still')[index]
        still=asset(folder,receipt[label])
        demand(receipt[label]['source_tick']==spec['source_tick'] and receipt[label]['source_exr_sha256']==spec['sha256']
               and receipt[label]['sim_time_s']==capture[label]['sim_time_s'],'Display still input differs')
        demand(still.suffix.lower()=='.png','Display still must preserve its RGB precision')
        observed=rgb8(ff,still)
        differences=np.abs(observed.astype(np.int16)-pixels)
        # A fused multiply versus the equivalent neutral filmic polynomial can differ only at quantization.
        max_roundoff=int(differences.max())
        demand(max_roundoff<=1,'Delivered display still differs from the registered neutral filmic curve')
        native_png=member(folder,capture[label]['file'])
        before=rgb8(ff,native_png)
        raw,graded=fractions(before),fractions(observed)
        gates={'shadows_reduced':graded['shadow']<raw['shadow'],
               'highlight_fraction':graded['highlight']<=plan['max_highlight_fraction'],
               'additional_highlight_fraction':graded['highlight']-raw['highlight']<=plan['max_highlight_fraction_added']}
        result=dict(file=receipt[label]['file'],sha256=receipt[label]['sha256'],source_tick=spec['source_tick'],
                    raw_tails=raw,display_tails=graded,max_rounding_difference=max_roundoff,
                    differing_components=int(np.count_nonzero(differences)),gates=gates)
        reference=None
        if capture['profile']=='high':
            prior_dir=folder.parent/'cargo'
            prior=json.loads((prior_dir/'master.json').read_bytes())
            demand(prior['run_id']==capture['run_id'] and prior[label]['source_tick']==spec['source_tick'],
                   'Native UHD reference is from a different physical pose')
            reference=asset(prior_dir,prior[label])
        elif label=='matched_still':
            records=ROOT/'results/lift-height-review'
            prior=json.loads((records/'media.json').read_bytes())['clips']['platform-low']
            demand(prior['source_run']==capture['run_id'] and prior['poster_sim_time_s']==capture[label]['sim_time_s'],
                   'Low reference camera and optical sample differ')
            reference=asset(records,{'file':prior['poster'],'sha256':prior['poster_sha256']})
        if reference:
            ref=np.frombuffer(thumbnails(ff,movie=reference),np.uint8).reshape(72,128,3).astype(float)
            before_thumb=small(before).astype(float)
            raw_error=float(np.abs(before_thumb-ref).mean())
            after_error=float(np.abs(thumb.astype(float)-ref).mean())
            color=thumb.mean(axis=(0,1))
            base=ref.mean(axis=(0,1))
            chroma=float(np.max(np.abs(color/color.sum()-base/base.sum())))
            high=capture['profile']=='high'
            ceiling=plan['max_high_native_rgb_mae'] if high else plan['max_low_archived_hd_rgb_mae']
            gates.update(reference_rgb_mae=after_error<=ceiling,normalized_color_error=chroma<=plan['max_reference_chromaticity_channel_error'])
            if high:
                gates['closer_than_ungraded']=after_error<raw_error
            result.update(reference_file=reference.name,reference_sha256=digest(reference),reference_kind=
                          'native UHD no-HdrColor' if high else 'archived HD low camera',raw_mae_vs_reference=raw_error,
                          display_mae_vs_reference=after_error,chromaticity_max_channel_error=chroma)
        return numeric,None,result

    with ThreadPoolExecutor(max_workers=2) as workers:
        results=list(workers.map(grade,enumerate(job['files'])))
    errors=[r[1] for r in results[2:]]
    stills={k:r[2] for k,r in zip(('hero','matched_still'),results)}
    return [r[0] for r in results],dict(schema='loadwise-independent-display/1',movie_sha256=digest(movie),
              compared_frames=len(errors),presentation_timestamps=len(pts),max_mean_rgb_error_8bit=max(errors),
              mean_rgb_error_8bit=sum(errors)/len(errors),stills=stills,
              registered_visual_gates_pass=all(all(still['gates'].values()) for still in stills.values()))
