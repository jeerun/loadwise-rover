"""Synchronize two Isaac-rendered Gazebo recordings without blending or retiming poses."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.endurance_records import digest, require

ART=ROOT/"results/endurance-review"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg",type=Path,required=True)
    args=parser.parse_args()
    media=json.loads((ART/"media.json").read_bytes())
    left,right=(media["movies"][k] for k in ("adaptive_crossing","nominal_crossing"))
    times=[row["sim_time_s"] for row in left["sequence"]]
    require(times==[row["sim_time_s"] for row in right["sequence"]] and len(times)>1,"Independent clips do not share timestamps")
    require(all(abs(t-times[0]-i/25)<1e-6 for i,t in enumerate(times)),"Non-uniform film clock")
    for clip in (left,right):
        require(digest(ART/Path(clip["file"]).name)==clip["sha256"],"Source movie digest changed")
    corner=ART/"matched.mp4"
    args.ffmpeg=args.ffmpeg.resolve()
    subprocess.run([str(args.ffmpeg),"-hide_banner","-loglevel","error","-y","-i",str(ART/Path(left["file"]).name),
                    "-i",str(ART/Path(right["file"]).name),"-filter_complex",
                    "[0:v]scale=960:540:flags=lanczos[a];[1:v]scale=960:540:flags=lanczos[b];[a][b]hstack=inputs=2[v]",
                    "-map","[v]","-an","-c:v","libx264","-crf","17","-preset","fast","-pix_fmt","yuv420p",
                    "-movflags","+faststart",str(corner)],check=True)
    probe=args.ffmpeg.with_name("ffprobe"+args.ffmpeg.suffix)
    info=json.loads(subprocess.check_output([str(probe),"-v","error","-select_streams","v:0","-show_entries",
                    "stream=nb_frames,avg_frame_rate,width,height","-of","json",str(corner)]))["streams"][0]
    require(int(info["nb_frames"])==len(times) and info["avg_frame_rate"]=="25/1","Matched encode dropped frames")
    receipt=dict(file=corner.name,sha256=digest(corner),left="raised_offset-adaptive",right="raised_offset-nominal",
                 media_sha256=digest(ART/"media.json"),start_s=times[0],last_s=times[-1],fps=25,frames=len(times),
                 source_sha256=[left["sha256"],right["sha256"]],encoder=info)
    (ART/"matched.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(receipt,indent=2))


if __name__=="__main__":
    main()
