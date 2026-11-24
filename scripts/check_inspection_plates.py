"""Independently reassemble and compare both optional 8K mechanical inspection photographs."""
import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.check_review_master import asset, check, digest, member, normalized_source, probe_media, tools_for
from isaac_bridge.studio_atlas import presentation_hash


def pixels(ff,probe,path,width,height,codec):
    streams=probe_media(probe,path)['streams']
    check(len(streams)==1 and (streams[0]['codec_name'],streams[0]['width'],streams[0]['height'])==(codec,width,height),
          'Incorrect inspection asset dimensions or codec: '+path.name)
    data=subprocess.check_output([ff,'-v','error','-xerror','-i',str(path),'-frames:v','1','-f','rawvideo',
                                   '-pix_fmt','rgb24','-threads','1','pipe:1'])
    check(len(data)==width*height*3,'Incomplete decoded image: '+path.name)
    return np.frombuffer(data,np.uint8).reshape(height,width,3)


def box(image):
    # Box-filter using bin edges projected back onto pixel centers. This works for
    # both narrow overlap strips (nearest sampling when magnified) and complete frames.
    def resize_axis(data,size,axis):
        data=np.moveaxis(data,axis,0)
        scale=len(data)/size
        if scale<1:
            centers=((np.arange(size)+.5)*scale).astype(int)
            return np.moveaxis(data[centers],0,axis)
        bins=[]
        for i in range(size):
            lo=max(0,math.ceil(i*scale-.5))
            hi=min(len(data),math.ceil((i+1)*scale-.5))
            bins.append(data[lo:max(lo+1,hi)].mean(axis=0,dtype=np.float32))
        return np.moveaxis(np.stack(bins),0,axis)
    return resize_axis(resize_axis(image,192,1),108,0)


def source_identity(subject,src):
    if subject=='cargo':
        base=ROOT/'results/platform-lift/qnx-high'
        mission=json.loads((base/'mission.json').read_bytes())
        native=json.loads((base/'native-session/native.json').read_bytes())
        with gzip.open(base/'poses.json.gz','rt') as stream:
            journal=json.load(stream)
        frame=journal['frames'][426]
        check(mission['run']==native['run_id']==journal['run_id']==src['run'] and frame['tick']==src['tick']==426
              and src['time_sim_s']==frame['time_s']==mission['turn']['time_s']
              and native['guest_identity']['system']=='QNX' and native['status']=='passed'
              and src['native_sha256']==digest(base/'native-session/native.json')
              and native['physical_artifact_sha256']['poses.json.gz']==src['pose_sha256']==digest(base/'poses.json.gz'),
              'Cargo UHD inspection pose does not identify the native turn')
        return {'tick':426,'native_sha256':src['native_sha256'],'pose_sha256':src['pose_sha256']}
    hd=json.loads((ROOT/'results/vehicle-atlas/atlas.json').read_bytes())['shots'][26]
    directory=ROOT/'results'/hd['directory']
    native_path=directory.parent/'native.json'
    native=json.loads(native_path.read_bytes())
    check(src['run']==hd['run']==native['session_id'] and native['guest_identity']['system']=='QNX'
          and src['native_sha256']==digest(native_path)
          and src['frame']==hd['frame'] and src['time_sim_s']==hd['time_sim_s']==6.0 and src['inputs']==hd['inputs']
          and all(digest(member(directory,p))==v==native['artifact_sha256']['motion/'+p] for p,v in src['inputs'].items()),
          'Scout 8K source differs from the measured native gripper run')
    if src['evaluated_sha256']!=hd['evaluated_frame_sha256']:
        evaluated=ROOT/'build/final-studio-frames/26.json'
        check(digest(evaluated)==src['evaluated_sha256'] and presentation_hash(json.loads(evaluated.read_bytes()))==hd['presentation_sha256'],
              'Scout mechanical geometry or camera changed')
    with gzip.open(directory/'frames.ndjson.gz','rt') as stream:
        frame=next(row for line in stream if (row:=json.loads(line))['time_s']==6.)
    anchor=hd['physical']['anchor']
    check(frame['session_id']==src['run'] and frame['poses'][frame['links'].index(anchor)]==hd['physical']['anchor_pose_m_xyzw'],
          'Scout 8K camera selection points at another pose')
    return {'frame':hd['frame'],'source_seq':frame['seq'],'native_sha256':digest(native_path),'evaluated_sha256':src['evaluated_sha256']}


