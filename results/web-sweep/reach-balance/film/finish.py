"""Assemble a judged short, or the silent clean plate, and only sign a complete decode."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import numpy as np

root=Path(sys.argv[1])
folder=root/sys.argv[2]
mode=sys.argv[3]
assert mode in {"pilot","short","silent","phone"}
dest=folder/{"pilot":"Preview.mp4","short":"LoadWise-Could-It-Tip-4K.mp4",
            "phone":"LoadWise-Could-It-Tip.mp4","silent":"LoadWise-Rack-to-Carrier-4K.mp4"}[mode]
report=folder/(mode+".json")
plate=mode=="silent"
pilot=mode=="pilot"
phone=mode=="phone"
spec=json.loads((root/"edit.json").read_bytes())
rate=spec["rate"]
frames=780 if plate else 1185 if pilot else spec["frames"]
duration=frames/rate
w,h=(1920,1080) if pilot or phone else (3840,2160)
def filehash(p):
    with p.open("rb") as f:
        return sha256(f.read()).hexdigest()

ff=os.getenv("LW_FF") or shutil.which("ffmpeg")
probe=Path(ff).with_name("ffprobe.exe" if os.name=="nt" else "ffprobe")
def ffrun(args,**kwargs):
    return subprocess.run([ff,"-nostdin","-hide_banner","-loglevel","error","-xerror","-n",*args],
                          check=True,**kwargs)
def encode():
    return ["-c:v","libx264","-pix_fmt","yuv420p","-preset","medium","-crf","17" if phone else "15",
            "-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-g","60","-threads","14","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
            "-color_range","tv"]
if plate:
    proof=json.loads((root/"film-proof.json").read_bytes())
    assert proof["mode"]=="film" and len(proof["images"])==frames
    # JPEG is full range. Match the RGB colours of the shots in a video-range master.
    paths=[]
    for n,(index,time,digest) in enumerate(proof["images"]):
        assert n==index and abs(time-61-index*4/rate)<1e-8
        source,=(root/"studio5").glob(f"film_*/{n:04}.jpg")
        assert filehash(source)==digest
        paths.append(f"file '../studio5/{source.parent.name}/{source.name}'")
    cut=folder/"plate.ffconcat"
    cut.write_text("ffconcat version 1.0\n"+"\n".join(paths)+"\n",encoding="ascii",newline="\n")
    args=["-r",str(rate),"-f","concat","-safe","0","-i",str(cut),"-an",
          "-vf","scale=in_range=full:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
          *encode(),"-metadata","title=LoadWise Rover | Rack to carrier",
          "-metadata","comment=Browser relay at 4x. Isaac RTX optical replay, no simulator steps. F-N2-L3-B5."]
else:
    mix=root/("pilotMix" if pilot else "fullMix")
    assert json.loads((mix/"mix.json").read_bytes())["frames"]==frames
    journal=json.loads((folder/"frames.json").read_bytes())
    assert journal["visuals"]==filehash(folder/"visuals.mp4") and journal["frames"]==frames
    args=["-i",str(folder/"visuals.mp4"),"-i",str(mix/"english.wav"),
          "-f","srt","-i",str(mix/"captions.srt"),"-f","ffmetadata","-i",str(mix/"chapters.txt"),
          "-map","0:v:0","-map","1:a:0","-map","2:s:0","-map_chapters","3","-map_metadata","3",
          *(["-vf","scale=1920:1080:flags=lanczos",*encode()] if phone else ["-c:v","copy"]),
          "-c:a","aac","-b:a","224k","-ar","48000","-metadata:s:a:0","language=eng",
          "-c:s","mov_text","-metadata:s:s:0","language=eng","-disposition:s:0","0"]
if not dest.exists():
    ffrun([*args,"-movflags","+faststart",str(dest)])
elif "--recheck" not in sys.argv:
    raise FileExistsError(dest)
data=json.loads(subprocess.check_output([str(probe),"-v","error","-show_streams","-show_chapters",
                         "-show_format","-of","json",str(dest)]))
streams={s["codec_type"]:s for s in data["streams"]}
v=streams["video"]
assert (v["width"],v["height"],v["pix_fmt"],v["codec_name"])==(w,h,"yuv420p","h264")
assert (v["color_space"],v["color_primaries"],v["color_transfer"])==("bt709",)*3
assert int(v["nb_frames"])==frames and abs(float(v["duration"])-duration)<.001
assert v["avg_frame_rate"]==v["r_frame_rate"]==str(rate)+"/1"
with dest.open("rb") as media:
    header=media.read(2097152)
assert 0<header.find(b"moov")<header.find(b"mdat")
qa={"schema":"loadwise-lift-media/1","file":dest.name,"sha256":filehash(dest),"bytes":dest.stat().st_size,
    "frames":frames,"rate":rate,"width":w,"height":h,"faststart":True,"seconds":float(v["duration"]),
    "video":"H.264 4:2:0 Rec.709","chapters":len(data["chapters"])}
# A linear decode of the delivered file, in presentation order. Also read QR at mobile size.
nw,nh=256,144
raw=ffrun(["-i",str(dest),"-an","-sn","-vf",f"scale={nw}:{nh}:flags=area,format=gray",
           "-f","rawvideo","pipe:1"],stdout=subprocess.PIPE).stdout
assert len(raw)==nw*nh*frames
luma=np.frombuffer(raw,dtype=np.uint8).reshape((frames,-1))
means=luma.mean(axis=1)
sigma=luma.std(axis=1)
assert np.all(means>12) and np.all(sigma>12)
qa["decode"]={"count":len(luma),"min_mean":round(float(means.min()),3),"max_mean":round(float(means.max()),3),
              "min_sigma":round(float(sigma.min()),3)}
if plate:
    assert "audio" not in streams
    qa["ordered_sha256"]=proof["ordered_sha256"]
    print("Plate pass",qa["decode"],flush=True)
else:
    from zxingcpp import read_barcodes
    assert streams["audio"]["sample_rate"]=="48000" and streams["audio"]["channels"]==2
    assert streams["audio"]["codec_name"]=="aac" and abs(float(streams["audio"]["duration"])-duration)<.025
    assert streams["subtitle"]["codec_name"]=="mov_text" and streams["subtitle"]["tags"]["language"]=="eng"
    assert qa["chapters"]==(5 if pilot else 7)
    lines=ffrun(["-i",str(dest),"-map","0:s:0","-f","srt","pipe:1"],stdout=subprocess.PIPE).stdout.decode("utf8")
    def subtitles(text):
        return [s.strip().replace("\r","") for s in text.splitlines() if s.strip() and not s.isdigit() and "-->" not in s]
    assert subtitles(lines)==subtitles((mix/"captions.srt").read_text(encoding="utf-8"))
    qa["subtitles"]=lines.count("-->")
    assert qa["subtitles"]==(11 if pilot else 16)
    qr={}
    for width in (1280,640):
        raw=ffrun(["-ss",str(duration-2),"-i",str(dest),"-vf",f"scale={width}:-2:flags=lanczos,format=gray",
                   "-frames:v","1","-f","rawvideo","pipe:1"],stdout=subprocess.PIPE).stdout
        hits=read_barcodes(np.frombuffer(raw,dtype=np.uint8).reshape((-1,width)))
        assert [h.text for h in hits]==[spec["target"]]
        qr[str(width)]=hits[0].text
    qa["qr"]=qr
    out=subprocess.run([ff,"-hide_banner","-nostdin","-i",str(dest),"-vn","-sn",
        "-af","loudnorm=I=-16:TP=-2:LRA=7:print_format=json","-f","null","-"],
        check=True,capture_output=True).stderr.decode("utf-8","replace")
    ac=json.loads(out[out.rindex("{"):out.rindex("}")+1])
    qa["audio"]={"format":"English AAC stereo 48 kHz","lufs":float(ac["input_i"]),"true_peak_dbtp":float(ac["input_tp"])}
    assert abs(qa["audio"]["lufs"]+16)<.6 and qa["audio"]["true_peak_dbtp"]<-1.0
    qa["inputs"]={"visuals":journal["visuals"],"audio":filehash(mix/"english.wav"),
                  "captions":filehash(mix/"captions.srt"),"clock":filehash(folder/"frames.json")}
    print(qa["audio"],qa["qr"],flush=True)
report.write_text(json.dumps(qa,indent=2)+"\n",encoding="utf8",newline="\n")
print("PASS",dest.name,frames,qa["bytes"],qa["sha256"],flush=True)
