"""Sample device-wide NVIDIA counters while filming, independently from the renderer."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import time


def watch(folder,log):
    start=time.monotonic();samples=[]
    shutter=folder/"passage-camera.json"
    while time.monotonic()-start<900:
        line=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=memory.used,utilization.gpu,power.draw",
                                      "--format=csv,noheader,nounits"],text=True).strip().split(",")
        progress=re.findall(r"Passage source frame (\d+) of",log.read_text(errors="replace"))
        samples.append(dict(unix_s=time.time(),wall_s=round(time.monotonic()-start,4),device_mib=int(line[0]),
                            gpu_percent=int(line[1]),watts=float(line[2]),last_progress_index=int(progress[-1]) if progress else None))
        if shutter.exists():break
        if "Traceback (most recent call last)" in log.read_text(errors="replace"):raise RuntimeError("Capture failed")
        time.sleep(1.)
    else:raise TimeoutError("No final movie receipt in 15 minutes")
    movie=json.loads(shutter.read_bytes())
    output=folder/movie["file"];end=output.stat().st_mtime;first=(folder/"passage-inspect-000.jpg").stat().st_mtime
    observed=[s for s in samples if first<=s["unix_s"]<=end]
    if len(observed)<2:raise ValueError("Insufficient in-film device samples")
    report=dict(schema="loadwise-packing-render-performance/1",source_run=movie["run_id"],camera_sha256=hashlib.sha256(shutter.read_bytes()).hexdigest(),
                video_sha256=movie["sha256"],scope="Device-wide sampled counters during offline path tracing; rendering is independent of physics time.",
                first_rgb_write_to_encoded_file_s=end-first,frames_after_first=movie["frame_count"]-1,
                achieved_frames_per_wall_s=(movie["frame_count"]-1)/(end-first),samples_during_motion=len(observed),
                max_sampled_device_mib=max(s["device_mib"] for s in observed),
                median_sampled_gpu_percent=statistics.median(s["gpu_percent"] for s in observed),
                peak_sampled_watts=max(s["watts"] for s in observed),samples=samples)
    (folder/"render-performance.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="samples"},indent=2))


def contact_sheet(folder,ffmpeg):
    from PIL import Image,ImageDraw,ImageFont
    receipt=json.loads((folder/"passage-camera.json").read_bytes())
    picks=[(0,"Approach behind the wall"),(54,"Front enters the doorway"),(80,"First wheel at the cable cover"),
           (136,"Ascending the receiving deck"),(163,"Transfer passes the staging row"),(218,"Transfer settled at destination")]
    w,h=640,360
    expression="+".join("eq(n\\,"+str(i)+")" for i,_ in picks)
    pixels=subprocess.check_output([str(ffmpeg),"-v","error","-i",str(folder/receipt["file"]),
            "-vf",f"select={expression},scale={w}:{h}","-fps_mode","passthrough","-f","rawvideo","-pix_fmt","rgb24","-"])
    sheet=Image.new("RGB",(3*w,2*(h+46)),(23,33,36))
    draw=ImageDraw.Draw(sheet);font=ImageFont.load_default(size=17);witness=[]
    stride=w*h*3
    if len(pixels)!=len(picks)*stride:raise ValueError("Expected six actual decoded camera frames")
    for j,(i,label) in enumerate(picks):
        stamp=receipt["frames"][i];left,top=(j%3)*w,(j//3)*(h+46)
        rgb=pixels[j*stride:(j+1)*stride]
        sheet.paste(Image.frombytes("RGB",(w,h),rgb),(left,top))
        draw.text((left+12,top+h+12),f"{stamp['time_s']:.2f} s   {label}",fill=(231,236,227),font=font)
        witness.append(dict(index=i,time_s=stamp["time_s"],tick=stamp["tick"],pose_sha256=stamp["pose_sha256"],
                            decoded_rgb_sha256=hashlib.sha256(rgb).hexdigest()))
    out=folder/"contact-sheet.jpg";sheet.save(out,quality=94,subsampling=0)
    (folder/"contact-sheet.json").write_text(json.dumps(dict(file=out.name,sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
        video_sha256=receipt["sha256"],run_id=receipt["run_id"],frames=witness),indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("folder",type=Path);p.add_argument("log",type=Path,nargs="?")
    p.add_argument("--sheet",type=Path,metavar="FFMPEG",help="Build and bind a six-exposure contact sheet from the decoded camera movie")
    a=p.parse_args()
    if a.sheet:contact_sheet(a.folder,a.sheet)
    elif a.log:watch(a.folder,a.log)
    else:p.error("Supply the renderer log to monitor, or --sheet with an FFmpeg executable")
