"""Compare the same encoded shutters on baseline and finish. CPU-only."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent


def digest(path, normalize=False):
    data = path.read_bytes()
    return hashlib.sha256(data.replace(b"\r\n",b"\n") if normalize else data).hexdigest()


def analysis(folder, reference, bay, ffmpeg):
    receipt = json.loads((folder / "camera.json").read_bytes())
    assert (receipt["sources"], receipt["frames"]) == (reference["sources"], reference["frames"])
    frames = receipt["frames"]
    command = [str(ffmpeg), "-v", "error", "-i", str(folder / f"front-{bay}.mp4"),
               "-vf", "scale=960:540:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    pose_index = 0 if bay == "a" else 345
    panel = None
    times = {"approach":[], "lift":[]}
    previous = None
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        for index, frame in enumerate(frames):
            pixels = proc.stdout.read(960*540*3)
            assert len(pixels) == 960*540*3
            rgb = np.frombuffer(pixels, np.uint8).reshape(540,960,3)
            if index == pose_index:
                panel = frame, Image.fromarray(rgb).copy()
            # Bare slab centre. Exclude target pallet, labels, tines and dock wall in both lanes.
            gray = rgb[278:342,385:572].astype(np.float32) @ [.2126,.7152,.0722]
            if 36 <= index <= 62 or 98 <= index <= 111:
                key = "approach" if index <= 62 else "lift"
                assert frame[bay]["phase"] == key.upper()
                hf = (np.abs(np.diff(gray,axis=0)).mean()+np.abs(np.diff(gray,axis=1)).mean()) / 2
                times[key].append([gray.mean(),hf,np.abs(gray-previous).mean(),abs(frame[bay]["measured_mps"])])
            previous = gray
        assert not proc.stdout.read(1) and proc.wait() == 0
    metrics = {}
    for key, values in times.items():
        mean = np.mean(values,axis=0)
        metrics[key] = dict(mean_luma=round(mean[0],3),spatial_neighbor_luma_delta=round(mean[1],3),
                            consecutive_shutter_luma_delta=round(mean[2],3),mean_abs_speed_mps=round(mean[3],6))
    return metrics, panel


def registration(folder):
    receipt=json.loads((folder/"camera.json").read_bytes())
    views={}
    for bay, view in receipt["views"].items():
        actual=digest(folder/view["file"])
        if actual!=view["sha256"]:
            raise ValueError("Input film failed SHA-256 verification")
        views[bay]=actual
    return dict(camera_receipt_sha256=digest(folder/"camera.json"),videos_sha256=views,
                optical_sources_sha256_lf=receipt["source_code_sha256_lf"],input_assets_sha256=receipt["assets"])


def main():
    parser = argparse.ArgumentParser()
    for name in ("baseline","candidate","out","ffmpeg"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    reference=json.loads((args.baseline/"camera.json").read_bytes())
    result=dict(run_id=reference["run_id"],decode_size=[960,540],crop_xyxy=[385,278,572,342],
                approach_indices=[36,62],lift_indices=[98,111],mean_luma_scale=[0,255],measurements={})
    result.update(schema="loadwise-twin-optics-comparison/1",frames_per_lens=reference["frame_count"],
                  decode_timebase_hz=reference["fps"],baseline=registration(args.baseline),
                  candidate=registration(args.candidate),native_inputs_sha256=reference["sources"],
                  metrics_scope="Mean spatial and temporal neighbour luminance differences over a fixed patch of bare slab in decoded H.264, not a frame rate, stability measure or sensor measurement.",
                  renderer=reference["renderer"],gpu=reference["gpu"],encoder=reference["encoder"],
                  analysis_sha256_lf=digest(Path(__file__),True),earlier_capture_sha256_lf=digest(HERE/"earlier_capture.py",True),
                  reproduce=[
                      "Use two clean copies of the repository containing the matching optical_sources_sha256_lf and input_assets_sha256 files listed for each pass.",
                      "In the earlier copy only, install earlier_capture.py as isaac_bridge/capture_twin_front.py. Check its LF-normalized digest against baseline.optical_sources_sha256_lf.",
                      "In each copy run Isaac Sim 6.2 python -m isaac_bridge.capture_twin_front --out <unused capture directory> --ffmpeg <ffmpeg executable>. The native trial is used offline.",
                      "With NumPy and Pillow installed, run python compare.py --baseline <original capture directory> --candidate <revised capture directory> --out <comparison directory> --ffmpeg <ffmpeg executable>.",
                      "Hashes identify these specific recordings. GPU and encoder revisions can change recaptured pixels."])
    assert result["earlier_capture_sha256_lf"]==result["baseline"]["optical_sources_sha256_lf"]["isaac_bridge/capture_twin_front.py"]
    sheet=Image.new("RGB",(1952,1260),(22,28,30))
    draw=ImageDraw.Draw(sheet)
    font=HERE.parents[3]/"operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf"
    head=ImageFont.truetype(str(font),36)
    small=ImageFont.truetype(str(font),24)
    for col,title in enumerate(("Earlier material pass","Revised receiving aisle")):
        draw.text((10+col*976,5),title,font=head,fill=(241,242,231))
    for row,bay in enumerate(("a","b")):
        for col,(key,folder) in enumerate((("baseline",args.baseline),("candidate",args.candidate))):
            metrics,(frame,img)=analysis(folder,reference,bay,args.ffmpeg)
            result["measurements"].setdefault(bay,{})[key]=metrics
            x,y=8+col*976,62+row*602
            sheet.paste(img,(x,y))
            caption=f"Forklift {bay.upper()}    |    {frame[bay]['phase'].lower()}    |    {frame['time_s']:.2f} s    |    native sample {frame['seq']}"
            draw.text((x+4,y+548),caption,fill=(213,222,221),font=small)
    still=args.out/"matched-receiving-aisle.jpg"
    sheet.save(still,quality=90,optimize=True)
    result["comparison_still"]=dict(file=still.name,sha256=digest(still),decode_indices={"a":0,"b":345})
    data=json.dumps(result,indent=2,allow_nan=False)+"\n"
    (args.out/"optical-comparison.json").write_text(data,encoding="utf-8")
    print(data)


if __name__=="__main__":
    main()
