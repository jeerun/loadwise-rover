"""Build the portable Endurance review from measured trials and their shared vehicle meshes."""
import argparse
import base64
import gzip
import hashlib
import json
import math
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.display_font import display_font
from operator_ui.endurance_records import load_catalog, require
from sim.endurance import MODEL_ID, model_sha256

STATIC = ROOT / "operator_ui/static"
OUTPUT = ROOT / "submission/index.html"
ART = ROOT / "results/endurance-review"


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def film_src(path):
    """Address a verified film from submission/index.html: the page plays it from its evidence folder.

    Embedding the films as base64 had grown the page to 50 MB. The files are read and hashed against
    their media receipts before the page names them, so the page plays exactly the recorded bytes.
    """
    return "../" + path.relative_to(ROOT).as_posix()


def factory_hdr_loader():
    loader=(ROOT/"operator_ui/vendor/three-r160/RGBELoader.js").read_text("utf8")
    # Bind the release-matched addon to the same Three r160 instance as the
    # recorded renderer. Keep the original licensed ES module intact on disk.
    loader,count=re.subn(r"^import\s*\{([^}]+)\}\s*from 'three';",
                         r"const {\1} = window.THREE;",loader,count=1)
    require(count==1 and loader.count("export { RGBELoader };")==1,"Unexpected Three RGBE module")
    return "function factoryHDRLoader(){"+loader.replace("export { RGBELoader };","return new RGBELoader();")+"}"


def factory_cameras(folder,catalog):
    receipt=folder/"studio.json"
    if not receipt.is_file():
        return None,""
    raw_receipt=receipt.read_bytes()
    rig=json.loads(raw_receipt)
    require(rig["schema"]=="loadwise-factory-studio/1","Unknown factory camera receipt")
    expected=("hall","aisle","storage","outfeed","line","inspection")
    require(set(rig["views"])==set(expected),"The factory layout needs six complete cameras")
    views={}
    photos=[]
    cargo={run["run_id"]:run for run in catalog["runs"]}
    arrival={handoff["key"]:handoff["arrival"] for handoff in catalog["handoffs"]}
    for key in expected:
        shot=rig["views"][key]
        require(shot["file"]==key+".jpg" and shot["width"]>0 and shot["height"]>0,"Invalid factory photo")
        raw=(folder/shot["file"]).read_bytes()
        require(hashlib.sha256(raw).hexdigest()==shot["sha256"] and raw.startswith(b"\xff\xd8\xff"),
                "Factory camera file differs from its rendering record")
        require(set(shot["anchors"])=={"cell-a","cell-b","service"},"Missing station projection")
        for mark in shot["anchors"].values():
            require(type(mark["visible"]) is bool and len(mark["world_m"])==3 and len(mark["uv"])==2 and
                    all(math.isfinite(x) for x in list(mark["world_m"])+list(mark["uv"])) and
                    (not mark["visible"] or all(0<=x<=1 for x in mark["uv"])),"Invalid camera projection")
        source=shot["pose_source"]
        if key=="inspection":
            scout=catalog["scout"]
            require(source["run_id"]==scout["mission"] and source["source"]==scout["source"] and
                    source["model_sha256"] is None,"Factory inspection camera has the wrong Scout recording")
            poses=scout["frames"]
        else:
            trial=cargo.get(source["run_id"])
            require(trial and trial["station"]==("cell-a" if key=="storage" else "cell-b") and
                    trial["source"]==source["source"] and source["model_sha256"]==catalog["model_sha256"],
                    "Factory camera does not belong to the selected receiving trial")
            if key!="hall":
                require(source["run_id"]==arrival["raised" if key=="storage" else "conveyor"],
                        "Photographed deck differs from the receiving workcell arrival")
            poses=trial["poses"]
        frame=source["frame"]
        require(type(frame) is int and 0<=frame<len(poses) and abs(poses[frame][0]-source["simulation_s"])<1e-7,
                "Factory camera frame differs from its measured source")
        views[key]={k:shot[k] for k in ("file","width","height","sha256","camera","anchors","pose_source")}
        photos.append(f'<script type="application/octet-stream" id="layoutPhoto-{key}">{encode(raw)}</script>')
    return dict(views=views,receipt_sha256=hashlib.sha256(raw_receipt).hexdigest()),"\n".join(photos)