def verify(folder,subject,ff,probe):
    receipt=json.loads((folder/'plate.json').read_bytes())
    check(receipt['schema']=='loadwise-inspection-plate/1' and receipt['mode']=='RECORDED REPLAY' and
          receipt['dimensions']==[7680,4320] and receipt['sensor_size']==[3936,2256] and
          receipt['guard_px']==48 and receipt['render_mode']=='PathTracing' and receipt['samples_setting']==128
          and receipt['script_sha256_lf']==normalized_source(ROOT/'isaac_bridge/inspection_plates.py'),
          'Unknown inspection camera format')
    identity=source_identity(subject,receipt['source'])
    hall=receipt['stockroom_finish']
    check(hall['schema']=='loadwise-stockroom-finish/1' and len(hall['texture_sha256'])==32 and
          hall['rounded_prototypes']==20 and hall['wood_and_carton_instances']==2344 and hall['printed_stock_labels']==238 and
          all(digest(member(folder/'stockroom',name))==expected for name,expected in hall['texture_sha256'].items()),
          'The 8K stockroom finish or generated texture files differ from the capture record')
    tiles={}
    for tile in receipt['tiles']:
        key=(tile['row'],tile['column'])
        check(key not in tiles,'Duplicate 8K camera tile')
        tiles[key]=pixels(ff,probe,asset(folder,tile),3936,2256,'png')
    check(set(tiles)=={(0,0),(0,1),(1,0),(1,1)},'Missing optical quadrant')
    photo=asset(folder,receipt['photo'])
    rendered=pixels(ff,probe,photo,7680,4320,'mjpeg')
    joined=np.empty_like(rendered)
    for (row,col),tile in tiles.items():
        joined[row*2160:(row+1)*2160,col*3840:(col+1)*3840]=tile[48:-48,48:-48]
    absolute=0
    for row in range(0,4320,64):
        absolute+=int(np.abs(joined[row:row+64].astype(np.int16)-rendered[row:row+64]).sum())
    compression_mae=absolute/joined.size
    overlaps=[]
    for index in (0,1):
        pairs=[(tiles[index,0][24:-24,-72:-24],tiles[index,1][24:-24,24:72]),
               (tiles[0,index][-72:-24,24:-24],tiles[1,index][24:72,24:-24])]
        overlaps.extend(float(np.abs(box(a)-box(b)).mean()) for a,b in pairs)
    reference=pixels(ff,probe,asset(folder,receipt['composition']),3936,2214,'png')
    composed=float(np.abs(box(reference)-box(joined)).mean())
    quantity=joined[::8,::8]
    spread=float(quantity.std())
    gradient=float(np.abs(np.diff(quantity.astype(np.int16),axis=1)).mean())
    check(compression_mae<=3 and max(overlaps)<=12 and composed<=12 and spread>12
          and 14<quantity.mean()<235 and gradient>0,'8K composition, overlaps, encoder or image variation failed')
    return dict(subject=subject,file=receipt['photo']['file'],sha256=digest(photo),run=receipt['source']['run'],
                time_sim_s=receipt['source']['time_sim_s'],source=identity,dimensions=receipt['dimensions'],
                retained_tiles=len(tiles),verified_stockroom_textures=len(hall['texture_sha256']),
                checked_rgb_components=int(joined.size),jpeg_mae=compression_mae,
                optical_overlap_mae=overlaps,whole_camera_mae=composed,sampled_rgb_std=spread,sampled_horizontal_gradient=gradient)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,default=ROOT/'build/master-4k')
    parser.add_argument('--ffmpeg',type=Path)
    parser.add_argument('--subject',choices=('cargo','scout'),help='Verify one completed inspection plate')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    report={'schema':'loadwise-independent-inspection-plates/1','plates':[]}
    for subject in ([args.subject] if args.subject else ('cargo','scout')):
        report['plates'].append(verify(args.workspace/('inspection-'+subject),subject,*tools_for(args.ffmpeg)))
    text=json.dumps(report,indent=2,allow_nan=False)+'\n'
    if args.output:
        args.output.write_text(text,encoding='utf8')
    print(text)
