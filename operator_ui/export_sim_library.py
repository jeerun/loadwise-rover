"""Export all operator-facing trial families into a single offline, orbitable 3D viewer."""
import argparse
import base64
import io
import gzip
import hashlib
import json
import math
import struct
import sys
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.studio_gallery import attach

STATIC = ROOT / "operator_ui/static"
OUT = ROOT / "submission/Simulation-Library.html"
# Each item identifies its own source. Switches open separate recorded worlds.
CASES = (
    ("Rack and turn", "Low centered · adaptive", "robot_motion/low_centered_adaptive", "base", "Rack-Decision"),
    ("Rack and turn", "Raised offset · adaptive", "robot_motion/raised_offset_adaptive", "base", "Rack-Decision"),
    ("Rack and turn", "Raised offset · rollover", "robot_motion/raised_offset_nominal", "base", "Rack-Decision"),
    ("Control takeover", "Earlier intervention", "takeover-native/earlier_1", "base", "Takeover-Replay"),
    ("Control takeover", "Nominal route", "takeover-native/never", "base", "Takeover-Replay"),
    ("Chicane", "Early steering", "chicane/qnx-early-2ms", "base", "Simulation-Desk"),
    ("Chicane", "Late steering", "chicane/qnx-late-2ms", "base", "Chicane-Challenge"),
    ("Forklift", "Low lift", "forklift/qnx-low", "base", "Forklift-Replay"),
    ("Forklift", "High lift", "forklift/qnx-high", "base", "Forklift-Replay"),
    ("Aisle crossing", "Yield to crossing cart", "crossing/qnx-yield", "base", "Aisle-Crossing"),
    ("Aisle crossing", "Late crossing", "crossing/qnx-late", "base", "Aisle-Crossing"),
    ("Blind corner", "Ordinary approach", "blind-corner/qnx-blind-ordinary", "base", "Blind-Corner"),
    ("Blind corner", "Speed-limited approach", "blind-corner/qnx-blind-zoned", "base", "Blind-Corner"),
    ("Crossing timing", "Delayed departure · ordinary", "timing-sweep/runs/qnx-2ms/m1000-ordinary", "base", "Crossing-Timing"),
    ("Crossing timing", "Delayed departure · limited", "timing-sweep/runs/qnx-2ms/m1000-zoned", "base", "Crossing-Timing"),
    ("Floor trials", "Raised cable seam", "terrain-study/seam-2ms", "base", "Floor-Trials"),
    ("Floor trials", "Ramp", "terrain-study/ramp-2ms", "base", "Floor-Trials"),
    ("Suspension", "Active platforms", "leveling-study/active-2ms", "deck", "Suspension-Lab"),
    ("Suspension", "Locked platforms", "leveling-study/locked-2ms", "deck", "Suspension-Lab"),
    ("Grade", "Uphill", "leveling-climb-native/motion", "deck", "Grade-Drive"),
    ("Grade", "Downhill", "leveling-native/motion", "deck", "Downhill-Drive"),
    ("Scout inspection", "Tight aisle", "scout-transfer/clear-2ms", "scout", "Scout-Transfer"),
    ("Scout inspection", "Obstruction", "scout-floor-course/obstacles-2ms", "body", "Scout-Floor"),
    ("Scout recovery", "Front fall · levers", "scout-balanced/native/fall/front/lever-1ms/motion", "body", "Scout-QNX"),
    ("Scout recovery", "Rear fall · wheels only", "scout-balanced/native/fall/back/wheels-1ms/motion", "body", "Scout-QNX"),
    ("Scout handling", "Pick and place · 2 g", "scout-balanced/native/place/2g-1ms/motion", "body", "Scout-QNX"),
    ("Scout handling", "Pick and place · 4 g", "scout-balanced/native/place/4g-1ms/motion", "body", "Scout-QNX"),
    ("Scout handling", "Pick and place · 8 g", "scout-balanced/native/place/8g-1ms/motion", "body", "Scout-QNX"),
    ("Scout factory", "Loaded fall · levers", "scout-combined/lever-1ms", "body", "Scout-Factory"),
    ("Scout factory", "Two-hand grip", "scout-hands-lipped/both-1ms", "body", "Scout-Transfer"),
)
IDENTITY = [0, 0, 0, 0, 0, 0, 1]


