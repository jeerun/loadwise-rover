"""Read the optional masters' single-part three-channel HALF/ZIP OpenEXR files.

The input is deliberately restricted to the format written by the capture recipe.
Format references: https://openexr.com/en/latest/OpenEXRFileLayout.html and
https://github.com/AcademySoftwareFoundation/openexr/blob/main/src/lib/OpenEXR/ImfZip.cpp
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import zlib


def demand(valid, label):
    if not valid:
        raise ValueError(label)


def exr_header(raw, width, height):
    demand(raw[:8]==struct.pack('<II',20000630,2),'Expected a single-part OpenEXR v2 scanline image')
    pos=8
    attrs={}
    while raw[pos]!=0:
        name_end=raw.index(b'\0',pos,pos+256)
        name=raw[pos:name_end]
        type_end=raw.index(b'\0',name_end+1,name_end+257)
        kind=raw[name_end+1:type_end]
        size=struct.unpack_from('<I',raw,type_end+1)[0]
        pos=type_end+5
        demand(name not in attrs and pos+size<=len(raw),'Malformed OpenEXR attribute')
        attrs[name]=(kind,raw[pos:pos+size])
        pos+=size
    box=(b'box2i',struct.pack('<4i',0,0,width-1,height-1))
    demand(attrs[b'compression']==(b'compression',b'\x03') and attrs[b'dataWindow']==attrs[b'displayWindow']==box,
           'Expected native-sized OpenEXR ZIP and matching data/display windows')
    channel_type,channels=attrs[b'channels']
    colors=[]
    c=0
    while channels[c]:
        end=channels.index(b'\0',c)
        name=channels[c:end]
        pixel_type,_,x,y=struct.unpack_from('<iB3xii',channels,end+1)
        demand(pixel_type==1 and x==y==1,'Expected full-resolution HALF channels')
        colors.append(name)
        c=end+17
    demand(channel_type==b'chlist' and colors==[b'B',b'G',b'R'] and c==len(channels)-1,
           'Expected exactly RGB color channels')
    chunks=math.ceil(height/16)
    offsets=struct.unpack_from(f'<{chunks}Q',raw,pos+1)
    demand(len(set(offsets))==chunks and min(offsets)==pos+1+8*chunks,'Invalid scanline offset table')
    return offsets


def blocks(raw, width, height):
    import numpy as np

    offsets=exr_header(raw,width,height)
    ranges=[]
    for index, offset in enumerate(offsets):
        row,packed=struct.unpack_from('<iI',raw,offset)
        size=min(16,height-index*16)*width*6
        demand(row==index*16 and 0<packed<=size and offset+8+packed<=len(raw),'Invalid ZIP scanline block')
        payload=memoryview(raw)[offset+8:offset+8+packed]
        if packed==size:
            decoded=np.frombuffer(payload,dtype='<f2')
        else:
            inflater=zlib.decompressobj()
            unpacked=inflater.decompress(payload,size+1)
            demand(len(unpacked)==size and inflater.eof and not inflater.unused_data,'Incorrect EXR decompressed length')
            # Undo ZIP's modulo-256 first differences. Even and odd bytes were stored separately.
            reordered=np.cumsum(np.frombuffer(unpacked,dtype=np.uint8),dtype=np.uint8)
            reordered[1::2]^=128
            unshuffled=np.empty(size,dtype=np.uint8)
            unshuffled[::2]=reordered[:size//2]
            unshuffled[1::2]=reordered[size//2:]
            decoded=unshuffled.view('<f2')
        ranges.append((offset,offset+packed+8))
        # A scanline stores its B, G and R plane in channel-name order.
        yield row,decoded.reshape(-1,3,width)[:,::-1,:].transpose(0,2,1)
    ordered=sorted(ranges)
    demand(ordered[-1][1]==len(raw) and all(a[1]==b[0] for a,b in zip(ordered,ordered[1:])),
           'Overlapping, missing or trailing OpenEXR bytes')


def samples(raw, width, height, *, image=None, lookup=None):
    import numpy as np

    low,high=math.inf,-math.inf
    above=0
    for row,block in blocks(raw,width,height):
        values=block.astype(np.float32)
        a,b=float(values.min()),float(values.max())
        demand(math.isfinite(a) and math.isfinite(b),'Nonfinite renderer AOV value')
        low,high=min(low,a),max(high,b)
        above+=int(np.count_nonzero(values>1))
        if image is not None:
            image[row:row+len(block)]=lookup[block.view('<u2')]
    return low,high,above


def verify_file(spec):
    raw=Path(spec['path']).read_bytes()
    demand(len(raw)==spec['bytes'] and hashlib.sha256(raw).hexdigest()==spec['sha256'],'OpenEXR identity changed')
    low,high,above=samples(raw,3840,2160)
    demand(low==spec['min_rgb'] and high==spec['max_rgb'],'Decoded HDR extrema differ from renderer readback')
    return low,high,above


def main():
    import numpy

    job=json.load(sys.stdin)
    if isinstance(job,dict):
        # The float and display audits share a single complete EXR decoding pass.
        from check_master_display import verify_display
        result,display=verify_display(job)
        files=job['files']
    else:
        files=job
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(verify_file,files))
        display=None
    above=sum(row[2] for row in result)
    demand(above>0,'No HDR color component exceeds 1.0 across this capture')
    print(json.dumps(dict(file_count=len(files),numeric_sample_count=len(files)*3840*2160*3,
              finite_samples_above_one=above,frames_with_values_above_one=sum(r[2]>0 for r in result),
              decoded_min=min(row[0] for row in result),decoded_max=max(row[1] for row in result),
              decoder='Independent ZIP and binary16 numeric readback',numpy=numpy.__version__,display=display)))


if __name__=='__main__':
    main()
