"""Edit the recorded four-wheel trials into a 16:9 English judging cut."""
import argparse
import csv
import gzip
import hashlib
import html
import json
import shutil
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "submission/LoadWise-Rover.mp4"
MANIFEST = MASTER.with_suffix(".json")
RACK = "results/qnx_curved_replicates/comparison.json"
MOTION = "results/robot_motion/pose-audit.json"
TURN = "results/takeover/pair.json"
LOSS = "results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json"
SEARCH = "results/operator/20261123T095228Z_17fc829d/"
REPLAY = "results/operator/20261123T113526Z_3346f200/"
STRESS = "results/rollover_validation/summary.json"
NEW_CAPTION = ("Only the offset rack rolled in this host stress test. Halving the physics step "
               "moved its sixty-degree crossing by twenty milliseconds.")

# The source manifest identifies each chapter, its clip length and original English narration.
# Route-chart screenshots, physical pose replays, and recorded console output have distinct labels.
EDITS = (
    (3, "QNX pose replay", "The delivery", "30 kg", "rigid cargo", "4.96 s", "low-rack docking", MOTION),
    (4, "Recorded comparison", "Rack geometry", "48 kg", "combined mass", "13 cm", "lateral rack shift", "sim/profiles.json"),
    (None, "Host reference", "Rollover trial", "12 runs", "fresh Gazebo worlds", "0.5 ms", "finer physics step", STRESS),
    (5, "Recorded terminal", "Native QNX", "QNX 8.0", "x86-64 guest", "C++17", "motion governor", "results/robot_motion/live-terminal.json"),
    (7, "QNX / Gazebo replay", "Turn entry", "5.98 s", "adaptive docking", "6.60 s", "fixed docking", RACK),
    (8, "Recorded comparison", "Paired trials", "18 / 18", "governed dockings", "1.66 s", "low-rack median gain", RACK),
    (9, "Recorded comparison", "Offset rack", "0.06 s", "median time saved", "0.08 s", "lost in one block", RACK),
    (10, "Recorded diagnostics", "Braking demand", "401", "stop-bound samples", "296", "turn-bound samples", "results/docking_diagnostics/diagnostics.json"),
    (11, "Recorded diagnostics", "Blocked IPC", "101 ms", "guest elapsed time", "QNX IPC", "reply-blocked client", "results/qnx_native/trial04/proof.json"),
    (12, "QNX / Gazebo replay", "Producer loss", "77 ms", "host expiry from request", "Host brake", "physics kept advancing", LOSS),
    (0, "QNX pose replay", "Delayed takeover", "40 ms", "switch-time difference", "30 kg", "same offset rack", TURN),
    (1, "QNX pose replay", "Docks or rolls", "2.04 s", "early switch", "2.08 s", "late switch", TURN),
    (2, "Recorded sensitivity", "Middle case", "1 ms", "host repeat step", "2 ms", "native trial step", "results/takeover/sensitivity_1ms/sensitivity.json"),
    (13, "Host reference", "Failure search", "Collision", "physical predicate", "1D plant", "finite braking", SEARCH+"campaign.json"),
    (14, "Host reference", "Reduce events", "Same fault", "retain collision", "All tries", "recorded", SEARCH+"reduction.json"),
    (15, "Host reference", "Replay the case", "3 policies", "own trajectories", "Collision", "reproduced", REPLAY+"campaign.json"),
    (16, "Recorded evidence", "Export a run", "Run ID", "state to command", "SHA-256", "evidence identity", "results/console_acceptance/native/export.json"),
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


FILM = "submission/Core-Trials.mp4"
CAPTIONS = "submission/Core-Trials.srt"
RECEIPT = "results/core-film/receipt.json"


def verify_assets(read, movie_duration):
    """Read either checkout or ZIP members. Read the runtime from the actual MP4 header."""
    record = json.loads(read(RECEIPT))
    manifest = read("submission/LoadWise-Rover.json")
    source = json.loads(manifest)
    movie = read(FILM)
    def lf_sha(data):
        return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
    if (record["movie_sha256"] != hashlib.sha256(movie).hexdigest()
            or record["source_sha256"] != hashlib.sha256(read("submission/LoadWise-Rover.mp4")).hexdigest()
            or record["source_manifest_sha256_lf"] != lf_sha(manifest)):
        raise ValueError("Edited film, source film, or source manifest differs")
    elapsed = 0
    captions = []
    for i, (cut, edit) in enumerate(zip(record["cuts"], EDITS, strict=True)):
        scene, mode, title, *_, evidence = edit
        length = 9 if scene is None else source["scenes"][scene]["seconds"]
        spoken = NEW_CAPTION if scene is None else source["captions"][scene]
        source_start = 0 if scene is None else sum(s["seconds"] for s in source["scenes"][:scene])
        extent = None if scene is None else [source_start, source_start+length]
        if (cut["source_range_s"] != extent or cut["output_range_s"] != [elapsed, elapsed+length]
                or cut["source_scene"] != scene or cut["mode"] != mode or cut["title"] != title
                or cut["source"] != (STRESS if scene is None else "submission/LoadWise-Rover.mp4")
                or cut["evidence"] != evidence or cut["evidence_sha256_lf"] != lf_sha(read(evidence))
                or cut["narration"] != spoken):
            raise ValueError(f"Evidence or timecode differs in {title}")
        captions.append(f"{i+1}\n{stamp(elapsed)} --> {stamp(elapsed+length)}\n"+textwrap.fill(spoken,68))
        elapsed += length
    if read(CAPTIONS).decode("utf8").replace("\r\n","\n") != "\n\n".join(captions)+"\n":
        raise ValueError("Captions differ from the cut")
    metadata = record["probe"]["format"]
    if (not 160 <= elapsed <= 170 or movie_duration(movie) != elapsed
            or float(metadata["duration"]) != elapsed or int(metadata["size"]) != len(movie)):
        raise ValueError("Runtime or published size differs")
    for r in json.loads(read(STRESS))["records"]:
        trace=read("results/rollover_validation/"+r["id"]+".csv.gz")
        if hashlib.sha256(gzip.decompress(trace)).hexdigest() != r["csv_sha256"]:
            raise ValueError("Physics chart trial digest differs")
    return elapsed


def label(x, y, message, size=21, color="#e8f2f0", weight=400):
    return (f'<text x="{x}" y="{y}" font-family="Segoe UI, sans-serif" font-size="{size}" '
            f'fill="{color}" font-weight="{weight}">{html.escape(message)}</text>')


def svg(width, height, components):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">' +
            "".join(components) + "</svg>")


