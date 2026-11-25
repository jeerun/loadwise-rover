"""Cut the actual fleet-map screen recording and separately identified workcell trials."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import textwrap
import wave

from scripts.capture_endurance_film import timestamp

ROOT=Path(__file__).resolve().parents[1]
MEDIA="results/endurance-review/"
MATRIX=MEDIA+"pallet-rack/"
TOP="F-N2-L3-B5"
SLOT=MATRIX+"slots/"+TOP+"/"
RAW="results/endurance-v2/shipping-pallet-matrix/"+TOP+"/"
SCREEN=MEDIA+"factory-square/dispatch-film-screen/"
FPS=25


def shot(title,tag,scene,receipt,start,length,extended,narration):
    return dict(title=title,tag=tag,scene=scene,receipt=receipt,start=start,length=length,
                extended=extended,narration=narration)


def timeline():
    return [
        shot("Dispatch five jobs","OPERATOR SCREEN  /  Recorded QNX routes",SCREEN+"dispatch.mp4",SCREEN+"screen.json",0,11.3,11.8,
             "One operator. Five robots. From this map, dispatch a shift across six departments. Watch the two forklifts take their orders together."),
        shot("Two loads in the air","OPERATOR SCREEN  /  Twin lift orders",SCREEN+"twins.mp4",SCREEN+"screen.json",0,7.7,8.8,
             "Choose both lifts. Each has its own load, destination and next action."),
        shot("A lift on each side","MEASURED POSE  /  Independent two-truck test",MEDIA+"factory-square/twin-optics/lift.jpg",
             MEDIA+"factory-square/twin-optics/camera.json",0,5.8,6.5,
             "In a separate physics test, both thirty-three kilogram loads rose together for two point two seconds."),
        shot("Follow the same jobs in plan","OPERATOR SCREEN  /  Same five jobs",SCREEN+"plan.mp4",SCREEN+"screen.json",0,6.6,6.8,
             "Switch to the floor plan. Vehicle selection, destinations and outstanding orders stay on the same desk."),
        shot("Make room in the aisle","GAZEBO MEASUREMENT  /  Passing-bay trial",MEDIA+"passing-bay/passing-bay.mp4",
             MEDIA+"passing-bay/media.json",0,2.96,3.0,"Two loaded carriers pass."),
        shot("A pallet through Shipping F","RECORDED QNX  /  Kinematic ground freight",MEDIA+"factory-square/ground-optics/passage.mp4",
             MEDIA+"factory-square/ground-optics/camera.json",15,8,31.6,
             "A hundred and twenty kilogram pallet takes the ground route. In the occupied crossing trial the host brakes on the guest's command."),
        shot("Take the north bend","RECORDED QNX  /  Freight-rail trial",MEDIA+"factory-square/rail-film/freight.mp4",
             MEDIA+"factory-square/rail-film/camera.json",8.5,8.8,21.7,
             "Freight has a different constraint. Q N X orders braking before the leading bogie enters the ninety degree bend."),
        shot("Select a bay from the map","OPERATOR SCREEN  /  Shipping F, north rack two",SCREEN+"stock.mp4",SCREEN+"stock.json",0,11.6,11.6,
             "Now select Shipping F on the same screen. Choose the second north rack, the third tier, and bay five. The address identifies a specific carton."),
        shot("Choose the carton","SHIPPING F  /  Two racks, three tiers, five bays",MATRIX+"rack.jpg",
             MATRIX+"camera.json",0,4.9,5.5,"Every one of these thirty addresses has its own fork-entry pallet."),
        shot("Open the selected workcell","OPERATOR SCREEN  /  The fleet map stays open",SCREEN+"workcell.mp4",SCREEN+"workcell.json",0,9.7,9.8,
             "Open this carton's workcell directly over the fleet map. It has its own recorded physics clock. Close the inspector to return to your shift."),
        shot("Retrieve from tier three","RECORDED QNX + GAZEBO  /  Continuous take at 4×",SLOT+"reach.mp4",
             SLOT+"camera.json",0,None,None,
             "At the top right bay, the truck raises its forks before driving in. Follow the twelve kilogram carton. It clears the shelf, lowers for travel, and settles on the receiver."),
        shot("Keep four wheels on the floor","NATIVE QNX  /  Measured loaded retreat on level ground",SLOT+"carry.jpg",
             SLOT+"camera.json",0,7,8,
             "With the load high, Q N X limits reverse speed. The truck peaked at sixteen centimeters per second. All four wheels kept contact."),
        shot("Set the case on the conveyor","GAZEBO MEASUREMENT  /  Receiving B handoff",MEDIA+"handoff-conveyor/handoff.mp4",
             MEDIA+"handoff-conveyor/media.json",3,7.7,15.6,
             "At another receiving station, the pusher hands off the case. The conveyor feeds it onward once support is confirmed."),
        shot("Recover in the narrow aisle","SCOUT  /  Separate recovery experiment","results/scout-combined/view/Loaded-Fall.mp4",
             "results/scout-combined/audit.json",16.5,8.6,32.8,
             "The two-wheel Scout falls and uses its levers to stand again. Cargo retention differed between the two physics timesteps."),
        shot("Authorize the replacement battery","ENERGY DOCK  /  Recorded battery exchange",MEDIA+"mobile-battery/isaac/insert.jpg",
             MEDIA+"mobile-battery/isaac/camera.json",0,6.3,8,
             "At the energy dock the carrier departed with the matching battery. A mismatched pack kept it at the dock."),
        shot("Change the working height","RECORDED QNX + GAZEBO  /  Onboard lift","results/lift-height-review/platform.mp4",
             "results/lift-height-review/media.json",3,6,17.6,
             "Raising the same load changes the speed approved for the turn."),
        shot("Give the next order","OPERATOR SCREEN  /  Arrival and follow-up dispatch",SCREEN+"next.mp4",SCREEN+"screen.json",0,7.7,7.8,
             "Back at the map, the first delivery has arrived. Select its next destination and send the sixth order from the same screen.")
    ]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def write(p,value):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


def command(args):
    subprocess.run([str(a) for a in args],check=True)


def duration(ffprobe,path):
    return float(subprocess.check_output([str(ffprobe),"-v","error","-show_entries","format=duration","-of",
                                          "default=noprint_wrappers=1:nokey=1",str(path)]))


def captions(text):
    return text.replace("Q N X","QNX").replace("Q N X eight","QNX 8")


def overlay(path,scene,application,proof=None):
    from PIL import Image,ImageDraw,ImageFont
    fonts=Path(os.environ["WINDIR"])/"Fonts"
    img=Image.new("RGBA",(1920,1080))
    d=ImageDraw.Draw(img)
    def label(pos,text,font,size,color):
        d.text(pos,text,font=ImageFont.truetype(str(fonts/font),size),fill=color,stroke_width=0,anchor="la")
    bright=(246,245,236,255)
    if application:
        # The full screen recording, including dispatch controls, fits above this narrow caption band.
        d.rectangle((0,968,1920,1079),fill=(11,23,25,255))
        label((62,982),scene["title"],"bahnschrift.ttf",41,bright)
        label((64,1038),scene["tag"],"consola.ttf",23,(161,190,183,255))
        label((1680,1010),"LoadWise Rover","segoeuib.ttf",24,(248,174,86,255))
    else:
        for y in range(836,1080):
            a=round(228*((y-836)/243)**.79)
            d.line((0,y,1920,y),fill=(7,15,17,a))
        d.rectangle((65,944,112,949),fill=(241,156,62,255))
        label((66,875),scene["tag"],"consola.ttf",25,bright)
        label((64,967),scene["title"],"bahnschrift.ttf",58,bright)
    if proof:
        d.rounded_rectangle((54,62,895,287),10,fill=(9,22,25,237),outline=(138,166,161,255),width=2)
        label((83,83),"QNX 8.0.0   /   x86_64 guest","consola.ttf",27,(249,176,90,255))
        label((83,135),proof[0],"bahnschrift.ttf",36,bright)
        label((83,204),proof[1],"consola.ttf",24,(187,207,199,255))
        label((83,243),proof[2],"consola.ttf",24,(187,207,199,255))
    img.save(path)


def sound_bed(path,seconds):
    """Original understated industrial rhythm, mixed below the spoken track."""
    import numpy as np
    rate=48000
    samples=np.arange(round(seconds*rate),dtype=float)/rate
    stereo=np.zeros((len(samples),2),dtype=np.float32)
    beat=60/102
    rng=np.random.default_rng(5930)
    for i,t in enumerate(np.arange(.10,seconds,beat)):
        start=round(t*rate)
        n=min(round(.40*rate),len(samples)-start)
        x=np.arange(n)/rate
        kick=np.sin(2*np.pi*(44*x+.92*(1-np.exp(-x*43))))*np.exp(-x*16)
        ring=(np.sin(2*np.pi*503*x)+.3*np.sin(2*np.pi*1499*x))*np.exp(-x*60)
        hiss=rng.normal(0,1,n)*np.exp(-x*82)
        if i%4 in (0,2):
            stereo[start:start+n]+=np.stack([kick,kick],axis=1)*.063
        else:
            stereo[start:start+n]+=np.stack([ring+.3*hiss,ring+.48*hiss],axis=1)*.019
    stereo*=np.minimum(1,np.minimum(samples/.4,(seconds-samples)/.8))[:,None]
    with wave.open(str(path),"wb") as out:
        out.setparams((2,2,rate,len(samples),"NONE","not compressed"))
        out.writeframes(np.rint(stereo*32767).astype("<i2").tobytes())


def preview_sheet(ffmpeg, movie, cuts):
    from PIL import Image, ImageDraw, ImageFont
    chosen=[("Dispatch five jobs",.56,"Five jobs on one map"),
            ("A lift on each side",.50,"Two forklifts, two loads"),
            ("Take the north bend",.65,"Freight through the bend"),
            ("Open the selected workcell",.58,"Select a carton"),
            ("Retrieve from tier three",.56,"Reach the third tier"),
            ("Recover in the narrow aisle",.52,"Two-wheel recovery")]
    paper=Image.new("RGB",(1536,720),(242,241,231))
    d=ImageDraw.Draw(paper)
    fontdir=Path(os.environ["WINDIR"])/"Fonts"
    heading=ImageFont.truetype(str(fontdir/"bahnschrift.ttf"),36)
    body=ImageFont.truetype(str(fontdir/"segoeui.ttf"),18)
    title=ImageFont.truetype(str(fontdir/"segoeuib.ttf"),20)
    d.text((36,18),"LoadWise Rover",fill=(24,42,39),font=heading)
    d.text((37,64),"Factory dispatch   /   Frames from the judge cut",fill=(67,84,77),font=body)
    samples=[]
    for index,(chapter,fraction,caption) in enumerate(chosen):
        cut=next(c for c in cuts if c["title"]==chapter)
        at=round((cut["start_s"]+(cut["end_s"]-cut["start_s"])*fraction)*FPS)/FPS
        raw=subprocess.check_output([str(ffmpeg),"-v","error","-ss",str(at),"-i",str(movie),"-frames:v","1",
             "-vf","scale=480:270","-f","image2pipe","-vcodec","png","pipe:1"])
        x=36+(index%3)*492
        y=102+(index//3)*308
        paper.paste(Image.open(io.BytesIO(raw)),(x,y))
        d.text((x,y+273),caption,fill=(24,42,39),font=title)
        samples.append(dict(chapter=chapter,time_s=at))
    image=ROOT/SCREEN/"judge-preview.jpg"
    paper.save(image,quality=93,subsampling=0)
    return dict(path=image.relative_to(ROOT).as_posix(),sha256=digest(image),frames=samples)


def run(args):
    work=args.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    ff=args.ffmpeg.resolve()
    probe=ff.with_name("ffprobe"+ff.suffix)
    extended=args.edition=="tour"
    scenes=timeline()
    if args.prepare:
        voice=[dict(caption=s["narration"],seconds=(s["length"] or 15)) for s in scenes]
        write(work/"capture.json",dict(scenes=voice))
        return
    name="LoadWise-Factory-Tour" if extended else "LoadWise-Rack-Dispatch"
    out=ROOT/"submission"/(name+".mp4")
    srt=out.with_suffix(".srt")
    cuts=[]
    segments=[]
    subs=[]
    clock=0.
    for i,s in enumerate(scenes):
        src,receipt=ROOT/s["scene"],ROOT/s["receipt"]
        if args.available and (not src.is_file() or not receipt.is_file()):
            continue
        evidence=json.loads(receipt.read_bytes())
        screen=s["scene"].startswith(SCREEN)
        still=src.suffix==".jpg"
        available=0 if still else duration(probe,src)
        start=0 if extended or still else s["start"]
        length=s["extended"] if extended else s["length"]
        length=round((available if length is None else length)*FPS)/FPS
        if extended and screen:
            # Headless Chromium supplies variable wall-time frames. End a take at its last real frame.
            length=min(length,math.floor((available+.000001)*FPS)/FPS)
        if not still and available-start<length-.06:
            raise ValueError(f"Truncated source for {s['title']}: {available=} {start=} {length=}")
        if screen and digest(src)!=evidence["takes"][src.stem]["sha256"]:
            raise ValueError("Screen recording differs from the operator session")
        if screen and digest(ROOT/evidence["page"])!=evidence["page_sha256"]:
            raise ValueError("The dispatch desk has changed since the screen recording")
        if screen and src.stem=="workcell":
            child=evidence["workcell"]
            if (digest(ROOT/child["page"])!=child["page_sha256"] or child["address"]!=TOP or
                    child["run"]!=json.loads((ROOT/RAW/"trial.json").read_bytes())["run_id"] or
                    len(child["retained_orders"])!=5):
                raise ValueError("The recorded inspector or its five orders differ from this release")
        if s["scene"]==SLOT+"reach.mp4" and digest(src)!=evidence["film"]["sha256"]:
            raise ValueError("Unregistered high shelf movie")
        note=None
        if s["scene"]==SLOT+"carry.jpg":
            p=evidence["photos"]["carry"]
            with (ROOT/RAW/"trace.csv").open() as csvfile:
                rows=list(csv.DictReader(csvfile))
            retreat=[row for row in rows if row["phase"]=="RETRACT"]
            r=next(row for row in retreat if int(row["seq"])==p["seq"])
            import gzip
            packet=next(row for row in json.loads(gzip.decompress((ROOT/RAW/"wire.json.gz").read_bytes())) if row["seq"]==p["seq"])
            if r["phase"] not in packet["command"].split() or sha_bytes(src.read_bytes())!=p["sha256"]:
                raise ValueError("Mismatched recorded intervention")
            peak=max(abs(float(row["forward_mps"])) for row in retreat)
            if abs(peak-.16)>.001 or any(int(row["wheel_mask"])!=15 for row in retreat):
                raise ValueError("The filmed trial no longer supports the wheel-contact narration")
            note=(f"{r['phase']}   /   mast effort {float(r['mast_force_n']):.1f} N",
                  f"SEQ {p['seq']}    {p['time_s']:.2f} s    Mast {float(r['mast_m']):.3f} m",
                  f"Peak reverse {peak:.3f} m/s   ·   Four wheels in contact")
        o=work/f"overlay-{i:02}.png"
        overlay(o,s,screen,note)
        speech=work/f"speech-{i:02}.wav"
        with wave.open(str(speech),"rb") as voiced:
            voice=voiced.getnframes()/voiced.getframerate()
        if voice>=length:
            raise ValueError(f"Narrator overrun for {s['title']}: {voice:.2f} / {length:.2f}")
        inputs=["-loop","1","-framerate","25"] if still else ["-ss",str(start)]
        vsize="1720:968" if screen else "1920:1080"
        crop={"freight.mp4":"crop=928:522:206:178,","Loaded-Fall.mp4":"crop=1168:582:46:54,"}.get(src.name,"")
        vf=(f"[0:v]fps=25,{crop}scale={vsize}:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:"+
            ("0" if screen else "(oh-ih)/2")+":color=0x112024,setsar=1[frame];[frame][1:v]overlay=0:0,format=yuv420p[v]")
        seg=work/f"{name}-{i:02}.mkv"
        recipe=[ff,"-y","-loglevel","error","-filter_complex_threads","2",*inputs,"-i",src,"-i",o,"-i",speech,
                 "-filter_complex",vf,"-map","[v]","-map","2:a","-af","apad","-t",length,"-c:v","libx264",
                 "-preset","veryfast","-crf","19","-threads","4","-c:a","pcm_s16le","-ar","48000","-ac","2",seg]
        stamp=seg.with_suffix(".sha256")
        key=sha_bytes(json.dumps([list(map(str,recipe)),digest(src),digest(o),digest(speech)]).encode())
        if not (seg.is_file() and stamp.is_file() and stamp.read_text()==key):
            command(recipe)
            stamp.write_text(key,encoding="ascii")
        text=captions(s["narration"])
        groups=textwrap.wrap(text,width=84)
        total=sum(map(len,groups))
        at=clock
        for line in groups:
            end=at+voice*len(line)/total
            subs.append(f"{len(subs)+1}\n{timestamp(at)} --> {timestamp(end)}\n{line}")
            at=end
        cuts.append(dict(title=s["title"],scope=s["tag"],start_s=clock,end_s=clock+length,source=s["scene"],source_offset_s=start,
                         source_sha256=digest(src),evidence=s["receipt"],evidence_sha256=digest(receipt),narration=text,
                         voice_sha256=digest(speech),voice_s=voice))
        segments.append(seg)
        clock+=length
        print("CUT",s["title"],round(clock,2),flush=True)
    if args.available:
        print("Prepared",len(segments),"available shots",flush=True)
        return
    lst=work/(name+".ffconcat")
    lst.write_text("ffconcat version 1.0\n"+"".join("file '"+s.name+"'\n" for s in segments),encoding="utf8")
    music=work/(name+"-rhythm.wav")
    sound_bed(music,clock)
    srt.write_text("\n\n".join(subs)+"\n",encoding="utf8",newline="\n")
    metadata=work/(name+"-chapters.ffmeta")
    metadata.write_text(";FFMETADATA1\n"+"".join(
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(c['start_s']*1000)}\nEND={round(c['end_s']*1000)}\ntitle={c['title']}\n"
        for c in cuts),encoding="utf8")
    command([ff,"-y","-v","error","-f","concat","-safe","1","-i",lst,"-i",music,"-i",srt,"-i",metadata,"-map","0:v",
             "-filter_complex","[0:a]volume=1.17[voice];[voice][1:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.88[a]",
             "-map","[a]","-map","2:s:0","-map_metadata","3","-map_chapters","3","-metadata:s:s:0","language=eng",
             "-metadata:s:a:0","language=eng","-c:s","mov_text","-c:v","copy","-c:a","aac","-b:a","144k","-movflags","+faststart",out])
    command([ff,"-v","error","-xerror","-i",out,"-f","null","-"])
    seconds=duration(probe,out)
    if abs(seconds-clock)>.12 or not extended and seconds>=180:
        raise ValueError("Unexpected film duration")
    rec=dict(schema="loadwise-factory-dispatch-edit/1",edition=args.edition,seconds=seconds,frame_rate=25,
          format="1920×1080 H.264 / AAC stereo 48 kHz",film=out.name,sha256=digest(out),captions_sha256=digest(srt),
          source_sha256_lf=sha_bytes(Path(__file__).read_bytes().replace(b"\r\n",b"\n")),cuts=cuts,
          soundtrack="Original synthesized rhythm and local English narration; simulator audio was not recorded.")
    if not extended:
        rec["preview"]=preview_sheet(ff,out,cuts)
    write(out.with_suffix(".json"),rec)
    print(out,seconds,out.stat().st_size,flush=True)


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def verify(edition,ffmpeg=None):
    stem="LoadWise-Rack-Dispatch" if edition=="jury" else "LoadWise-Factory-Tour"
    file=ROOT/"submission"/(stem+".mp4")
    rec=json.loads(file.with_suffix(".json").read_bytes())
    cuts=rec["cuts"]
    assert rec["sha256"]==digest(file) and rec["captions_sha256"]==digest(file.with_suffix(".srt"))
    assert rec["source_sha256_lf"]==sha_bytes(Path(__file__).read_bytes().replace(b"\r\n",b"\n"))
    assert [c["title"] for c in cuts]==[s["title"] for s in timeline()]
    for i,c in enumerate(cuts):
        assert c["start_s"]==(cuts[i-1]["end_s"] if i else 0)
        assert digest(ROOT/c["source"])==c["source_sha256"] and digest(ROOT/c["evidence"])==c["evidence_sha256"]
        assert 0<c["voice_s"]<c["end_s"]-c["start_s"]
    assert abs(rec["seconds"]-cuts[-1]["end_s"])<.12 and (edition!="jury" or rec["seconds"]<180)
    if edition=="jury":
        assert len(rec["preview"]["frames"])==6 and digest(ROOT/rec["preview"]["path"])==rec["preview"]["sha256"]
    if ffmpeg:
        probe=ffmpeg.with_name("ffprobe"+ffmpeg.suffix)
        info=json.loads(subprocess.check_output([str(probe),"-v","error","-show_chapters","-show_streams","-of","json",str(file)]))
        v=next(s for s in info["streams"] if s["codec_type"]=="video")
        assert (v["width"],v["height"],v["codec_name"])==(1920,1080,"h264") and len(info["chapters"])==len(cuts)
        assert any(s["codec_name"]=="aac" and s["channels"]==2 for s in info["streams"])
        assert any(s["codec_name"]=="mov_text" and s["tags"]["language"]=="eng" for s in info["streams"])
        command([ffmpeg,"-v","error","-xerror","-i",file,"-f","null","-"])
    print("PASS",file.name,rec["seconds"],"seconds,",len(cuts),"registered chapters")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ffmpeg",type=Path)
    p.add_argument("--work",type=Path,default=ROOT/"build/dispatch-edit")
    p.add_argument("--edition",choices=("jury","tour"),default="jury")
    p.add_argument("--prepare",action="store_true")
    p.add_argument("--available",action="store_true",help="Prepare the available verified media without assembling a release")
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    if a.check:
        verify(a.edition,a.ffmpeg)
    elif not a.ffmpeg:
        p.error("--ffmpeg is required to build the film")
    else:
        run(a)
