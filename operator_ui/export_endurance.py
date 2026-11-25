"""Build the portable Endurance review from measured trials and their shared vehicle meshes."""
import argparse
import base64
import gzip
import hashlib
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.endurance_records import load_catalog, require
from sim.endurance import MODEL_ID, model_sha256

STATIC = ROOT / "operator_ui/static"
OUTPUT = ROOT / "submission/index.html"
ART = ROOT / "results/endurance-review"


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def build():
    catalog = load_catalog()
    meshes = (STATIC / "endurance-v2.json.gz").read_bytes()
    model = json.loads(gzip.decompress(meshes))
    require(model["vehicle_id"] == MODEL_ID and model["canonical_sha256"] == model_sha256(), "Mesh model mismatch")
    media = json.loads((ART / "media.json").read_bytes())
    hero = media["hero"]
    selected = next(r for r in catalog["runs"] if r["key"] == "raised_offset-adaptive" and r["station"] == "cell-b")
    require(hero["run_id"] == selected["run_id"] and hero["profile"] == selected["profile"]
            and hashlib.sha256((ART/"hero.jpg").read_bytes()).hexdigest() == hero["sha256"], "Hero identity mismatch")
    witness = next(s for s in selected["samples"] if abs(s[0]-hero["time_s"]) < 1e-8)
    require(witness[catalog["fields"].index("command")] == hero["command_seq"], "Hero command differs from recorded sample")
    catalog["hero"] = hero
    corner = json.loads((ART / "matched.json").read_bytes())
    film = (ART / corner["file"]).read_bytes()
    require(hashlib.sha256(film).hexdigest() == corner["sha256"] and
            corner["media_sha256"] == hashlib.sha256((ART/"media.json").read_bytes()).hexdigest(), "Stale matched film")
    for side, slot, wanted in zip(("left","right"),("adaptive_crossing","nominal_crossing"),corner["source_sha256"]):
        clip = media["movies"][slot]
        trial = next(r for r in catalog["runs"] if r["key"] == corner[side] and r["station"] == "cell-b")
        require(clip["sha256"] == wanted and clip["source"] == trial["run_id"], "Matched film source differs")
    catalog["corner"] = corner
    bay = ART/"passing-bay"
    bay_media = json.loads((bay/"media.json").read_bytes())
    recording = next(r for r in catalog["traffic"] if r["key"] == "rolling-pass")
    require(bay_media["run_id"] == recording["run_id"] and bay_media["model_sha256"] == model_sha256(), "Wrong bay film run")
    bay_film = (bay/"passing-bay.mp4").read_bytes()
    bay_photo = (bay/"passing-bay.jpg").read_bytes()
    for raw,kind in ((bay_film,"movie"),(bay_photo,"photo")):
        require(hashlib.sha256(raw).hexdigest() == bay_media[kind]["sha256"], "Bay media digest differs")
    for name,digest in bay_media["source_files_sha256"].items():
        require(hashlib.sha256((ROOT/bay_media["source_folder"]/name).read_bytes()).hexdigest() == digest, "Bay film source changed")
    catalog["bay_camera"] = dict(sequence=bay_media["movie"]["sequence"], run_id=recording["run_id"])
    require(json.loads(gzip.decompress((STATIC/"factory-station-mesh.json.gz").read_bytes()))["optical_asset_sha256"] ==
            hashlib.sha256(meshes).hexdigest(), "Released mesh and carrier optics differ")
    station_media={}
    optical={}
    for key,location,element in (("raised","handoff-shelf","shelfFilm"),("conveyor","handoff-conveyor","beltFilm")):
        folder=ART/location
        receipt=json.loads((folder/"media.json").read_bytes())
        trial=next(r for r in catalog["handoffs"] if r["key"]==key)
        require(receipt["run_id"]==trial["run_id"] and receipt["model_sha256"]==model_sha256(),"Wrong workcell capture")
        for name,sha in receipt["source_sha256"].items():
            require(hashlib.sha256((ROOT/trial["source"]/name).read_bytes()).hexdigest()==sha,"Stale workcell capture")
        for kind,tag in (("movie",element),("photo",element+"Still")):
            item=receipt[kind]; raw=(folder/item["file"]).read_bytes()
            require(hashlib.sha256(raw).hexdigest()==item["sha256"],"Changed workcell camera file")
            optical[tag]=("" if kind=="movie" else "data:image/jpeg;base64,")+encode(raw)
        seq=receipt["movie"]["sequence"]
        for i,f in enumerate(seq):
            sample=trial["samples"][f["seq"]-1]
            require(sample[0]==f["time_s"] and sample[1]==f["phase"] and
                    abs(f["time_s"]-seq[0]["time_s"]-i/25)<1e-6,"Camera frame differs from measured station time")
        station_media[key]=dict(element=element,run_id=trial["run_id"],sequence=[{"seq":f["seq"],"time_s":f["time_s"]} for f in seq])
    catalog["station_cameras"]=station_media
    js = [(STATIC / name).read_text("utf-8") for name in ("endurance_scene.js","factory_hall.js","factory_map.js","factory_station.js","station_camera.js","endurance.js")]
    data = json.dumps(catalog, separators=(",", ":"), allow_nan=False).encode()
    # Embed the verified still and both geometry/data archives. No file:// fetch or remote assets.
    text = (STATIC / "endurance.html").read_text("utf-8")
    values = {
        "/* STYLE */": (STATIC / "endurance.css").read_text("utf-8"),
        "<!-- RECORDS -->": encode(gzip.compress(data, compresslevel=6, mtime=0)),
        "<!-- STATIONMESH -->": encode((STATIC/"factory-station-mesh.json.gz").read_bytes()),
        "<!-- MESHES -->": encode(meshes),
        "<!-- THREE -->": encode(gzip.compress((ROOT / "operator_ui/vendor/three-r160/three.min.js").read_bytes(), mtime=0)),
        "<!-- BAYVIDEO -->": encode(bay_film),
        "<!-- BAYPHOTO -->": "data:image/jpeg;base64,"+encode(bay_photo),
        "<!-- FILM -->": encode(film),
        "<!-- HERO -->": "data:image/jpeg;base64," + encode((ART / "hero.jpg").read_bytes()),
        "/* APP */": "\n".join(js),
    }
    values.update({"<!-- "+tag+" -->":encoded for tag,encoded in optical.items()})
    for key,value in values.items():
        require(text.count(key) == 1, f"Missing or duplicated template marker {key}")
        text = text.replace(key,value)
    notice = (ROOT / "operator_ui/vendor/three-r160/LICENSE").read_text("utf-8")
    return text.replace("</head>", "<!-- Three.js r160 license\n" + notice + "-->\n</head>").encode("utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    p.add_argument("--out",type=Path,default=OUTPUT)
    args=p.parse_args()
    raw=build()
    if args.check:
        def canonical_html(contents):
            # Different zlib builds can produce distinct, valid gzip byte streams.
            def payload(m):
                decoded = gzip.decompress(base64.b64decode(m[2], validate=True))
                return m[1] + hashlib.sha256(decoded).hexdigest().encode()
            return re.sub(rb'(<script type="application/octet-stream" id="(?:threeSource|recordData)">)([A-Za-z0-9+/=]+)', payload, contents)
        require(canonical_html(args.out.read_bytes()) == canonical_html(raw), "Offline factory page requires regeneration")
    else:
        args.out.parent.mkdir(exist_ok=True,parents=True)
        args.out.write_bytes(raw)
    print(f"{args.out.name} | measured native trials | {len(raw):,} bytes")


if __name__ == "__main__":
    main()
