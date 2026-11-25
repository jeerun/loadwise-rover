"""Check decoded Scout colors in every image and compare the held specimen with its master photograph."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess


WIDTH, HEIGHT = 320, 180
FRAME_BYTES = WIDTH*HEIGHT*3


def command(encoder, asset, one=False):
    args = [str(encoder), "-v", "error", "-i", str(asset), "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area"]
    if one:
        args.extend(["-frames:v", "1"])
    return args+["-f","rawvideo","-pix_fmt","rgb24","pipe:1"]


def verify(folder, encoder):
    if not __debug__:
        raise RuntimeError("Enable Python assertions for validation")
    info = json.loads((folder/"media.json").read_bytes())
    movie, photo = info["movie"],info["photo"]
    for asset in (movie,photo):
        assert hashlib.sha256((folder/asset["file"]).read_bytes()).hexdigest()==asset["sha256"]
    poster = subprocess.check_output(command(encoder,folder/photo["file"],one=True))
    assert len(poster)==FRAME_BYTES
    visibility=info["scene"]["specimen_visibility"]
    a,b=visibility["projected_box_xy"]
    sx,sy=WIDTH/photo["width"],HEIGHT/photo["height"]
    box=[(y*WIDTH+x)*3 for y in range(int(a[1]*sy),int(b[1]*sy)+1)
         for x in range(int(a[0]*sx),int(b[0]*sx)+1)]
    # The authored specimen has ochre paint. Use its own photographed orange
    # pixels as the held-frame reference, independently of the marker pass.
    sample=[i for i in box if poster[i]-poster[i+1]>28 and poster[i+1]-poster[i+2]>20]
    assert len(sample)>=20, "Insufficient colored pixels on the independent specimen"
    hero_index=photo["seq"]-movie["first_seq"]
    worst=0.
    error=None
    n=0
    with subprocess.Popen(command(encoder,folder/movie["file"]),stdout=subprocess.PIPE) as process:
        while True:
            image=process.stdout.read(FRAME_BYTES)
            if not image:
                break
            assert len(image)==FRAME_BYTES
            marker=sum(r>125 and b>125 and r-g>45 and b-g>45
                       for r,g,b in zip(image[::3],image[1::3],image[2::3]))/(WIDTH*HEIGHT)
            worst=max(marker,worst)
            assert marker<=.0005, f"Decoded frame {n} contains {marker:.3%} diagnostic magenta"
            if n==hero_index:
                error=[median(abs(image[i+c]-poster[i+c]) for i in sample) for c in range(3)]
            n+=1
        assert process.wait()==0
    assert n==movie["frames"] and error is not None and max(error)<=18
    return dict(run_id=info["run_id"],frames_decoded=n,maximum_magenta_fraction=worst,
                reference_pixels=len(sample),reference_seq=photo["seq"],median_abs_error_rgb=error)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--ffmpeg",type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(verify(args.folder,args.ffmpeg),indent=2))
