"""Cut a captioned 25 fps factory teaser from registered moving trials, with original synthesized audio."""
import argparse
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import wave

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"results/endurance-review"
SUB=ROOT/"submission"
WORK=ROOT/"build/factory-trailer"
NAME="LoadWise-First-Look"
FPS=25
RATE=48000
# Source IN and editorial duration are integral display frames at 25 Hz.
SHOTS=[
    ("factory-square/ground-optics/camera.json",70,59,"Ground freight","LoadWise Rover","", "The carrier rolls into Shipping F."),
    ("passing-bay/media.json",0,76,"Passing bay","Two deliveries.","One aisle.","QNX grants the main lane to one carrier and the passing bay to the other."),
    ("factory-square/ground-optics/camera.json",406,112,"QNX  /  Crossing authority","QNX holds the carrier.","","The ground carrier holds while the crossing is occupied, then resumes travel."),
    ("factory-square/rail-film/camera.json",255,93,"QNX  /  North freight rail","Speed limited","through the bend.","QNX limits the freight shuttle through the north bend."),
    ("shipping-pick/camera.json",185,107,"Shipping F  /  Bay 1","Pick one carton.","","At bay one, both forks lift the selected carton from its adapted shelf."),
    ("handoff-conveyor/media.json",224,96,"Conveyor transfer","The belt takes over.","","In a separate trial the receiving conveyor carries the case away."),
    ("factory-square/ground-optics/camera.json",766,77,"Ground freight","Choose the next job.","","LoadWise Rover. Explore the recorded factory."),
]


def read(p):return json.loads(p.read_bytes())


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def metadata(shot):
    path,start,count,tag,*_=shot;p=BASE/path;doc=read(p);media=doc.get("movie",doc.get("film"))
    film=p.with_name(media["file"])
    if digest(film)!=media["sha256"]:raise ValueError("Unregistered moving footage: "+str(film))
    if path.startswith("factory-square/rail-film"):frames=doc["samples"]
    elif path.startswith("shipping-pick"):frames=media["source_samples"]
    else:frames=media.get("frames",media.get("sequence"))
    rate=media.get("fps",FPS)
    def sample(index):
        item=frames[math.floor(index*rate/FPS)]
        return [item["seq"],item["time_s"]] if isinstance(item,dict) else item[:2]
    return dict(label=tag,run_id=doc["run_id"],source=film.relative_to(ROOT).as_posix(),source_sha256=media["sha256"],
                receipt=p.relative_to(ROOT).as_posix(),receipt_sha256=digest(p),source_start_s=start/FPS,
                duration_frames=count,first_observation=sample(start),last_observation=sample(start+count-1))


def stamp(frames):
    ms=frames*1000//FPS
    return f"00:00:{ms//1000:02},{ms%1000:03}"


def captions():
    cursor=0;blocks=[]
    for i,s in enumerate(SHOTS,1):
        end=cursor+s[2]
        blocks.append(f"{i}\n{stamp(cursor)} --> {stamp(end)}\n{s[-1]}\n")
        cursor=end
    return "\n".join(blocks)