def build(studio_dir=ROOT/"results/factory-studio"):
    from operator_ui.factory_plan import factory_plan
    from operator_ui.working_hall_records import cameras as working_hall_cameras
    catalog = load_catalog()
    catalog["floor_plan"]=factory_plan(ROOT/"results/factory-studio/layout.json.gz",catalog["scout"])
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
    portrait_dir = ART / "working-hero"
    portrait = json.loads((portrait_dir / "camera.json").read_bytes())
    photo = (portrait_dir / portrait["file"]).read_bytes()
    front_mesh = (STATIC / "carrier-front.json.gz").read_bytes()
    front = json.loads(gzip.decompress(front_mesh))
    require(portrait["historical_photo"] == hero and portrait["run_id"] == selected["run_id"]
            and portrait["seq"] == hero["command_seq"] and portrait["time_s"] == hero["time_s"]
            and portrait["physical_step"] == hero["physical_step"] and portrait["model_sha256"] == model_sha256()
            and portrait["sha256"] == hashlib.sha256(photo).hexdigest(), "Front photograph differs from the startup trial")
    require(front["model_sha256"] == model_sha256() and front["source_lf_sha256"] ==
            portrait["code_sha256_lf"]["isaac_bridge/carrier_bodywork.py"], "WebGL nose and camera used different bodywork")
    x, y, width, height = portrait["front_crop_px"]
    require(0 <= x < x + width <= portrait["width"] and 0 <= y < y + height <= portrait["height"],
            "Front inspection lies outside the photograph")
    catalog["hero"] = {**hero, "sha256":portrait["sha256"], "file":portrait["file"],
                       "width":portrait["width"], "height":portrait["height"], "front_crop_px":portrait["front_crop_px"]}
    corner = json.loads((ART / "matched.json").read_bytes())
    film = (ART / corner["file"]).read_bytes()
    require(hashlib.sha256(film).hexdigest() == corner["sha256"] and
            corner["media_sha256"] == hashlib.sha256((ART/"media.json").read_bytes()).hexdigest(), "Stale matched film")
    for side, slot, wanted in zip(("left","right"),("adaptive_crossing","nominal_crossing"),corner["source_sha256"]):
        clip = media["movies"][slot]
        trial = next(r for r in catalog["runs"] if r["key"] == corner[side] and r["station"] == "cell-b")
        require(clip["sha256"] == wanted and clip["source"] == trial["run_id"], "Matched film source differs")
    catalog["corner"] = dict(corner, src=film_src(ART/corner["file"]))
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
    catalog["bay_camera"] = dict(sequence=bay_media["movie"]["sequence"], run_id=recording["run_id"],
                                 src=film_src(bay/"passing-bay.mp4"))
    catalog["working_hall"],working_images=working_hall_cameras(recording)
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
        for kind in ("movie","photo"):
            item=receipt[kind]; raw=(folder/item["file"]).read_bytes()
            require(hashlib.sha256(raw).hexdigest()==item["sha256"],"Changed workcell camera file")
        # The film plays from its evidence folder; the still stays embedded as the station's poster.
        optical[element+"Still"]="data:image/jpeg;base64,"+encode((folder/receipt["photo"]["file"]).read_bytes())
        seq=receipt["movie"]["sequence"]
        for i,f in enumerate(seq):
            sample=trial["samples"][f["seq"]-1]
            require(sample[0]==f["time_s"] and sample[1]==f["phase"] and
                    abs(f["time_s"]-seq[0]["time_s"]-i/25)<1e-6,"Camera frame differs from measured station time")
        station_media[key]=dict(element=element,run_id=trial["run_id"],src=film_src(folder/receipt["movie"]["file"]),
                                sequence=[{"seq":f["seq"],"time_s":f["time_s"]} for f in seq])
    catalog["station_cameras"]=station_media
    catalog["factory_studio"], studio_images = factory_cameras(studio_dir,catalog)
    js = [(STATIC / name).read_text("utf-8") for name in ("factory_surface.js","endurance_scene.js","factory_shop_light.js","factory_fittings.js","factory_interior.js","factory_tooling.js","factory_service_aisle.js","factory_scout_mechanism.js","factory_hall.js","factory_annex.js","factory_map.js","factory_station.js","station_camera.js","factory_camera_desk.js","factory_floor_tools.js","factory_control_room.js","carrier_portrait.js","endurance.js")]
    probe=(ROOT/"assets/factory-optics/machine_shop_01_1k.hdr").read_bytes()
    require(hashlib.sha256(probe).hexdigest()=="0c4b0aef41f93bd9f3ab598e8ca87c46813b67505d49331d42c86fde0f8d6b63",
            "Changed factory reflection source")
    optics=ROOT/"assets/factory-optics"
    texture_sources={
        "floorGrain":("concrete_floor_02_diff_1k.jpg","6db84a6d87dc50508b9d134d6fbd2b7e876b8081a5f43a118a249ca18de73af5"),
        "floorRelief":("concrete_floor_02_nor_gl_1k.jpg","fcda391b57a816d646ae15544688be53790478da5cd48dbe514b3c6901415e61"),
        "palletGrain":("plywood_diff_1k.jpg","800905650fc6cab2fe7c77c41851f8ea89669f1287ad5ce67c48f435654c0af8"),
    }
    optical_maps=[]
    for element,(filename,expected) in texture_sources.items():
        raw=(optics/filename).read_bytes()
        require(hashlib.sha256(raw).hexdigest()==expected,"Changed surface material "+filename)
        optical_maps.append(f'<script type="application/octet-stream" id="{element}">{encode(raw)}</script>')
    js.insert(0,factory_hdr_loader())
    data = json.dumps(catalog, separators=(",", ":"), allow_nan=False).encode()
    # Embed the verified stills and both geometry/data archives. No remote assets. The four recorded films
    # (matched turn, passing bay, shelf and conveyor handoffs) are verified above and play from results/.
    text = (STATIC / "endurance.html").read_text("utf-8")
    values = {
        "/* STYLE */": "\n".join([display_font(), *((STATIC / name).read_text("utf8") for name in ("endurance.css", "factory_control_room.css", "dispatch_console.css"))]),
        "<!-- CONTROL ROOM -->":(STATIC/"factory_control_room.html").read_text("utf8"),
        "<!-- COATINGS -->": "\n".join(optical_maps),
        "<!-- HDR -->": encode(probe),
        "<!-- RECORDS -->": encode(gzip.compress(data, compresslevel=6, mtime=0)),
        "<!-- FACTORY PHOTOS -->": studio_images,
        "<!-- WORKING HALL PHOTOS -->": working_images,
        "<!-- STATIONMESH -->": encode((STATIC/"factory-station-mesh.json.gz").read_bytes()),
        "<!-- MESHES -->": encode(meshes),
        "<!-- THREE -->": encode(gzip.compress((ROOT / "operator_ui/vendor/three-r160/three.min.js").read_bytes(), mtime=0)),
        "<!-- BAYPHOTO -->": "data:image/jpeg;base64,"+encode(bay_photo),
        "<!-- HERO -->": "data:image/jpeg;base64," + encode(photo),
        "<!-- CARRIER FRONT -->": encode(front_mesh),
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