def pack_motion(numbers):
    stream = io.BytesIO()
    with gzip.GzipFile(fileobj=stream, mode="wb", filename="", compresslevel=6, mtime=0) as out:
        out.write(numbers)
    return base64.b64encode(stream.getvalue()).decode("ascii")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def values(text):
    return [float(x) for x in text.split()]


def pose(element):
    if element is None:
        return IDENTITY
    if element.get("relative_to"):
        raise ValueError("Unsupported relative frame: " + element.get("relative_to"))
    x, y, z, roll, pitch, yaw = values(element.text)
    cr, cp, cy = [math.cos(v/2) for v in (roll, pitch, yaw)]
    sr, sp, sy = [math.sin(v/2) for v in (roll, pitch, yaw)]
    return [x, y, z, sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy, cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy]


def sdf_shapes(world, links):
    shapes = []
    for model in ET.fromstring(world).findall(".//world/model"):
        fixed = {j.findtext("child"): j.findtext("parent") for j in model.findall("joint") if j.get("type") == "fixed"}
        link_poses = {l.get("name"):pose(l.find("pose")) for l in model.findall("link")}
        recorded = any(name in links for name in link_poses)
        for link in model.findall("link"):
            name = link.get("name")
            chain = []
            alias = {("scout", "body"): "scout", ("rover", "base"): "mother", ("specimen", "sample"): "specimen"}.get((model.get("name"), name))
            if name in links:
                anchor = name
            elif alias in links:
                anchor = alias
            elif fixed.get(name) in links:
                anchor = fixed[name]
                chain = [{"inverse": link_poses[anchor]}, link_poses[name]]
            elif model.findtext("static") in ("true", "1") or not recorded:
                anchor = None
                chain = [pose(model.find("pose")), link_poses[name]]
            else:
                continue
            for visual in link.findall("visual"):
                g = visual.find("geometry")[0]
                item = dict(anchor=anchor, name=visual.get("name"), chain=chain+[pose(visual.find("pose"))],
                            type=g.tag, color=values(visual.findtext("material/diffuse", ".45 .47 .5 1"))[:3])
                if g.tag=="box":
                    item["size"] = values(g.findtext("size"))
                elif g.tag in ("sphere","cylinder"):
                    item["radius"] = float(g.findtext("radius"))
                    if g.tag=="cylinder":
                        item["length"] = float(g.findtext("length"))
                else:
                    raise ValueError(f"Unsupported visual geometry {g.tag}")
                shapes.append(item)
    return shapes


def trial(entry):
    family, title, directory, anchor, page = entry
    folder = ROOT / "results" / directory
    world = (folder/"world.sdf").read_bytes()
    file = folder/"poses.json.gz"
    geometry = None
    if file.exists():
        packed = file.read_bytes()
        data = json.loads(gzip.decompress(packed))
        links = data.get("link_order", data.get("links"))
        frames = data["frames"]
        run = data.get("run_id", directory)
        shapes = sdf_shapes(world, links)
    else:
        file = folder/"frames.ndjson.gz"
        packed = file.read_bytes()
        frames = [json.loads(line) for line in gzip.decompress(packed).splitlines()]
        links = frames[0]["links"]
        if any(f["links"] != links for f in frames):
            raise ValueError("Link order changes in " + directory)
        geometry = (folder/"geometry.json").read_bytes()
        model = json.loads(geometry)
        if model["world_sha256"] != sha(world):
            raise ValueError("Instantiated scout geometry mismatch in " + directory)
        shapes = [dict(v, anchor=l["name"], chain=[v["pose"]]) for l in model["links"] for v in l["visuals"]]
        run = frames[0]["session_id"]
    if anchor not in links or any(s["anchor"] and s["anchor"] not in links for s in shapes):
        raise ValueError("Missing observed link in " + directory)
    # Store actual samples at up to 25 Hz, including the terminal observation. Float32 error is checked.
    numbers, previous, last = bytearray(), -math.inf, -math.inf
    for i, frame in enumerate(frames):
        t = frame["time_s"]
        if t < last or not math.isfinite(t):
            raise ValueError("Invalid sample order")
        last = t
        if t-previous < .04-1e-8 and i != len(frames)-1:
            continue
        if len(frame["poses"]) != len(links):
            raise ValueError("Pose count mismatch")
        source = [t, *(n for p in frame["poses"] for n in p)]
        if len(source) != 1+7*len(links) or not all(math.isfinite(n) for n in source):
            raise ValueError("Invalid physical pose")
        block = struct.pack("<"+"f"*len(source),*source)
        if any(abs(a-b)>2e-5 for a,b in zip(source,struct.unpack("<"+"f"*len(source),block))):
            raise ValueError("Float32 exceeded the visual export tolerance")
        numbers.extend(block); previous = t
    local = {file.name:sha(packed), "world.sdf":sha(world)}
    if geometry:
        local["geometry.json"] = sha(geometry)
    return dict(family=family, title=title, directory=directory, anchor=anchor, analysis=page+".html", run=run,
                links=links, shapes=shapes, inputs=local, first=frames[0]["time_s"], last=frames[-1]["time_s"],
                count=len(numbers)//(4+28*len(links)), raw_count=len(frames),
                motion=pack_motion(numbers))


