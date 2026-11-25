"""Build the offline two-wheel pickup film and its frame-indexed inspection view."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_endurance import STATIC, factory_hdr_loader
from operator_ui.scout_grip_record import load_grip
from operator_ui.scout_pivot_record import load_pivot

GUIDED = ROOT / "results/scout-grip-review"
PIVOT = ROOT / "results/scout-pivot-grip"
INDUSTRIAL = ROOT / "results/scout-shoulder-v2"
OUTPUT = ROOT / "submission/Scout-Grip.html"


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validated_media(record, folder):
    media = json.loads((folder / "media.json").read_bytes())
    motion = record["source"] + "/motion"
    require(media["run_id"] == record["run_id"] and media["source"] == motion,
            "Grip capture belongs to a different recording")
    payloads = {}
    for key, expected in (("photo", "grip.jpg"), ("movie", "grip.mp4")):
        item = media[key]
        require(item["file"] == expected and item["width"] > 0 and item["height"] > 0,
                "Unexpected grip capture")
        raw = (folder / expected).read_bytes()
        require(digest(raw) == item["sha256"], "Grip media digest differs for " + expected)
        payloads[key] = base64.b64encode(raw).decode("ascii")
    frames = {f[1]: f for f in record["frames"]}
    still, film = media["photo"], media["movie"]
    lifted = frames[still["seq"]]
    require(abs(lifted[0] - still["time_s"]) < 1e-8 and lifted[5] == 3 and lifted[3] > 25,
            "Poster must show the measured loose part lifted bilaterally")
    start, end = film["first_seq"], film["last_seq"]
    require(1 <= start <= still["seq"] <= end and film["fps"] > 0, "Invalid grip movie sequence")
    for i in range(start, end + 1):
        require(abs(frames[i][0] - frames[start][0] - (i - start) / film["fps"]) < 1e-7,
                "Grip capture is not a continuous sequence of recorded poses")
    exposed={k: media[k] for k in ("photo", "movie")}
    if record.get("kind")=="pivot":
        editorial=json.loads((folder/"editorial.json").read_bytes())
        require(editorial["run_id"]==record["run_id"] and editorial["seq"]==still["seq"] and
                editorial["time_s"]==still["time_s"] and (editorial["width"],editorial["height"])==(3840,2160)
                and editorial["file"]=="editorial-4k.jpg","Wrong editorial pickup pose")
        raw=(folder/editorial["file"]).read_bytes()
        require(digest(raw)==editorial["sha256"] and raw.startswith(b"\xff\xd8\xff"),"Changed 4K photograph")
        exposed["editorial"]={k:editorial[k] for k in ("seq","time_s","width","height","sha256")}
        payloads["editorial"]=base64.b64encode(raw).decode("ascii")
    if record["kind"] == "industrial":
        require((still["width"], still["height"]) == (3840,2160), "Expected the native UHD factory photograph")
        exposed["editorial"] = {k:still[k] for k in ("seq","time_s","width","height","sha256")}
        detail=json.loads((folder/"joints-camera.json").read_bytes())
        raw=(folder/"joints.jpg").read_bytes()
        require(detail["run_id"]==record["run_id"] and detail["seq"] in frames and
                abs(frames[detail["seq"]][0]-detail["time_s"])<1e-8 and digest(raw)==detail["sha256"],
                "Hinge photograph differs from the physical recording")
        exposed["hinge_photo"]={k:detail[k] for k in ("seq","time_s","width","height","sha256")}
        payloads["hinge"]=base64.b64encode(raw).decode("ascii")
    return exposed, payloads


def build(guided=False, industrial=False):
    folder = INDUSTRIAL if industrial else GUIDED if guided else PIVOT
    record = load_grip() if guided else load_pivot((folder / "native").relative_to(ROOT))
    record["kind"] = "industrial" if industrial else "guided" if guided else "pivot"
    if industrial:
        require(record["summary"]["model"] == "scout-industrial-shoulder-v2" and record["mass_g"] == 1000,
                "Floor-standing Scout needs its own 1 kg run")
        study=json.loads((folder/"payloads.json").read_bytes())
        for trial in study["trials"]:
            source=folder/trial["source"]
            require(digest((source/"receipt.json").read_bytes())==trial["receipt_sha256"],"Payload trial has changed")
        record["payload_trials"]=study["trials"]
    record["media"], media = validated_media(record, folder)
    mechanism = (folder / "mechanism.json.gz").read_bytes()
    art = json.loads(gzip.decompress(mechanism))
    motion = record["source"] + "/motion/"
    require(art["run_id"] == record["run_id"] and art["units"] == "m" and
            art["source_world_sha256"] == record["source_sha256"][motion + "world.sdf"] and
            art["source_geometry_sha256"] == record["source_sha256"][motion + "geometry.json"] and
            {part["link"] for part in art["instances"]} <= set(record["links"]), "Gripper geometry source differs")

    scripts = ("factory_shop_light.js", "factory_gripper_mechanism.js", "scout_grip.js")
    app = "\n".join([factory_hdr_loader()] + [(STATIC / f).read_text("utf-8") for f in scripts])
    vendor = ROOT / "operator_ui/vendor/three-r160"
    record_json = json.dumps(record, separators=(",", ":"), allow_nan=False).encode()
    def pack(raw):
        return base64.b64encode(raw).decode("ascii")
    probe = (ROOT / "assets/factory-optics/machine_shop_01_1k.hdr").read_bytes()
    require(digest(probe) == "0c4b0aef41f93bd9f3ab598e8ca87c46813b67505d49331d42c86fde0f8d6b63",
            "Changed reflection probe")
    values = {
        "/* STYLE */": (STATIC / "scout_grip.css").read_text("utf-8"),
        "<!-- RECORD -->": pack(gzip.compress(record_json, compresslevel=6, mtime=0)),
        "<!-- MECHANISM -->": pack(mechanism),
        "<!-- EDITORIAL -->": media.get("editorial",""),
        "<!-- HINGE -->": media.get("hinge",""),
        "<!-- MOVIE -->": media["movie"],
        "<!-- STILL -->": "data:image/jpeg;base64," + media["photo"],
        "<!-- THREE -->": pack(gzip.compress((vendor / "three.min.js").read_bytes(), mtime=0)),
        "<!-- HDR -->": pack(probe),
        "/* APP */": app,
    }
    html = (STATIC / "scout_grip.html").read_text("utf-8")
    if industrial:
        review_path = ROOT / "results/shoulder-transfer/review.json"
        review = json.loads(review_path.read_bytes())
        for key in ("source", "repeat", "open_control"):
            trial = review[key]
            receipt = review_path.parent / trial["folder"] / "receipt.json"
            require(digest(receipt.read_bytes()) == trial["receipt_sha256"], "Changed transfer receipt")
            require(json.loads(receipt.read_bytes())["run_id"] == trial["run_id"], "Wrong transfer run")
        from operator_ui.workcell_scout_view import workcell_scout_view
        from operator_ui.transfer_governor_view import transfer_governor_view
        plates = review_path.parent / "service-finish"
        optics = json.loads((plates / "camera.json").read_bytes())
        require(optics["run_id"] == review["run_id"], "Unrelated station photographic source")
        review["photographs"] = {}
        photos = {}
        for name, tag in (("carrying", "CARRY"), ("delivered", "PLACED"), ("assembly", "ASSEMBLY")):
            shot = optics["assembly"] if name == "assembly" else optics["shots"][name]
            sample = review["frames"][shot["seq"]-1]
            require(all(shot[k] == v for k, v in sample.items()), "Transfer pose differs from the published station photograph")
            image = (plates / shot["file"]).read_bytes()
            require(digest(image) == shot["sha256"], "Transfer photograph changed")
            review["photographs"][name] = {k:shot[k] for k in ("seq", "time_s", "sha256")}
            photos["<!-- "+tag+" PHOTO -->"] = pack(image)
        payload = json.dumps(review, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
        transfer = (STATIC / "shoulder_transfer.html").read_text("utf8").replace("<!-- TRANSFER RECORD -->", payload)
        service = (STATIC / "scout_service.html").read_text("utf8").replace(
            "<!-- ASSEMBLY PHOTO -->",photos.pop("<!-- ASSEMBLY PHOTO -->"))
        html = html.replace('<main><div class="title">', '<main>'+service+transfer_governor_view()+'<div class="title" id="pickupDesk">')
        transfer = transfer.replace('<div class="relayControls">',workcell_scout_view()+'<div class="relayControls">',1)
        for key, image in photos.items():
            transfer = transfer.replace(key, image)
        html = html.replace('<section class="events">', transfer + '\n<section class="events">')
        html = html.replace('floor ↗</a></header>', 'floor ↗</a><a href="#transfer">Stand-to-stand transfer</a></header>')
    for marker, content in values.items():
        require(html.count(marker) == 1, "Missing or repeated grip template marker " + marker)
        html = html.replace(marker, content)
    license_text = (vendor / "LICENSE").read_text("utf-8")
    return html.replace("</head>", "<!-- Three.js MIT license\n" + license_text + "-->\n</head>").encode()


def comparable(html):
    def normalized(m):
        return m[1] + digest(gzip.decompress(base64.b64decode(m[2], validate=True))).encode()
    return re.sub(rb'(<script type="application/octet-stream" id="(?:records|threeSource|relayOrbitMotion)">)([A-Za-z0-9+/=]+)',
                  normalized, html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--industrial", action="store_true", help="Build the floor-standing 1 kg handling study")
    modes.add_argument("--guided", action="store_true", help="Build the historical linear-hand study")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    args.out = args.out or (OUTPUT.with_name("Industrial-Scout.html") if args.industrial else
                            OUTPUT.with_name("Scout-Guided-Grip.html") if args.guided else OUTPUT)
    result = build(args.guided, args.industrial)
    if args.check:
        require(comparable(result) == comparable(args.out.read_bytes()), "Offline grip viewer requires regeneration")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(result)
    print(f"{args.out.name} | recorded two-wheel pickup | {len(result):,} bytes")
