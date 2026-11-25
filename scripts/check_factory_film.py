"""Verify the release film and optionally inspect decoded picture and narration by chapter."""
import argparse
import array
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
RECEIPT=ROOT/"results/endurance-film/receipt.json"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def seconds(t):
    h,m,s,ms=map(int,re.split("[:,]",t))
    return h*3600+m*60+s+ms/1000


def check(ffmpeg=None,out=None):
    cut=json.loads(RECEIPT.read_bytes())
    movie=ROOT/"submission/Factory-Transfer.mp4"
    subs=movie.with_suffix(".srt")
    hashes={movie:cut["movie_sha256"],subs:cut["captions_sha256"]}
    for f,h in cut["source_files_sha256"].items():
        hashes[ROOT/f]=h
    if any(digest(p)!=h for p,h in hashes.items()):
        raise ValueError("Film or source differs: "+", ".join(p.name for p,h in hashes.items() if digest(p)!=h))
    script=ROOT/"scripts/capture_endurance_film.py"
    if hashlib.sha256(script.read_bytes().replace(b"\r\n",b"\n")).hexdigest()!=cut["recipe_sha256_lf"]:
        raise ValueError("Capture recipe differs")
    cues=subs.read_text(encoding="utf8").strip().split("\n\n")
    prev=0.
    for number,cue in enumerate(cues,1):
        index,stamp,content=cue.split("\n",2)
        start,end=map(seconds,stamp.split(" --> "))
        if not (int(index)==number and prev<=start<end<=cut["duration_s"] and content.strip()):
            raise ValueError("Invalid English caption clock")
        prev=end
    if cut["mode"]!="RECORDED REPLAY" or not 0<cut["duration_s"]<180:
        raise ValueError("Wrong mode or running time")
    result=dict(schema="loadwise-factory-film-check/1",movie_sha256=hashes[movie],
                source_files=len(cut["source_files_sha256"]),captions=len(cues),duration_s=cut["duration_s"])
    if ffmpeg:
        from PIL import Image,ImageDraw
        out.mkdir(parents=True,exist_ok=True)
        sheet=Image.new("RGB",(400*3,251*math.ceil(len(cut["chapters"])/3)),(25,34,37))
        draw=ImageDraw.Draw(sheet)
        observations=[]
        for i,chapter in enumerate(cut["chapters"]):
            offset=chapter["start_s"]+chapter["seconds"]*.48
            args=[str(ffmpeg),"-v","error","-ss",str(offset),"-i",str(movie)]
            frame=subprocess.check_output([*args,"-frames:v","1","-vf","scale=400:225","-f","rawvideo","-pix_fmt","rgb24","-"])
            picture=Image.frombytes("RGB",(400,225),frame)
            col,row=i%3,i//3
            sheet.paste(picture,(col*400,row*251))
            draw.text((col*400+6,row*251+228),f"{offset:05.2f}s  {chapter['title']}",fill="white")
            audio=subprocess.check_output([str(ffmpeg),"-v","error","-ss",str(chapter["start_s"]),"-i",str(movie),
                                            "-t",str(chapter["seconds"]),"-vn","-ac","1","-ar","8000","-f","s16le","-"])
            pcm=array.array("h",audio)
            rms=math.sqrt(sum(v*v for v in pcm)/len(pcm))
            if max(picture.convert("L").getextrema())<80 or rms<80:
                raise ValueError("Missing picture or narration in "+chapter["key"])
            observations.append(dict(chapter=chapter["key"],sample_s=round(offset,3),
                                     audio_rms_dbfs=round(20*math.log10(rms/32768),2)))
        sheet.save(out/"contact-sheet.jpg",quality=92)
        result["chapters"]=observations
        result["contact_sheet_sha256"]=digest(out/"contact-sheet.jpg")
        (out/"decoded.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg",type=Path)
    parser.add_argument("--out",type=Path,default=ROOT/"build/factory-transfer-review")
    args=parser.parse_args()
    print(json.dumps(check(args.ffmpeg,args.out)))
