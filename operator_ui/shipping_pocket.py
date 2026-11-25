"""Draw the front elevation of bay B4 from the two archived native pickup trials."""
import csv
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET


RAW = Path(__file__).resolve().parents[1]/"results/endurance-v2/shipping-pallet-pick"


def field(node, name, default):
    return tuple(map(float, node.findtext(name, default).split()))


def require(ok, why):
    if not ok:
        raise ValueError(why)


def corners(part, link_pose):
    # Transform local SDF box vertices by the archived link quaternion (x, y, z, w).
    ox, oy, oz, *rotation = field(part, "pose", "0 0 0 0 0 0")
    require(rotation == [0., 0., 0.], "Unsupported collision orientation")
    size = field(part, "geometry/box/size", "")
    bx, by, bz, qx, qy, qz, qw = link_pose
    require(abs(qx*qx+qy*qy+qz*qz+qw*qw-1.) < 1e-5, "Invalid link quaternion")
    result = []
    for signs in itertools.product((-.5, .5), repeat=3):
        x, y, z = (a+b*s for a,b,s in zip((ox,oy,oz), size, signs, strict=True))
        tx, ty, tz = 2*(qy*z-qz*y), 2*(qz*x-qx*z), 2*(qx*y-qy*x)
        result.append((bx+x+qw*tx+qy*tz-qz*ty,
                       by+y+qw*ty+qz*tx-qx*tz,
                       bz+z+qw*tz+qx*ty-qy*tx))
    return result


def hull(points):
    # Monotone chain of a box projected onto factory X/Z.
    ordered = sorted({(p[0], p[2]) for p in points})
    def half(sequence):
        out = []
        for x, z in sequence:
            while len(out) > 1:
                a, b = out[-2:]
                if (b[0]-a[0])*(z-a[1])-(b[1]-a[1])*(x-a[0]) > 0:
                    break
                out.pop()
            out.append((x,z))
        return out
    return half(ordered)[:-1]+half(reversed(ordered))[:-1]


def elevation(folder, palleted):
    trial = json.loads((folder/"trial.json").read_bytes())
    for name in ("world.sdf", "trace.csv", "poses.json.gz", "native.json", "wire.json.gz"):
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest() == trial["files"][name],
                "Unregistered pocket drawing input "+name)
    require(trial["slot"] == "F-N1-L1-B4" and trial["mode"] == "QNX", "Wrong bay or target")
    with (folder/"trace.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    wanted = "APPROACH" if palleted else "CLEARANCE_HOLD"
    row = next(r for r in reversed(rows) if r["phase"] == wanted)
    poses = json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    frame = poses["frames"][int(row["seq"])-1]
    require(frame["seq"] == int(row["seq"]) and frame["time_s"] == float(row["time_s"])
            and poses["run_id"] == trial["run_id"], "Pocket view and command samples differ")
    models = ET.parse(folder/"world.sdf").getroot().find("world")
    rack = models.find("model[@name='donor']")
    x, y, z, *angles = field(rack, "pose", "0 0 0 0 0 0")
    require(angles == [0.,0.,0.] and not any(field(rack.find("link"),"pose","0 0 0 0 0 0")),
            "Unsupported rack rotation or link offset")
    rack_pose = (x,y,z,0,0,0,1)
    def shape(model, link, collision):
        node = models.find(f"model[@name='{model}']/link[@name='{link}']/collision[@name='{collision}']")
        pose = rack_pose if model == "donor" else frame["poses"][model][poses["link_order"][model].index(link)]
        return corners(node, pose)
    beam = shape("donor","shelf","beam_front_L1")
    board = shape("donor","shelf","board_L1")
    box = shape("selected_carton","parcel","box")
    parts = [(beam,"#df753d"), (board,"#a88b69")]
    if palleted:
        deck = shape("pallet","load","deck")
        for part in ("runner_left","runner_center","runner_right","deck"):
            parts.append((shape("pallet","load",part),"#d7b580"))
        for part in ("tine_left","tine_right"):
            tine = shape("rover","fork",part)
            require(max(p[1] for p in tine) > min(p[1] for p in deck)+.20,
                    "Tine projection lies outside the pallet entry")
            parts.append((tine,"#82c6d1"))
    parts.append((box,"#bf9d76"))
    mid = sum(p[0] for p in box)/len(box)
    top = max(p[2] for p in board)
    def coord(point):
        x,z = point
        return f"{175+(x-mid)*405:.2f},{115-(z-top)*405:.2f}"
    polygons = "".join('<polygon points="'+" ".join(map(coord,hull(points)))+f'" fill="{color}" '
                       'stroke="#27332e" stroke-width="1"/>' for points,color in parts)
    label = "Tines inside the pallet pockets" if palleted else "Bare carton resting on the shelf"
    return (f'<figure style="margin:0;min-width:0"><svg viewBox="0 0 350 140" width="350" '
            f'style="width:100%;height:auto;display:block;overflow:hidden" role="img" aria-label="{label}">'
            f'<title>{label}</title><rect width="350" height="140" fill="#25332e"/>{polygons}</svg>'
            f'<figcaption style="margin:5px 0">{label} · {frame["time_s"]:.2f} s</figcaption></figure>')


def render():
    """HTML fragment for the B4 card. Paths, commands and outlines come from the same trials as the desk."""
    return ('<section aria-label="Fork entry geometry"><h3>How the forks enter</h3>'
            '<p>Front elevation of the lowest shelf, cropped at the carton base. Blue marks the steel tines. '
            'The orange rack beam stays fixed in both trials.</p>'
            '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:12px">'
            + elevation(RAW/"native",True) + elevation(RAW/"native-bare",False) + '</div></section>')