def reuse_verified_motion(cases, published):
    """Keep the released gzip encoding when all regenerated Float32 pose bytes match."""
    tag = b'<script type="application/json" id="recordings">'
    if published.count(tag) != 1:
        raise ValueError("Expected a single published recording catalog")
    begin = published.index(tag) + len(tag)
    previous = json.loads(published[begin:published.index(b"</script>", begin)])
    prior = {case["directory"]:case for case in previous}
    if len(prior) != len(previous):
        raise ValueError("Duplicate published recording")
    for case in cases:
        old = prior.get(case["directory"])
        if old is None or old["inputs"] != case["inputs"]:
            continue
        # zlib-ng and standard zlib can encode the same byte string differently.
        # Decode precisely one gzip member, bounding output to the known fresh
        # sample count. Rebuild all other fields, scripts, assets and HTML.
        expected = gzip.decompress(base64.b64decode(case["motion"], validate=True))
        encoded = base64.b64decode(old["motion"], validate=True)
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        observed = decoder.decompress(encoded, len(expected) + 1)
        if not decoder.eof or decoder.unconsumed_tail or decoder.unused_data or observed != expected:
            raise ValueError("Published motion differs from regenerated physics in " + case["directory"])
        case["motion"] = old["motion"]
        if "world.sdf" in case["inputs"] and "geometry.json" not in case["inputs"]:
            reuse_sdf_roundoff(case["shapes"], old["shapes"])


def reuse_sdf_roundoff(shapes, published_shapes):
    """Preserve at most two representable floats of libm rounding on SDF rotations."""
    if len(shapes) != len(published_shapes):
        return
    for shape, previous in zip(shapes, published_shapes):
        if ({key: val for key, val in shape.items() if key != "chain"} !=
            {key: val for key, val in previous.items() if key != "chain"}):
            continue
        if len(shape["chain"]) != len(previous["chain"]):
            continue
        for pose, old in zip(shape["chain"], previous["chain"]):
            if isinstance(pose, dict) or isinstance(old, dict):
                if not (isinstance(pose, dict) and isinstance(old, dict) and set(pose) == set(old) == {"inverse"}):
                    continue
                pose, old = pose["inverse"], old["inverse"]
            if not (isinstance(old, list) and len(pose) == len(old) == 7 and pose[:3] == old[:3]):
                continue
            # Only authored Euler -> quaternion conversion calls libm. Recorded
            # motion, XYZ, dimensions and attachment structure always come from source.
            for component in range(3, 7):
                fresh, archived = pose[component], old[component]
                if type(fresh) is not float or type(archived) is not float or fresh == archived:
                    continue
                if not (math.isfinite(archived) and math.isfinite(fresh)) or fresh == 0 or archived == 0:
                    continue
                neighbor = math.nextafter(fresh, archived)
                if neighbor == archived or math.nextafter(neighbor, archived) == archived:
                    pose[component] = archived