def overlay(edit, start):
    _, mode, title, left, left_caption, right, right_caption, path = edit
    parts = ['<rect width="1536" height="44" fill="#14272a"/>',
             '<rect x="1280" y="44" width="256" height="820" fill="#14272a"/>',
             '<path d="M1280 94H1536 M1302 450H1510" stroke="#456063"/>',
             label(26,30,"LoadWise Rover",25,weight=600),
             label(248,29,"Four-wheel cargo trials",19,"#bfd1cd"),
             label(1301,30,f"{start//60}:{start%60:02d}",19,"#b7cbc8"),
             label(1302,78,mode,20,"#91dfc8",600),label(1302,148,title,24,weight=600),
             label(1302,242,left,32,weight=600),label(1302,276,left_caption,17,"#c4d5d1"),
             label(1302,356,right,32,weight=600),label(1302,390,right_caption,17,"#c4d5d1"),
             label(1302,512,"Evidence file",18,"#99afa9")]
    # Preserve every character of the real path, even when an identifier spans two lines.
    for i,line in enumerate(textwrap.wrap(path,22,break_long_words=True,break_on_hyphens=False)):
        parts.append(label(1302,555+i*24,line,15,"#ecf4ee"))
    return svg(1536,864,parts)


def chart():
    base = ROOT/STRESS
    summary = json.loads(base.read_text(encoding="utf8"))
    if summary["gate"]["status"] != "PASS" or len(summary["records"]) != 12:
        raise ValueError("Review the narration against the current stress experiment")
    parts = ['<rect width="1280" height="820" fill="#f4f5ef"/>',
             label(60,70,"Moving the raised rack 13 cm sideways",43,"#152d32",600),
             label(60,117,"Measured body angle during a 1.775 m/s turn request",26,"#365259"),
             label(84,186,"Absolute roll or pitch (degrees)",20,"#335257")]
    x0, x1, y0, y1 = 115, 958, 580, 218
    for deg in (0,30,60,90):
        y = y0 - (y0-y1)*deg/100
        parts.extend([f'<path d="M{x0} {y}H{x1}" stroke="{("#a65137" if deg==60 else "#c6d4cd")}" stroke-dasharray="5 4"/>',
                      label(71, y+6, str(deg),18,"#465956")])
    for t in range(6):
        parts.append(label(x0+(x1-x0)*t/5.6-4,y0+30,str(t),18,"#465956"))
    parts.extend([label(432,652,"Gazebo simulation time (s)",20,"#335257"),
                  label(974,373,"60° criterion",18,"#974428",600)])
    colors = {"low_centered":"#0a6b57","raised_centered":"#3882a3","raised_offset":"#ab4e2d"}
    # A dash distinguishes the profiles whose measured angles coincide at this scale.
    for profile, color in colors.items():
        record = next(r for r in summary["records"] if r["profile"]==profile and r["dt_s"]==0.0005 and r["repeat"]==1)
        data = gzip.decompress((base.parent/(record["id"]+".csv.gz")).read_bytes())
        if hashlib.sha256(data).hexdigest() != record["csv_sha256"]:
            raise ValueError("Stress trace digest differs")
        points = [(float(r["time_s"]), max(abs(float(r["roll_deg"])),abs(float(r["pitch_deg"]))))
                  for r in csv.DictReader(data.decode("utf8").splitlines())]
        path = " ".join(f"{x0+(x1-x0)*t/5.6:.2f},{y0-(y0-y1)*value/100:.2f}" for t,value in points)
        dash = ' stroke-dasharray="7 7"' if profile=="raised_centered" else ""
        parts.append(f'<polyline fill="none" points="{path}" stroke="{color}" stroke-width="4"{dash}/>')
    parts.extend([label(760,211,"Raised / offset",21,colors["raised_offset"],600),
                  label(786,561,"Both centered",20,"#264c59",600),
                  label(974,238,"3.56 s",32,"#743820",600), label(974,268,"first crossing",18,"#545e5b"),
                  '<rect y="720" width="1280" height="100" fill="#142f32"/>'])
    for i,line in enumerate(textwrap.wrap(NEW_CAPTION,99)):
        parts.append(label(40,760+i*31,line,23,"white"))
    return svg(1280,820,parts)


