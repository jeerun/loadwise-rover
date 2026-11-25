"""Bake periodic metric surface finishes without external assets or dependencies."""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import zlib


ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"assets/factory-optics/rover-finish-v1"
SIZE=512
BINDINGS={
    "powder":("ceramic","graphite","inlay","ivory","pivot0","pivot1","pivot2","service"),
    "rubber":("charcoal","shoe","pivot3","pivot5"),
    "brushed":("brass","iron","rim","silver","pivot4","pivot6"),
}


def noise(rng,cols,rows):
    """Sample a periodic, C1-continuous normalized height field."""
    table=[[rng.random()*2-1 for _ in range(cols)] for _ in range(rows)]
    def points(count):
        out=[]
        for i in range(SIZE):
            at=i*count/SIZE
            base=int(at)
            t=at-base
            out.append((base,(base+1)%count,t*t*(3-2*t)))
        return out
    xs=points(cols)
    field=array("d")
    for y,y1,v in points(rows):
        a,b=table[y],table[y1]
        for x,x1,u in xs:
            top=a[x]+(a[x1]-a[x])*u
            bot=b[x]+(b[x1]-b[x])*u
            field.append(top+(bot-top)*v)
    return field


def image_data(kind,tile,seed):
    rng=random.Random(seed)
    if kind=="powder":
        fields=[(noise(rng,45,45),22.),(noise(rng,124,124),12.),(noise(rng,256,256),4.)]
        base,variation=.435,.075
    elif kind=="rubber":
        fields=[(noise(rng,33,33),54.),(noise(rng,92,92),30.),(noise(rng,256,256),12.)]
        base,variation=.750,.083
    else:
        # The same abrasive pass leaves long V-direction scores; slow
        # cross-grain modulation breaks up perfectly straight ruled lines.
        fields=[(noise(rng,232,8),7.),(noise(rng,125,5),4.),(noise(rng,60,12),3.)]
        base,variation=.325,.105
    height=array("d",(sum(f[i]*amplitude for f,amplitude in fields) for i in range(SIZE*SIZE)))
    rough=bytes(round(255*(base+variation*(.7*fields[0][0][i]+.3*fields[2][0][i]))) for i in range(SIZE*SIZE))
    # Input heights are micrometres. PNG rows increase down; tangent V
    # increases up. Encode OpenGL tangent-space normals as linear data.
    slope=SIZE/(2*tile*1.e6)
    normal=bytearray()
    for y in range(SIZE):
        row=y*SIZE
        previous=(y-1)%SIZE*SIZE
        following=(y+1)%SIZE*SIZE
        for x in range(SIZE):
            nx=(height[row+(x-1)%SIZE]-height[row+(x+1)%SIZE])*slope
            ny=(height[following+x]-height[previous+x])*slope
            n=math.sqrt(1+nx*nx+ny*ny)
            normal.extend(round(127.5*(v/n+1)) for v in (nx,ny,1))
    return rough,bytes(normal)


def png_bytes(pixels,channels):
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))
    scan=SIZE*channels
    data=b"".join(b"\x00"+pixels[p:p+scan] for p in range(0,len(pixels),scan))
    header=struct.pack(">IIBBBBB",SIZE,SIZE,8,0 if channels==1 else 2,0,0,0)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(data,9))+chunk(b"IEND",b"")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(check):
    if not check:OUT.mkdir(parents=True,exist_ok=True)
    prior=json.loads((OUT/"materials.json").read_bytes()) if check else {}
    spec=dict(schema="loadwise-scout-surface-finishes/1",dimensions=[SIZE,SIZE],units="m",
              license="MIT",recipe="operator_ui/bake_scout_finishes.py",
              recipe_sha256_lf=sha(Path(__file__).read_bytes().replace(b"\r\n",b"\n")),
              normal_space="Linear OpenGL tangent space (+Y). Strength 1.0.",roughness_space="Absolute linear perceptual roughness.",
              bindings={k:kind for kind,names in BINDINGS.items() for k in names},finishes={})
    for kind,tile,seed in (("powder",.096,801),("rubber",.080,802),("brushed",.096,803)):
        report=spec["finishes"][kind]=dict(tile_m=tile)
        for role,ch,pixels in zip(("roughness","normal"),(1,3),image_data(kind,tile,seed)):
            name=kind+"-"+role+".png"
            path=OUT/name
            if check:
                # DEFLATE versions may produce different valid bytes. Check
                # the frozen PNG and compare its uncompressed original texels.
                data=path.read_bytes()
                old=prior["finishes"][kind][role]
                assert sha(data)==old["sha256"] and old["pixels_sha256"]==sha(pixels),name
                assert data[:8]==b"\x89PNG\r\n\x1a\n"
                at=8;stream=bytearray()
                while at<len(data):
                    size=struct.unpack_from(">I",data,at)[0];tag=data[at+4:at+8]
                    payload=data[at+8:at+8+size];at+=12+size
                    if tag==b"IDAT":stream.extend(payload)
                stride=SIZE*ch
                assert zlib.decompress(stream)==b"".join(b"\0"+pixels[i:i+stride] for i in range(0,len(pixels),stride))
            else:
                data=png_bytes(pixels,ch);path.write_bytes(data)
            report[role]=dict(file=name,sha256=sha(data),pixels_sha256=sha(pixels))
    if check:assert spec==prior,"Finish manifest differs from the source recipe"
    else:(OUT/"materials.json").write_text(json.dumps(spec,indent=2,sort_keys=True)+"\n",encoding="utf8",newline="\n")
    return spec


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    result=build(cli.parse_args().check)
    print(len(result["finishes"]),"metric finishes,",len(result["bindings"]),"registered material bindings")
