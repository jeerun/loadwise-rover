"""Edit the two factory deliveries and their QNX/Gazebo evidence into an English judge film."""
import argparse
import csv
import hashlib
import json
import os
import math
from pathlib import Path
import shutil
import subprocess
import textwrap
import wave

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "results/endurance-v2/native"
MEDIA = ROOT / "results/endurance-review"
PACKING = ROOT / "results/endurance-v2/portal-fleet"
PACKING_CAMERA = MEDIA / "packing-map/studio"
NEAR = ROOT / "results/endurance-v2/near/raised_offset-adaptive"
FPS, W, H = 25, 1920, 1080
CHAPTERS = (
    ("delivery", "The line-side delivery", 10,
     "A factory engineer has changed the rack for a line-side delivery. The parts case still weighs thirty kilograms. Can the same carrier take the same corner?"),
    ("geometry", "One load, three placements", 11,
     "The case locks to its tray before departure. Raising the case moves the combined center of mass upward. The third setup moves the same case eleven and a half centimeters to the right."),
    ("dispatch","Choose a receiving station",12,
     "Dispatch chooses the destination before departure. Receiving A stops one meter beyond the turn. Receiving B extends that exit to three point two meters. Each trace shows a separate delivery with the raised, offset load."),
    ("matched", "Watch the two deliveries", 8,
     "These are two recorded deliveries on the same route. Both carry the same case. The replay uses each trial's own measured wheel and body poses."),
    ("decision", "Inside a native decision", 12,
     "Gazebo sends the request to a governor running on Q N X eight. In this turn the request is three point one five meters per second. Q N X approves one point five four. The moving vehicle follows through finite wheel torque."),
    ("failure", "Watch the same corner", 8,
     "On the raised, offset setup the nominal policy rolls. The payload-aware policy makes the turn. Both vehicles see observations from their own trajectories."),
    ("roll", "The failure is measurable", 10,
     "The nominal run crosses sixty degrees at two point nine two seconds. The angle comes from the physics engine. Its physical measurements and native Q N X commands share a run identifier."),
    ("compare", "What did adaptation buy?", 14,
     "Compare against a fixed policy sized for every admitted load. The low case saved zero point six six seconds. The raised, centered case saved zero point two four. With the raised, offset case both policies docked at five point seven two seconds."),
    ("fault", "Stop the governor", 12,
     "We stop the real governor while the rover is moving. Physics continues on the host. The independent command lease expires, braking begins, and the rover comes to rest before delivery."),
    ("traffic", "Two deliveries, one aisle", 13,
     "Two loaded carriers approach from opposite directions. Q N X assigns the passing bay. Both keep moving, with forty-five centimeters of measured clearance. The second delivery finishes one point seven six seconds sooner than when it waits in the bay."),
    ("shelf","Receiving A stores the case",15,
     "At Receiving A, a separate experiment starts from the measured docking pose. A station pusher slides the free thirty kilogram case onto the shelf. Solver contacts confirm support after the empty carrier backs away. A shelf ninety millimeters too high blocks the transfer."),
    ("outfeed","Receiving B feeds the conveyor",17,
     "At Receiving B, Q N X waits for shelf contact and for the pusher to retract. The powered conveyor then moves the case another forty-two centimeters to the outgoing position. An occupied station prevents feeding. The case is ready for downstream pickup."),
    ("packing", "Through the packing doorway", 10,
     "In a separate trial, the orange case crosses the packing doorway. Its carrier climbs the cable cover and ramp while three loaded carriers wait."),
    ("close", "Reproduce the comparison", 8,
     "The repository contains the native packet traces, physical observations, repeat at a smaller timestep, and instructions for reproducing the factory transfer."),
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n", encoding="utf8", newline="\n")


def setup(work):
    work.mkdir(parents=True, exist_ok=True)
    scenes = [dict(key=k,title=t,seconds=d,caption=c) for k,t,d,c in CHAPTERS]
    write(work/"capture.json", {"scenes":scenes})
    return scenes


class Pages:
    background = "#172327"
    ink = "#f2f1e9"
    muted = "#bfd0d0"
    accent = "#f3ad4e"

    def __init__(self, media, native, font_dir):
        from PIL import Image, ImageDraw, ImageFont, ImageOps
        self.Image, self.ImageDraw, self.ImageOps = Image, ImageDraw, ImageOps
        self.fonts = {}
        for size in (22,26,29,34,40,46,56,64,72,84,96):
            for name, file in (("regular","segoeui.ttf"),("bold","segoeuib.ttf")):
                self.fonts[name,size] = ImageFont.truetype(str(font_dir/file),size)
        self.media, self.runs = media, native

    def label(self, x,y,text,size,ink=None,bold=False):
        self.draw.text((x,y),str(text),font=self.fonts["bold" if bold else "regular",size],
                       fill=ink or self.ink,stroke_width=0)

    def photo(self, name, box):
        self.image(MEDIA/self.media["photos"][name]["file"],box)

    def image(self,path,box):
        x,y,w,h=box
        with self.Image.open(path) as image:
            canvas=self.ImageOps.fit(image.convert("RGB"),(w,h),method=self.Image.Resampling.LANCZOS)
        self.canvas.paste(canvas,(x,y))

    def header(self,title,kind):
        self.label(72,38,"LoadWise Rover",26,self.accent,True)
        self.label(304,38,"/   Factory transfer",26,self.muted)
        self.label(72,99,title,64,bold=True)
        self.label(73,198,kind,29,self.muted)

    def chart(self,box,rows,series,xmax,ymax,markers=()):
        x,y,w,h=box
        for i in range(5):
            pos=y+h*(1-i/4)
            self.draw.line((x,pos,x+w,pos),fill="#3a5156",width=2)
            self.label(x-55,pos-19,f"{ymax*i/4:g}",22,self.muted)
        for field,color in series:
            points=[(x+float(r["time_s"])/xmax*w,y+h-min(ymax,max(0,float(r[field])))/ymax*h) for r in rows]
            self.draw.line(points,fill=color,width=5)
        for t,color in markers:
            xx=x+t/xmax*w
            self.draw.line((xx,y,xx,y+h),fill=color,width=3)
        for i in range(math.floor(xmax)+1):
            self.label(x+i/xmax*w-7,y+h+10,str(i),22,self.muted)
        self.label(x+w-72,y+h+46,"sim s",22,self.muted)

    def panel(self,scene):
        key,title=scene["key"],scene["title"]
        self.canvas=self.Image.new("RGB",(W,H),self.background)
        self.draw=self.ImageDraw.Draw(self.canvas)
        low=self.runs["low_centered-adaptive"]
        high=self.runs["raised_offset-adaptive"]
        nominal=self.runs["raised_offset-nominal"]
        loss=self.runs["raised_offset-adaptive-loss"]
        if key in ("delivery","close"):
            self.header(title,"Recorded factory trials   /   QNX 8.0 and Gazebo Harmonic")
            self.photo("hero" if key=="delivery" else "overhead",(72,280,1184,666))
            x=1310
            if key=="delivery":
                for i,(label,value) in enumerate((("Secured parts case","30 kg"),("Loaded carrier","61.64 kg"),
                                                  ("Known placements","3"))):
                    self.label(x,303+192*i,label,29,self.muted)
                    self.label(x,358+192*i,value,64,self.accent if i==0 else self.ink,True)
            else:
                for i,(label,value) in enumerate((("Start here","README.md"),("Offline review","submission/index.html"),
                                                  ("Measurements","results/endurance-v2"))):
                    self.label(x,306+188*i,label,29,self.muted)
                    self.label(x,371+188*i,value,34,self.ink,True)
        elif key=="dispatch":
            self.header(title,"Raised case, offset right   ·   Native QNX trials   ·   Measured paths in floor coordinates")
            destinations=load(ROOT/"sim/factory_destinations.json")["stations"]
            with (NEAR/"trace.csv").open(encoding="utf8",newline="") as f:
                near=list(csv.DictReader(f))
            def xy(x,y):
                return 156+x*131,870-y*131
            for step in range(6):
                x0,y0=xy(step,0)
                self.draw.line((x0,314,x0,y0),fill="#34494d",width=2)
                self.label(x0-9,y0+15,step,22,self.muted)
            for step in range(5):
                x0,y0=xy(0,step)
                self.draw.line((x0,y0,974,y0),fill="#34494d",width=2)
                self.label(x0-45,y0-16,step,22,self.muted)
            for ordinal,(cell,rows,color,thick) in enumerate((("cell-b",high["rows"],"#7ac6c3",10),
                                                              ("cell-a",near,self.accent,4))):
                self.draw.line([xy(float(z["x_m"]),float(z["y_m"])) for z in rows],fill=color,width=thick)
                x,y=xy(*destinations[cell]["stop_line_midpoint_xy_m"])
                self.draw.line((x-32,y,x+32,y),fill=color,width=5)
                self.label(x+43,y-22,"B" if cell=="cell-b" else "A",29,color,True)
                yp=575 if ordinal==0 else 320
                self.label(1120,yp,destinations[cell]["title"],40,color,True)
                self.label(1120,yp+63,f"{float(rows[-1]['time_s']):.2f} sim s",64,bold=True)
                self.label(1120,yp+154,f"Exit leg {destinations[cell]['exit_leg_m']:.1f} m",29,self.muted)
            self.label(156,944,"Floor coordinates in metres    /    Colored bars mark the stop lines.",26,self.muted)
        elif key in ("geometry","matched","failure"):
            info={"geometry":"Setup phase   /   Same locked case and wheelbase",
                  "matched":"QNX / Gazebo recorded poses   ·   Common simulation time   ·   Half-speed playback",
                  "failure":"Fixed corner camera   ·   Common simulation time   ·   Quarter-speed playback"}[key]
            self.header(title,info)
            for x,label,name in ((72,"Low · centered","low-side"),(984,"Raised · offset right","side")):
                if key=="geometry":
                    self.photo(name,(x,276,864,486))
                if key=="failure":
                    label="Nominal fixed policy" if x==72 else "Payload-aware policy"
                self.label(x,797,label,46,bold=True)
            self.label(72,905,{"geometry":"Case center 340 mm above floor","matched":low["mission"]["run_id"],
                                "failure":nominal["mission"]["run_id"]}[key],29,self.muted)
            self.label(984,905,{"geometry":"760 mm above floor  ·  115 mm right","matched":high["mission"]["run_id"],
                                "failure":high["mission"]["run_id"]}[key],29,self.muted)
        elif key=="decision":
            self.header(title,"QNX 8.0.0 x86-64 guest   ·   Payload-aware governor   ·   LW3")
            self.photo("hero",(72,279,1074,604))
            time_s=self.media["photos"]["hero"]["sim_time_s"]
            row=min(high["rows"],key=lambda r:abs(float(r["time_s"])-time_s))
            for i,(name,col) in enumerate((("Requested speed","nominal_mps"),("QNX approved","target_mps"),
                                          ("Gazebo measured","speed_mps"))):
                y=296+193*i
                self.label(1210,y,name,34,self.muted)
                self.label(1210,y+51,f"{float(row[col]):.2f} m/s",72,self.accent if i==1 else self.ink,True)
            self.label(72,931,f"{time_s:.2f} sim s     /     source sample {row['source_seq']}     /     command {row['command_seq']}     /     {row['reason']}",29,self.muted)
            if abs(float(row["target_mps"])-1.54)>.02 or float(row["nominal_mps"])!=3.15:
                raise ValueError("Review spoken speed values against the current photographed command")
        elif key=="roll":
            self.header(title,"Raised case, offset right   ·   Nominal fixed policy")
            self.photo("rollover",(72,277,1030,579))
            self.label(1190,286,"Observed body roll",34,self.muted)
            self.label(1190,357,f'{nominal["mission"]["max_roll_deg"]:.1f}°',84,self.accent,True)
            self.label(1190,497,"Run terminated at",34,self.muted)
            self.label(1190,568,f'{nominal["mission"]["terminal"]["time_s"]:.2f} sim s',64,bold=True)
            self.label(72,926,nominal["mission"]["run_id"]+"    /    Gazebo roll measurement",29,self.muted)
        elif key=="compare":
            self.header(title,"Same route, actuator limits, 30 kg case and delivery criteria")
            for x,label in ((74,"Case placement"),(664,"Nominal"),(1067,"Conservative"),(1480,"Payload-aware")):
                self.label(x,325,label,34,self.muted)
            for index,(profile,label) in enumerate((("low_centered","Low · centered"),
                                                   ("raised_centered","Raised · centered"),("raised_offset","Raised · offset"))):
                y=425+index*127
                self.draw.line((74,y-27,1848,y-27),fill="#40575b",width=2)
                self.label(74,y,label,40,bold=True)
                for x,policy in ((664,"nominal"),(1067,"conservative"),(1480,"adaptive")):
                    m=self.runs[f"{profile}-{policy}"]["mission"]
                    value=f"{m['terminal']['time_s']:.2f} s" if m["completed"] else m["outcome"].capitalize()
                    self.label(x,y,value,46,self.accent if policy=="adaptive" else self.ink,True)
            self.label(74,918,"Times are measured in simulation seconds. Each policy drives its own trajectory.",29,self.muted)
        elif key=="fault":
            self.header(title,"Raised case, offset right   ·   Actual guest process termination   ·   Host fallback")
            r=loss["mission"]
            event=r["termination"][0]
            tkill=event["active_sim_ms"]/1000
            rows=loss["rows"]
            expiry=next(float(v["time_s"]) for v in rows if float(v["time_s"])>=tkill and v["reason"]=="HOST_EXPIRED")
            self.label(125,300,"Measured vehicle speed [m/s]",34)
            self.chart((124,386,1030,400),rows,[("speed_mps",self.accent)],3.5,4,
                       [(tkill,"#c8d5d5"),(expiry,"#f3ad4e")])
            self.label(1224,330,"Governor stop requested",29,self.muted)
            self.label(1224,386,f'{event["speed_mps"]:.2f} m/s',64,bold=True)
            self.label(1224,533,"Host lease expiry",29,self.muted)
            self.label(1224,583,f'{r["expiry_after_stop_request_ms"]:.1f} ms',64,self.accent,True)
            self.label(1224,725,"After the stop request",26,self.muted)
            self.label(71,940,f"Host monotonic time for lease expiry.  Physics continues to {r['terminal']['time_s']:.2f} simulation seconds.",29,self.muted)
        elif key=="packing":
            record = load(PACKING / "report.json")
            self.header(title, "One Gazebo world   /   Recorded QNX motion approval   /   Fixed camera at simulation speed")
            metrics = (
                ("Parked in staging", f"{len(record['per_vehicle_mass_kg']) - 1} carriers"),
                ("Front axle rise at cable", f"{1000*record['wheel_measured_cable_crown_rise_m']['fl']:.1f} mm"),
                ("Final body height gain", f"{1000*record['base_height_gain_m']:.1f} mm"),
            )
            for i, (label, value) in enumerate(metrics):
                y = 305 + 177*i
                self.label(1290, y, label, 29, self.muted)
                self.label(1290, y+46, value, 56, self.accent if i == 0 else self.ink, True)
            self.label(72, 952, record["run_id"] + "   /   The final recorded frame holds after stopping.", 29, self.muted)
        elif key=="traffic":
            record=load(ROOT/"results/endurance-v2/traffic/comparison.json")
            roll=record["records"]["rolling-pass"]
            if round(record["makespan_saved_s"],2)!=1.76 or round(roll["min_clearance_m"]*100)!=45:
                raise ValueError("Review the spoken traffic figures")
            self.header(title,"Opposed line-side carriers   ·   QNX lane assignments and speed caps   ·   Quarter-speed playback")
            for i,(lab,val) in enumerate((("Rolling pass",f"{roll['makespan_s']:.2f} s"),
                                          ("Hold and release",f"{record['records']['hold-release']['makespan_s']:.2f} s"),
                                          ("Closest footprint gap",f"{roll['min_clearance_m']:.3f} m"))):
                y=298+174*i
                self.label(1290,y,lab,29,self.muted)
                self.label(1290,y+45,val,56,self.accent if i==0 else self.ink,True)
            self.label(72,952,roll["run_id"]+"   /   Recorded Gazebo body and wheel motion",29,self.muted)
        elif key in ("shelf","outfeed"):
            shelf=load(ROOT/"results/endurance-v2/shelf/review.json")["records"]
            r=shelf["raised" if key=="shelf" else "conveyor"]
            rejected=shelf["misaligned" if key=="shelf" else "occupied"]
            self.header(title,"Separate post-dock run   /   Recorded Gazebo and native QNX 8.0")
            metrics=(("Free case", "30 kg"),("Shelf support",f"{r['shelf_top_m']*1000:.0f} mm"),
                     ("Carrier withdrawal",f"{r['retreat_m']:.2f} m")) if key=="shelf" else (
                     ("Belt-only travel",f"{r['belt_only_transport_m']:.3f} m"),("Total case travel",f"{r['case_displacement_m']:.3f} m"),
                     ("Carrier withdrawal",f"{r['retreat_m']:.2f} m"))
            for i,(label,value) in enumerate(metrics):
                y=287+i*150
                self.label(1290,y,label,29,self.muted)
                self.label(1290,y+39,value,56,self.accent if i==0 else self.ink,True)
            self.label(1290,763,"Refusal trial",29,self.muted)
            self.label(1290,820,"Shelf 90 mm too high" if key=="shelf" else "Conveyor occupied",34,self.ink,True)
            self.label(1290,882,"0 mm case travel",26,self.accent)
            self.label(72,952,r["run_id"]+"   /   Origin " + r["source_run"],26,self.muted)
            if r["status"]!="PASS" or not r["transferred"] or rejected["transferred"] or abs(rejected["case_displacement_m"])>.001:
                raise ValueError("Published department receipt differs from the narration")
        return self.canvas


def evidence():
    media=load(MEDIA/"media.json")
    review=load(NATIVE/"review.json")
    if media["mode"]!="RECORDED REPLAY" or media["model_sha256"]!=review["model_sha256"]:
        raise ValueError("The film requires matched recorded motion and physical model identities")
    runs={}
    files={p.relative_to(ROOT).as_posix():sha(p) for p in
           (MEDIA/"media.json",NATIVE/"review.json",
            ROOT/"sim/factory_destinations.json",NEAR/"trace.csv",NEAR/"mission.json",NEAR/"native.json",NEAR/"station.json")}
    packing_film = load(PACKING_CAMERA / "passage-camera.json")
    packing_trial = load(PACKING / "trial.json")
    packing_audit = load(PACKING / "report.json")
    if (packing_film["run_id"] != packing_trial["run_id"] or packing_film["run_id"] != packing_audit["run_id"]
            or packing_audit["status"] != "PASS" or packing_film["file"] != "Passage.mp4"
            or packing_film["sha256"] != sha(PACKING_CAMERA / "Passage.mp4")
            or any(packing_film["source_sha256"][name] != sha(PACKING/name) for name in
                   ("trial.json", "report.json", "native.json", "poses.json.gz", "wire.json.gz", "trace.csv"))):
        raise ValueError("Packing camera, native packets and four-vehicle measurement differ")
    for p in (PACKING_CAMERA/"Passage.mp4", PACKING_CAMERA/"passage-camera.json", PACKING/"report.json",
              PACKING/"trial.json", PACKING/"poses.json.gz", PACKING/"wire.json.gz", PACKING/"trace.csv", PACKING/"native.json"):
        files[p.relative_to(ROOT).as_posix()] = sha(p)
    near_native=load(NEAR/"native.json")
    if (near_native["trace_sha256"]!=sha(NEAR/"trace.csv") or near_native["mission_sha256"]!=sha(NEAR/"mission.json")
            or load(NEAR/"station.json")["route_id"]!="cell-a" or not load(NEAR/"mission.json")["completed"]):
        raise ValueError("Receiving A trace differs from its completed native mission")
    for label,record in review["records"].items():
        folder=NATIVE/label
        mission=load(folder/"mission.json")
        native=load(folder/"native.json")
        if (mission["run_id"]!=record["run_id"] or native["mission_sha256"]!=sha(folder/"mission.json") or
            native["trace_sha256"]!=sha(folder/"trace.csv") or native["model_sha256"]!=media["model_sha256"]):
            raise ValueError("Native trial identity mismatch for "+label)
        for f in ("mission.json","native.json","trace.csv"):
            files[(folder/f).relative_to(ROOT).as_posix()]=sha(folder/f)
        with (folder/"trace.csv").open(encoding="utf8") as stream:
            runs[label]=dict(mission=mission,rows=list(csv.DictReader(stream)))
    for art in [*media["photos"].values(),*media["movies"].values()]:
        file=MEDIA/art["file"]
        if sha(file)!=art["sha256"]:
            raise ValueError("Capture has changed: "+file.name)
        files[file.relative_to(ROOT).as_posix()]=art["sha256"]
    for fp in (ROOT/"results/endurance-v2/traffic/comparison.json",MEDIA/"passing-bay/media.json",
               MEDIA/"passing-bay/passing-bay.mp4"):
        files[fp.relative_to(ROOT).as_posix()]=sha(fp)
    records=ROOT/"results/endurance-v2/shelf"
    for n in ("review.json","native-audit.json"):
        files[(records/n).relative_to(ROOT).as_posix()]=sha(records/n)
    for label,key in (("shelf","raised"),("conveyor","conveyor")):
        directory=MEDIA/("handoff-"+label)
        receipt=load(directory/"media.json")
        record=load(records/key/"trial.json")
        movie=directory/"handoff.mp4"
        if (receipt["run_id"]!=record["run_id"] or receipt["movie"]["sha256"]!=sha(movie) or
                receipt["source_sha256"]["poses.json.gz"]!=record["files"]["poses.json.gz"]):
            raise ValueError("Unloading footage differs from its physical trial: "+label)
        for f in (directory/"media.json",movie,records/key/"trial.json",records/key/"receipt.json"):
            files[f.relative_to(ROOT).as_posix()]=sha(f)
    traffic=load(MEDIA/"passing-bay/media.json")
    source=load(ROOT/"results/endurance-v2/traffic/comparison.json")["records"]["rolling-pass"]
    if (traffic["movie"]["sha256"]!=sha(MEDIA/"passing-bay/passing-bay.mp4") or
            traffic["run_id"]!=source["run_id"] or
            traffic["source_files_sha256"]["poses.json.gz"]!=source["files"]["poses.json.gz"]):
        raise ValueError("Traffic film does not match paired native/physical trial")
    for name in ("low","high","nominal_crossing","adaptive_crossing"):
        film=media["movies"][name]
        label=f"{film['profile']}-{film['policy']}"
        if film["source"]!=runs[label]["mission"]["run_id"] or len(film["sequence"]) not in (50,100):
            raise ValueError("Invalid film source/sample count: "+name)
    for a,b in (("low","high"),("nominal_crossing","adaptive_crossing")):
        times=lambda k:[round(x["sim_time_s"],6) for x in media["movies"][k]["sequence"]]
        if times(a)!=times(b):
            raise ValueError("Unmatched side-by-side source times")
    return media,runs,files


def timestamp(seconds):
    millis=round(seconds*1000)
    return f"{millis//3600000:02d}:{millis//60000%60:02d}:{millis//1000%60:02d},{millis%1000:03d}"


def render(work,scenes,args):
    media,runs,files=evidence()
    ff=str(args.ffmpeg or shutil.which("ffmpeg") or "")
    if not ff or not Path(ff).is_file():
        raise ValueError("Supply the installed FFmpeg binary via --ffmpeg")
    probe=str(Path(ff).with_name("ffprobe"+Path(ff).suffix))
    pages=Pages(media,runs,Path(os.environ["WINDIR"])/"Fonts")
    args.out.mkdir(parents=True,exist_ok=True)
    out=args.out/"Factory-Transfer.mp4"
    srt_path=out.with_suffix(".srt")
    segments=[]
    srt=[]
    cuts=[]
    clock=0.
    for i,scene in enumerate(scenes):
        key,duration=scene["key"],scene["seconds"]
        background=work/(key+".png")
        pages.panel(scene).save(background)
        audio=work/f"speech-{i:02d}.wav"
        with wave.open(str(audio),"rb") as wavefile:
            sound_s=wavefile.getnframes()/wavefile.getframerate()
            if not 1<sound_s<duration:
                raise ValueError(f"Check narrator duration for {key}: {sound_s} s")
        inputs=["-loop","1","-framerate",str(FPS),"-i",str(background)]
        filters="[0:v]format=yuv420p[v]"
        streams=1
        if key in ("matched","failure"):
            pair=("low","high") if key=="matched" else ("nominal_crossing","adaptive_crossing")
            factor=2 if key=="matched" else 4
            for ref in pair:
                inputs.extend(["-i",str(MEDIA/media["movies"][ref]["file"])])
            filters=(f"[1:v]setpts={factor}*(PTS-STARTPTS),fps=25,scale=864:486[left];"
                     f"[2:v]setpts={factor}*(PTS-STARTPTS),fps=25,scale=864:486[right];"
                     "[0:v][left]overlay=72:276[a];[a][right]overlay=984:276,format=yuv420p[v]")
            streams+=2
        elif key=="packing":
            inputs.extend(["-i",str(PACKING_CAMERA/"Passage.mp4")])
            filters=("[1:v]fps=25,scale=1168:656[passage];"
                     "[0:v][passage]overlay=72:272:eof_action=repeat,format=yuv420p[v]")
            streams+=1
        elif key=="traffic":
            inputs.extend(["-i",str(MEDIA/"passing-bay/passing-bay.mp4")])
            filters=("[1:v]setpts=4*(PTS-STARTPTS),fps=25,scale=1168:656[road];"
                     "[0:v][road]overlay=72:272,format=yuv420p[v]")
            streams+=1
        elif key in ("shelf","outfeed"):
            folder="handoff-shelf" if key=="shelf" else "handoff-conveyor"
            inputs.extend(["-i",str(MEDIA/folder/"handoff.mp4")])
            filters=("[1:v]fps=25,scale=1168:656[station];[0:v][station]overlay=72:272,format=yuv420p[v]")
            streams+=1
        segment=work/f"chapter-{i:02d}.mkv"
        subprocess.run([ff,"-y","-v","error","-filter_complex_threads","2",*inputs,"-i",str(audio),
                        "-filter_complex",filters,"-map","[v]","-map",f"{streams}:a","-af","apad",
                        "-t",str(duration),"-r",str(FPS),"-c:v","libx264","-preset","veryfast","-crf","18",
                        "-threads","6","-c:a","pcm_s16le","-ar","22050","-ac","1",str(segment)],check=True)
        segments.append(segment)
        cuts.append(dict(**scene,start_s=clock,end_s=clock+duration,narration_duration_s=sound_s,
                         narration_sha256=sha(audio),chapter_panel_sha256=sha(background)))
        printed=scene["caption"].replace("Q N X eight","QNX 8").replace("Q N X","QNX")
        lines=textwrap.wrap(printed,width=56)
        groups=["\n".join(lines[n:n+2]) for n in range(0,len(lines),2)]
        total=sum(len(g.replace("\n"," ")) for g in groups)
        t=clock
        for group in groups:
            until=t+sound_s*len(group.replace("\n"," "))/total
            srt.append(f"{len(srt)+1}\n{timestamp(t)} --> {timestamp(until)}\n{group}")
            t=until
        clock+=duration
        print(key,flush=True)
    playlist=work/"chapters.ffconcat"
    playlist.write_text("ffconcat version 1.0\n"+"".join(f"file '{p.name}'\n" for p in segments),encoding="utf8")
    subprocess.run([ff,"-y","-v","error","-f","concat","-safe","1","-i",str(playlist),"-c:v","copy",
                    "-c:a","aac","-b:a","96k","-movflags","+faststart",str(out)],check=True)
    meta=json.loads(subprocess.check_output([probe,"-v","error","-show_entries","format=duration,size:stream=codec_name,width,height,nb_frames","-of","json",str(out)]))
    if abs(float(meta["format"]["duration"])-clock)>.15 or clock>=180 or len(meta["streams"])!=2:
        raise ValueError("Unexpected output clock or media streams")
    subprocess.run([ff,"-v","error","-xerror","-i",str(out),"-f","null","-"],check=True)
    srt_path.write_text("\n\n".join(srt)+"\n",encoding="utf8",newline="\n")
    write(args.receipt,dict(schema="loadwise-factory-transfer-film/1",mode="RECORDED REPLAY",duration_s=clock,
                            model_sha256=media["model_sha256"],movie_sha256=sha(out),captions_sha256=sha(srt_path),
                            narration_voice="Microsoft Zira Desktop",video=meta,source_files_sha256=files,
                            recipe_sha256_lf=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                            chapters=cuts))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--prepare",action="store_true",help="Write the English narration for the existing offline speech renderer")
    parser.add_argument("--ffmpeg",type=Path)
    parser.add_argument("--out",type=Path,default=ROOT/"submission")
    parser.add_argument("--receipt",type=Path,default=ROOT/"results/endurance-film/receipt.json")
    args=parser.parse_args()
    work=args.work.resolve()
    scenes=setup(work)
    if args.prepare:
        print(f"Prepared {sum(s['seconds'] for s in scenes)} seconds of English narration")
    else:
        render(work,scenes,args)


if __name__=="__main__":
    main()