def stamp(s):
    return f"00:{s//60:02d}:{s%60:02d},000"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true",help="Verify published files with standard Python")
    p.add_argument("--ffmpeg",type=Path)
    p.add_argument("--work",type=Path,help="Empty scratch directory")
    p.add_argument("--out",type=Path,help="New output directory for film and evidence")
    args=p.parse_args()
    if args.check:
        from package_submission import video_duration
        elapsed=verify_assets(lambda path:(ROOT/path).read_bytes(),video_duration)
        print(f"{elapsed} seconds and {len(EDITS)} cuts verified against movie, captions and physical evidence.")
        return
    if not all((args.ffmpeg,args.work,args.out)):
        p.error("Supply --ffmpeg, --work and --out to render")
    ff=args.ffmpeg.resolve()
    probe=ff.with_name("ffprobe"+ff.suffix)
    work,out=args.work.resolve(),args.out.resolve()
    for folder in (work,out):
        folder.mkdir(parents=True,exist_ok=True)
        if any(folder.iterdir()): p.error("Use empty output and work directories")
    source=json.loads(MANIFEST.read_bytes())
    if digest(MASTER)!=source["sha256"]:
        raise ValueError("Source film digest mismatch")
    starts=[]
    for index,scene in enumerate(source["scenes"]):
        starts.append(0 if index==0 else starts[-1]+source["scenes"][index-1]["seconds"])
    caption_capture=dict(scenes=[dict(seconds=9,caption=NEW_CAPTION)])
    (work/"capture.json").write_text(json.dumps(caption_capture),encoding="utf8")
    ps=shutil.which("pwsh") or shutil.which("powershell")
    subprocess.run([ps,"-NoProfile","-NonInteractive","-File",str(ROOT/"operator_ui/narrate.ps1"),
                    "-Capture",str(work)],check=True)
    (work/"chart.svg").write_text(chart(),encoding="utf8")
    common=[str(ff),"-hide_banner","-loglevel","error","-n","-filter_threads","2","-filter_complex_threads","2"]
    def encode(*flags):
        subprocess.run(common+list(flags),cwd=work,check=True)
    elapsed=0
    cuts=[]
    for i,edit in enumerate(EDITS):
        scene,mode,title,*_,evidence=edit
        media_duration=9 if scene is None else source["scenes"][scene]["seconds"]
        caption=NEW_CAPTION if scene is None else source["captions"][scene]
        (work/"overlay.svg").write_text(overlay(edit,elapsed),encoding="utf8")
        if scene is None:
            inputs=["-loop","1","-framerate","24","-i","chart.svg","-i","overlay.svg","-i","speech-00.wav"]
            audio=["-map","2:a","-af","apad"]
        else:
            inputs=["-ss",str(starts[scene]),"-i",str(MASTER),"-i","overlay.svg"]
            audio=["-map","0:a"]
        encode(*inputs,"-filter_complex",
               "[0:v]pad=1536:864:0:44:color=0x14272a[base];[base][1:v]overlay=format=auto,format=yuv420p[v]",
               "-map","[v]",*audio,"-t",str(media_duration),"-r","24","-c:v","libx264","-threads","4",
               "-crf","20","-preset","veryfast","-c:a","pcm_s16le","-ac","1","-ar","22050",f"clip-{i:02d}.mkv")
        cuts.append(dict(title=title,mode=mode,output_range_s=[elapsed,elapsed+media_duration],
                         source="submission/LoadWise-Rover.mp4" if scene is not None else STRESS,
                         source_range_s=[starts[scene],starts[scene]+media_duration] if scene is not None else None,
                         source_scene=scene,evidence=evidence,evidence_sha256_lf=text_digest(ROOT/evidence),narration=caption))
        elapsed+=media_duration
        print(f"{i+1}/{len(EDITS)} {title}",flush=True)
    (work/"cut.ffconcat").write_text("\n".join(["ffconcat version 1.0"]+
        [f"file 'clip-{i:02d}.mkv'\nduration {r['output_range_s'][1]-r['output_range_s'][0]}" for i,r in enumerate(cuts)])+"\n")
    movie=out/"Core-Trials.mp4"
    encode("-f","concat","-safe","1","-i","cut.ffconcat","-c:v","copy","-c:a","aac","-b:a","96k",
           "-t",str(elapsed),"-movflags","+faststart",str(movie))
    inspected=json.loads(subprocess.check_output([str(probe),"-v","error","-show_entries",
        "format=duration,size:stream=codec_name,codec_type,width,height,channels,avg_frame_rate","-of","json",str(movie)]))
    if not 160<=elapsed<=170 or abs(float(inspected["format"]["duration"])-elapsed)>.05:
        raise ValueError("Unexpected export duration")
    encode("-i",str(movie),"-f","null","-")
    srt="\n\n".join(f"{i+1}\n{stamp(r['output_range_s'][0])} --> {stamp(r['output_range_s'][1])}\n"
                    +textwrap.fill(r["narration"],68) for i,r in enumerate(cuts))+"\n"
    (out/"Core-Trials.srt").write_text(srt,encoding="utf8")
    (out/"narration.md").write_text("# Core trials narration\n\n"+"\n\n".join(
        f"**{r['output_range_s'][0]//60}:{r['output_range_s'][0]%60:02d} · {r['title']}**  \n{r['narration']}"
        for r in cuts)+"\n",encoding="utf8")
    info=dict(modes="Recorded trial footage, physical measurements and archived target execution",
              ffmpeg=subprocess.check_output([str(ff),"-version"],text=True).splitlines()[0],source_sha256=digest(MASTER),
              source_manifest_sha256_lf=text_digest(MANIFEST),movie_sha256=digest(movie),probe=inspected,cuts=cuts)
    (out/"receipt.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
