"""Compare two sets of browser exports without running Kit or altering originals.

Regenerating textures in new browser sessions can change canvas pixels. Compare
the entire JSON first, and retain the raw digests and every texture delta.
"""
import base64
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    raw = path.read_bytes()
    return digest(raw), json.loads(gzip.decompress(raw))


def decode(value):
    return Image.open(io.BytesIO(base64.b64decode(value))).convert("RGBA")


def compare(archived, fresh, shots):
    report = []
    for key in ("pick", "lower", "handoff", "run", "west"):
        name = key + ".json.gz"
        old, left = read(archived / name)
        new, right = read(fresh / name)
        capture = json.loads((shots / key / "manifest.json").read_bytes())
        if old != capture["export_sha256"] or left["relay"] != capture["pose"]:
            raise ValueError(f"{key} did not supply the original renderer")
        a = left.pop("materials")
        b = right.pop("materials")
        if left != right:
            raise ValueError(f"{key} scene, inputs, geometry or pose changed")
        changes = []
        for i, (first, second) in enumerate(zip(a, b, strict=True)):
            if first == second:
                continue
            original = first.pop("map")
            rebuilt = second.pop("map")
            if first != second:
                raise ValueError(f"{key} material properties changed at index {i}")
            x, y = decode(original), decode(rebuilt)
            if x.size != y.size:
                raise ValueError(f"{key} texture dimensions changed at index {i}")
            delta = ImageChops.difference(x, y)
            changes.append(dict(index=i, material=first["name"], size_px=x.size,
                                sha256_rgba=[digest(p.tobytes()) for p in (x, y)],
                                differing_components_rgba=[sum(c.histogram()[1:]) for c in delta.split()],
                                peak_change_rgba=[hi for _, hi in delta.getextrema()]))
        report.append(dict(view=key, time_s=left["relay"]["elapsed_s"],
                           archived_sha256=old, rebuilt_sha256=new, byte_identical=old == new,
                           identical_pose_and_geometry=True, material_count=len(a),
                           changes=changes))
    return report


if __name__ == "__main__":
    source, rebuild, shot_info, output = map(Path, sys.argv[1:])
    comparison = compare(source, rebuild, shot_info)
    with output.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(comparison, f, indent=2)
        f.write("\n")
    for item in comparison:
        print(item["view"], item["byte_identical"], item["changes"])