def score(frames,path):
    """A recorded-free 100 BPM cue: sine drum, two oscillators, shaped noise and resonant metal strikes."""
    rng=random.Random(1705);samples=array("h");tau=math.tau
    offsets=[0]
    for s in SHOTS:offsets.append(offsets[-1]+s[2]/FPS)
    duration=frames/FPS;prev=0.;shot=0;quarter=.6
    roots=[55.,55.,49.,58.27047,55.,61.7354,55.]
    for i in range(round(duration*RATE)):
        t=i/RATE
        if shot<len(SHOTS)-1 and t>=offsets[shot+1]:shot+=1
        loc=t-offsets[shot];beat=int(t/quarter);b=t%quarter;pulse=t%.30;hat=t%.15
        rand=rng.uniform(-1.,1.);hi=rand-prev*.82;prev=rand
        root=roots[shot];step=(1.,1.,1.4983,1.1892,1.,1.3348,1.1892,1.4983)[beat%8]
        env=min(1.,pulse/.014)*math.exp(-9*pulse)
        bass=.085*env*(math.sin(tau*root*step*t)+.22*math.sin(tau*2*root*step*t))
        kick=.14*math.exp(-16*b)*math.sin(tau*(39*b+2.0*(1-math.exp(-25*b))))
        taps=.030*hi*math.exp(-84*hat)*(.70 if beat%2==0 else 1.)
        chime=.042*math.exp(-5*loc)*(math.sin(tau*220*loc)+.38*math.sin(tau*522*loc))
        motor=.023*math.sin(tau*(110*t+1.3*math.sin(.7*t)))*(.55+.45*math.cos(tau*t/4.8))
        # Duck the motor at the crossing hold. The score is original editorial audio, not acoustic telemetry.
        if shot==2 and .55<loc<3.5:bass*=.38;kick*=.52;motor*=.3
        gain=min(1.,t/.035,max(0.,(duration-t)/.53))
        center=(bass+kick+motor+chime)*gain
        stereo=taps*gain;pan=.50+.24*math.sin(shot*1.9)
        samples.extend(round(32767*math.tanh(v)) for v in (center+stereo*(1-pan),center+stereo*pan))
    if sys.byteorder!="little":samples.byteswap()
    with wave.open(str(path),"wb") as out:
        out.setnchannels(2);out.setsampwidth(2);out.setframerate(RATE);out.writeframes(samples.tobytes())
    scale=32767.;return dict(rate_hz=RATE,channels=2,seed=1705,tempo_bpm=100,source="Original procedural score",
                              peak_dbfs=20*math.log10(max(map(abs,samples))/scale),
                              rms_dbfs=20*math.log10(math.sqrt(sum(v*v for v in samples)/len(samples))/scale))


def labels(index,shot,meta):
    _,_,count,tag,line,extra,_=shot;filters=[];duration=count/FPS
    # Feathered bottom scrim retains moving surface detail beneath the captions.
    for j in range(56):
        alpha=.54*((j+1)/56)**1.35
        filters.append(f"drawbox=x=0:y={632+8*j}:w=iw:h=8:color=0x101B20@{alpha:.4f}:t=fill")
    filters.append("drawbox=x=82:y=831:w=40:h=4:color=0xFBBB54:t=fill")
    def text(text_,key,x,y,size,color,font="display",delay=.04,align=None,until=None):
        s=f"shot{index}-{key}.txt";(WORK/s).write_text(text_,encoding="utf-8")
        opacity=f"min(1,max(0,(t-{delay:.2f})/0.16))"+(f"*lt(t,{until:.2f})" if until is not None else "")
        # FFmpeg receives the filter string directly, without shell interpolation.
        filters.append(f"drawtext=fontfile={font}.ttf:textfile={s}:fontsize={size}:fontcolor={color}:alpha='{opacity}':x='{align or x}':y={y}:shadowcolor=black@0.35:shadowx=1:shadowy=2")
    text(tag.upper(),"tag",137,818,25,"0xFFE1A0","mono",0.)
    if index==2:
        # The recorded QNX crossing state changes at 16.72 s and 19.72 s.
        text(line,"hold",78,867,82,"white",delay=.48,until=3.48)
        text("Crossing clear.","clear",78,867,82,"white",delay=3.48)
    elif extra:
        text(line,"one",78,850,72,"white");text(extra,"two",78,926,72,"white",delay=.26)
    else:text(line,"one",78,867,82,"white",delay=.08)
    text("RECORDED SIMULATION","record",0,959,20,"0xF6F5F0","mono",0.,align="w-text_w-76")
    text(meta["run_id"],"id",0,991,17,"0xCBD3D4","mono",0.,align="w-text_w-76")
    return filters


def ffmpeg_run(ff,args):
    return subprocess.run([str(ff),"-nostdin","-y","-hide_banner","-loglevel","error",*args],cwd=WORK,check=True)


