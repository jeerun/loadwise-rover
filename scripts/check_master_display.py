"""Compare UHD viewing media to a neutral filmic mapping of the native half-float source."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zlib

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


def cache_root(workspace):
    # A different decoder/curve implementation or comparison raster invalidates earlier results.
    recipe=hashlib.sha256((normalized_source(Path(__file__))+
           normalized_source(ROOT/'scripts/check_master_hdr.py')+np.__version__).encode()).hexdigest()
    root=workspace/'.verification-cache'/recipe
    root.mkdir(parents=True,exist_ok=True)
    return root


def decode_frame(spec,lookup):
    path=Path(spec['path'])
    raw=path.read_bytes()
    demand(len(raw)==spec['bytes'] and hashlib.sha256(raw).hexdigest()==spec['sha256'],'HDR identity differs')
    rgb=np.empty((2160,3840,3),np.uint8)
    numeric=samples(raw,3840,2160,image=rgb,lookup=lookup)
    demand(numeric[:2]==(spec['min_rgb'],spec['max_rgb']),'Decoded display-input range differs')
    return numeric,rgb


def frame_witness(spec,lookup,cache):
    path=Path(spec['path'])
    entry=cache/(spec['sha256']+'.z') if cache else None
    if entry and entry.is_file():
        demand(path.stat().st_size==spec['bytes'] and digest(path)==spec['sha256'],'Changed cached OpenEXR')
        try:
            record,data=zlib.decompress(entry.read_bytes()).split(b'\n',1)
            record=json.loads(record)
            if (record['source']==spec['sha256'] and record['range'][:2]==[spec['min_rgb'],spec['max_rgb']]
                    and len(data)==72*128*3 and hashlib.sha256(data).hexdigest()==record['thumbnail_sha256']):
                return tuple(record['range']),record['bgr_sha256'],np.frombuffer(data,np.uint8).reshape(72,128,3),True
        except (KeyError,ValueError,zlib.error):
            pass
    numeric,rgb=decode_frame(spec,lookup)
    thumb=small(rgb)
    bgr=hashlib.sha256(np.ascontiguousarray(rgb[:,:,::-1])).hexdigest()
    if entry:
        raw=thumb.tobytes()
        metadata=dict(source=spec['sha256'],range=numeric,bgr_sha256=bgr,thumbnail_sha256=hashlib.sha256(raw).hexdigest())
        temp=entry.with_suffix('.'+str(os.getpid())+'.tmp')
        temp.write_bytes(zlib.compress(json.dumps(metadata,separators=(',',':')).encode()+b'\n'+raw,1))
        os.replace(temp,entry)
    return numeric,bgr,thumb,False


def prime(take):
    ledger=take/'capture-frames.jsonl'
    # A writer may still be appending the last line. Only newline-terminated transactions are complete.
    complete=ledger.read_bytes().rsplit(b'\n',1)[0].splitlines()
    entries=[json.loads(line)['hdr'] for line in complete]
    lookup,cache=filmic_lut(),cache_root(take.parent)
    def read(spec):
        return frame_witness({**spec,'path':member(take,spec['file'])},lookup,cache)[3]
    with ThreadPoolExecutor(max_workers=2) as pool:
        flags=list(pool.map(read,entries))
    print(f'{take.name}: validated {len(flags)} complete float frames ({sum(flags)} reused, {len(flags)-sum(flags)} newly decoded)')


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
    cache=cache_root(folder.parent) if job.get('use_cache',True) else None
    demand(len(receipt['sequence'])==count and receipt['lookup_u8_65536_sha256']==hashlib.sha256(lookup).hexdigest(),
           'Display curve or graded sequence changed')
    asset(folder,receipt['comparison'])
    inspect_sheet(ff,folder,receipt['comparison'],receipt['matched_still'],capture['profile'])

    def grade(index_spec):
        index,spec=index_spec
        if index>=2:
            numeric,bgr,thumb,reused=frame_witness(spec,lookup,cache)
            sample=receipt['sequence'][index-2]
            origin=capture['sequence'][index-2]
            demand(sample['source_tick']==spec['source_tick'] and sample['sim_time_s']==origin['sim_time_s']
                   and sample['source_exr_sha256']==spec['sha256'] and
                   bgr==sample['graded_bgr24_sha256'],
                   'Graded raster or time does not match the original EXR')
            err=float(np.abs(thumb.astype(np.int16)-delivery[index-2]).mean())
            demand(err<=8.,f'Graded delivery differs from independent HDR transform at frame {index-2}: {err}')
            return numeric,err,None,reused
        numeric,pixels=decode_frame(spec,lookup)
        thumb=small(pixels)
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
        references=[]
        if capture['profile']=='high':
            prior_dir=folder.parent/'cargo'
            prior=json.loads((prior_dir/'master.json').read_bytes())
            demand(prior['run_id']==capture['run_id'] and prior[label]['source_tick']==spec['source_tick'],
                   'Native UHD reference is from a different physical pose')
            references=[('native UHD no-HdrColor',asset(prior_dir,prior[label]))]
        elif label=='matched_still':
            records=ROOT/'results/lift-height-review'
            prior=json.loads((records/'media.json').read_bytes())['clips']['platform-low']
            demand(prior['source_run']==capture['run_id'] and prior['poster_sim_time_s']==capture[label]['sim_time_s'],
                   'Low reference camera and optical sample differ')
            references=[('archived HD low camera',asset(records,{'file':prior['poster'],'sha256':prior['poster_sha256']}))]
            direct=capture['direct_reference']
            demand(direct['source_tick']==spec['source_tick'] and direct['sim_time_s']==capture[label]['sim_time_s']
                   and direct['attached_color_aovs']==['LdrColor'] and direct['samples_setting']==192
                   and 'hdr' not in direct,'Low independent LDR-only gate did not use the matched pose')
            references.append(('native UHD low holdout',asset(folder,direct)))
        result['references']=[]
        for kind,reference in references:
            ref=np.frombuffer(thumbnails(ff,movie=reference),np.uint8).reshape(72,128,3).astype(float)
            before_thumb=small(before).astype(float)
            raw_error=float(np.abs(before_thumb-ref).mean())
            after_error=float(np.abs(thumb.astype(float)-ref).mean())
            color=thumb.mean(axis=(0,1))
            base=ref.mean(axis=(0,1))
            chroma=float(np.max(np.abs(color/color.sum()-base/base.sum())))
            native=kind!='archived HD low camera'
            ceiling=plan['max_high_native_rgb_mae'] if native else plan['max_low_archived_hd_rgb_mae']
            gates[kind+' RGB MAE']=after_error<=ceiling
            gates[kind+' chromaticity']=chroma<=plan['max_reference_chromaticity_channel_error']
            if native:
                gates[kind+' closer than ungraded']=after_error<raw_error
            result['references'].append(dict(reference_file=reference.name,reference_sha256=digest(reference),
                reference_kind=kind,raw_mae_vs_reference=raw_error,display_mae_vs_reference=after_error,
                chromaticity_max_channel_error=chroma))
        return numeric,None,result,False

    with ThreadPoolExecutor(max_workers=2) as workers:
        results=list(workers.map(grade,enumerate(job['files'])))
    errors=[r[1] for r in results[2:]]
    stills={k:r[2] for k,r in zip(('hero','matched_still'),results)}
    return [r[0] for r in results],dict(schema='loadwise-independent-display/1',movie_sha256=digest(movie),
              compared_frames=len(errors),presentation_timestamps=len(pts),cached_float_rechecks=sum(r[3] for r in results),
              max_mean_rgb_error_8bit=max(errors),
              mean_rgb_error_8bit=sum(errors)/len(errors),stills=stills,
              registered_visual_gates_pass=all(all(still['gates'].values()) for still in stills.values()))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Check complete EXR ledger entries and cache native display witnesses.')
    parser.add_argument('--prime',required=True,type=Path,metavar='TAKE')
    prime(parser.parse_args().prime.resolve())
