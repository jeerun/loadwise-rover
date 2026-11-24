"""Restore the original, hash-checked warehouse textures and forklift skin for RTX capture."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def restore(path,raw,expected):
    if hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError(f"Source differs from its original optical receipt: {path.name}")
    if path.exists():
        if path.read_bytes()!=raw:
            raise ValueError(f"Different work already exists at {path}. Choose a separate cache.")
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(raw)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames",type=Path,default=ROOT/"build/final-studio-frames")
    parser.add_argument("--textures",type=Path,default=ROOT/"build/industrial-textures")
    args=parser.parse_args()
    shots=json.loads((ROOT/"results/vehicle-atlas/atlas.json").read_bytes())["shots"]
    frame=next(s for s in shots if s["index"]==7 and s["directory"]=="forklift/qnx-low")
    raw=gzip.decompress((ROOT/"results/lift-height-review/fork-skin-07.json.gz").read_bytes())
    restore(args.frames/"07.json",raw,frame["evaluated_frame_sha256"])
    library=json.loads(gzip.decompress((ROOT/"operator_ui/static/studio-assets.json.gz").read_bytes()))
    textures=json.loads((ROOT/"results/replay-cameras/industrial/gallery.json").read_bytes())["texture_sha256"]
    for key in ("epoxy-srgb","epoxy-roughness","epoxy-normal","plate","consignment"):
        url=library["textures"][key]
        prefix="data:image/png;base64,"
        if not url.startswith(prefix):
            raise ValueError(f"Unexpected texture representation {key}")
        restore(args.textures/(key+".png"),base64.b64decode(url[len(prefix):],validate=True),textures[key+".png"])
    print("Verified one evaluated vehicle skin and five original warehouse textures.")


if __name__=="__main__":
    main()