def build(ff,fonts):
    WORK.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(fonts/"bahnschrift.ttf",WORK/"display.ttf");shutil.copyfile(fonts/"consola.ttf",WORK/"mono.ttf")
    shots=[metadata(s) for s in SHOTS];frames=sum(s[2] for s in SHOTS);parts=[]
    for i,(s,m) in enumerate(zip(SHOTS,shots)):
        film=ROOT/m["source"]; start=s[1]/FPS
        filters=["fps=25"]
        if i==3:filters+=["crop=928:522:206:198"]
        filters+=["scale=1920:1080:flags=lanczos","setsar=1","eq=contrast=1.035:saturation=1.025",*labels(i,s,m)]
        part=f"cut{i}.mp4";parts.append(part)
        ffmpeg_run(ff,["-ss",f"{start:.4f}","-i",str(film),"-frames:v",str(s[2]),"-an","-vf",",".join(filters),
                       "-filter_threads","2","-threads","3","-c:v","libx264","-preset","veryfast","-crf","17",
                       "-pix_fmt","yuv420p","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709",part])
    (WORK/"cuts.txt").write_text("".join(f"file '{p}'\n" for p in parts),encoding="ascii")
    audio=score(frames,WORK/"score.wav");target=SUB/(NAME+".mp4")
    ffmpeg_run(ff,["-f","concat","-safe","0","-i","cuts.txt","-i","score.wav","-map","0:v:0","-map","1:a:0",
                   "-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart","-t",str(frames/FPS),str(target)])
    srt=SUB/(NAME+".srt");srt.write_text(captions(),encoding="utf-8",newline="\n")
    # Decode the final mux and record its actual codec, size and frame count.
    probe=ff.with_name("ffprobe"+ff.suffix);streams=json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames",
        "-show_entries","stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_frames,sample_rate,channels,duration",
        "-of","json",str(target)]))["streams"]
    if not any(t.get("width")==1920 and t.get("height")==1080 and t["nb_read_frames"]==str(frames) and t["r_frame_rate"]=="25/1" for t in streams):
        raise ValueError("Wrong decoded picture stream")
    if not any(t.get("sample_rate")=="48000" and t.get("channels")==2 for t in streams):raise ValueError("Missing stereo track")
    contact=WORK/"contact.jpg"
    ffmpeg_run(ff,["-reinit_filter","0","-i",str(target),"-vf","fps=1/2,scale=480:270,tile=3x4","-frames:v","1",str(contact)])
    result=dict(schema="loadwise-first-look/1",frames=frames,seconds=frames/FPS,shots=shots,streams=streams,score=audio,
                evidence_scope="Seven cuts from separate recorded simulations, played at original elapsed speed. Score is synthesized editorial audio.",
                editorial_source_sha256=digest(Path(__file__)),video_sha256=digest(target),subtitle_sha256=digest(srt),bytes=target.stat().st_size)
    (SUB/(NAME+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")


def check():
    r=read(SUB/(NAME+".json"))
    if (r["shots"]!=[metadata(s) for s in SHOTS] or r["editorial_source_sha256"]!=digest(Path(__file__)) or
        (SUB/(NAME+".srt")).read_text(encoding="utf-8")!=captions() or digest(SUB/(NAME+".srt"))!=r["subtitle_sha256"] or
        digest(SUB/(NAME+".mp4"))!=r["video_sha256"] or r["frames"]!=sum(s[2] for s in SHOTS) or
        r["score"]["peak_dbfs"]>=0 or r["score"]["rms_dbfs"]< -36):
        raise ValueError("Changed editorial cut, cue or recorded evidence")
    print(f"PASS {r['seconds']:.2f}s / {r['frames']} frames / {len(r['shots'])} source cuts / {r['bytes']:,} bytes")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--ffmpeg",type=Path)
    parser.add_argument("--fonts",type=Path,default=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts")
    parser.add_argument("--check",action="store_true");args=parser.parse_args()
    if not args.check:
        binary=args.ffmpeg or (Path(p) if (p:=shutil.which("ffmpeg")) else None)
        if not binary or not binary.is_file():parser.error("Supply the installed encoder with --ffmpeg")
        build(binary.resolve(),args.fonts)
    check()