def generate(with_stills=True):
    cases = [trial(entry) for entry in CASES]
    if OUT.is_file():
        reuse_verified_motion(cases, OUT.read_bytes())
    tpl = (STATIC/"sim_library.html").read_text(encoding="utf-8")
    three = (ROOT/"operator_ui/vendor/three-r160/three.min.js").read_bytes()
    if sha(three) != "170c6789f43217c96b3170f4b42fafe135de7f7cd48497a4218f9757ee1d49fa":
        raise ValueError("Three r160 differs from the audited release")
    content = json.dumps(cases, separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    slots = {"ENGINE":three.decode(), "CASES":content, "ART":base64.b64encode((STATIC/"studio-assets.json.gz").read_bytes()).decode(),
             "JS":"\n".join((STATIC/n).read_text(encoding="utf8") for n in ("studio_scout.js","studio_scout_rig.js","studio_mechanics.js","studio_station.js","studio_environment.js","studio_leveling.js","sim_library.js")), "CSS":(STATIC/"sim_library.css").read_text(encoding="utf8"),
             "LICENSE":(ROOT/"operator_ui/vendor/three-r160/LICENSE").read_text(encoding="utf8")}
    # The geometry-only source page is retained for reproducible historical RTX photographs.
    # The published inspection player also loads the replacement optical base batches.
    rack_hook = '    const art=JSON.parse(new TextDecoder().decode(await unpack($("art").textContent)));\n'
    if slots["JS"].count(rack_hook) != 1:
        raise ValueError("Missing vehicle material initialization point")
    install = ""
    if with_stills:
        asset = (STATIC/"rack-cassette.json.gz").read_bytes()
        extra = json.loads(gzip.decompress(asset))
        if (extra["schema"] != "loadwise-rack-cassette-mesh/1" or extra["profile"] != "raised_offset"
                or extra["base_asset_sha256"] != sha((STATIC/"studio-assets.json.gz").read_bytes())
                or extra["design_sha256_lf"] != sha((ROOT/"isaac_bridge/rack_cassette.py").read_bytes().replace(b"\r\n", b"\n"))):
            raise ValueError("The interactive rack differs from the photographed design or vehicle library")
        tag = '<script type="application/octet-stream" id="rack-cassette">' + base64.b64encode(asset).decode() + '</script>'
        tpl = tpl.replace('<script>{{ENGINE}}</script>', tag + '\n<script>{{ENGINE}}</script>')
        install = '''    const rack=JSON.parse(new TextDecoder().decode(await unpack($("rack-cassette").textContent)));
    Object.assign(art.vehicle.geometry,rack.geometry);
    Object.assign(art.vehicle.materials,rack.materials);
    art.vehicle.profiles[rack.profile].base=rack.base;
'''
    slots["JS"] = slots["JS"].replace(rack_hook, rack_hook + install)
    for key,val in slots.items():
        tpl=tpl.replace("{{"+key+"}}",val)
    return (attach(tpl, cases) if with_stills else tpl).encode()


def mismatch_detail(archived, generated):
    limit = min(len(archived), len(generated))
    at = next((n for n in range(limit) if archived[n] != generated[n]), limit)
    tag = b'<script type="application/json" id="recordings">'
    start = generated.index(tag) + len(tag)
    end = generated.index(b"</script>", start)
    section = "HTML/template or assets"
    if start <= at < end:
        section = "recordings catalog"
        prefix = generated[start:at]
        keys = (b'"directory":"', b'"name":"')
        for key in keys:
            pos = prefix.rfind(key)
            if pos >= 0:
                section += " / " + generated[start+pos+len(key):].split(b'"', 1)[0].decode()[:120]
    return (f"{section} at byte {at}; shipped {len(archived)} bytes {sha(archived)}, "
            f"regenerated {len(generated)} bytes {sha(generated)}. "
            f"Shipped context {archived[max(0,at-36):at+36]!r}; regenerated {generated[max(0,at-36):at+36]!r}")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--geometry-page", type=Path, help="Write the capture input with no embedded RTX stills")
    args=parser.parse_args()
    if args.geometry_page and args.check:
        parser.error("Choose either the published page check or a geometry-only export")
    page=generate(with_stills=args.geometry_page is None)
    if args.geometry_page:
        args.geometry_page.write_bytes(page)
        print("Archived geometry page", sha(page))
        sys.exit(0)
    if args.check:
        archived = OUT.read_bytes()
        if archived != page:
            raise SystemExit("Stale simulation library: " + mismatch_detail(archived, page))
    else:
        OUT.write_bytes(page)
    print(len(CASES),"physical recordings;",len(page),"bytes",sha(page))
