"""Bind each path-traced still to the matching recorded sample and local asset."""
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
ATLAS = ROOT / "results/vehicle-atlas"


def attach(page, cases):
    document = json.loads((ATLAS / "atlas.json").read_bytes())
    if (document["schema"] != "loadwise-vehicle-atlas/1" or document["mode"] != "RECORDED REPLAY"
            or document["resolution"] != [1920, 1080] or document["render_mode"] != "PathTracing"):
        raise ValueError("Expected the original full HD Isaac capture series")
    by_index = {shot["index"]: shot for shot in document["shots"]}
    if set(by_index) != set(range(len(cases))) or len(document["shots"]) != len(cases):
        raise ValueError("The camera series must cover every trial")
    media = []
    for i, case in enumerate(cases):
        shot = by_index[i]
        name = f"{i:02}.jpg"
        if (shot["file"] != name or shot["directory"] != case["directory"] or shot["inputs"] != case["inputs"]
                or shot["run"] != case["run"] or shot["render_mode_setting"] != "PathTracing"):
            raise ValueError(f"Image belongs to a different experiment at index {i}")
        frame = shot["frame"]
        if not 0 <= frame < case["count"]:
            raise ValueError("Unknown sample in camera series")
        stride = 4 + 28 * len(case["links"])
        poses = gzip.decompress(base64.b64decode(case["motion"], validate=True))
        stamp = struct.unpack_from("<f", poses, frame * stride)[0]
        anchor_pos = struct.unpack_from("<3f", poses, frame*stride+4+28*case["links"].index(case["anchor"]))
        if abs(stamp - shot["time_sim_s"]) > 2e-5 or math.dist(anchor_pos,shot["physical"]["anchor_pose_m_xyzw"][:3]) > 2e-5:
            raise ValueError("Camera capture and original rover pose differ")
        photo = (ATLAS / name).read_bytes()
        if hashlib.sha256(photo).hexdigest() != shot["sha256"] or not photo.startswith(b"\xff\xd8"):
            raise ValueError("Changed camera JPEG " + name)
        media.append(dict(index=i,file=name,title=case["title"],frame=frame,camera=shot["camera"],time=shot["time_sim_s"],
                          image="data:image/jpeg;base64," + base64.b64encode(photo).decode("ascii")))
    overlay = '<style>' + (STATIC / "studio_stills.css").read_text(encoding="utf8") + '</style>'
    overlay += '<script type="application/json" id="atlas-shots">' + json.dumps(media,separators=(",",":")).replace("<", "\\u003c") + '</script>'
    overlay += '<script>' + (STATIC / "studio_stills.js").read_text(encoding="utf8") + '</script>'
    return page.replace("</body>",overlay + "</body>")
