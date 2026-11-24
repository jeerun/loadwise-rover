"""Pack the playable browser driving practice into one offline HTML file."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/"operator_ui/static"
OUTPUT=ROOT/"submission/Drive-3D.html"


def artifact():
    page=(STATIC/"drive3d.html").read_text(encoding="utf-8")
    with gzip.open(STATIC / "studio-assets.json.gz", "rt", encoding="utf-8") as stream:
        art = json.load(stream)
    vehicle = art["vehicle"]
    links = vehicle["profiles"]["empty"]
    ids = sorted({key for batches in links.values() for key in batches})
    geometry = {key: vehicle["geometry"][key] for key in ids}
    materials = {record["material"]: vehicle["materials"][record["material"]] for record in geometry.values()}
    rig = dict(links=links, geometry=geometry, materials=materials, batches=art["batches"],
               finishes=art["finishes"], bind=vehicle["bind"], parts=vehicle["parts"]["empty"])
    page = page.replace('id="drive-rig"></script>', 'id="drive-rig">' +
                        json.dumps(rig, separators=(",", ":"), allow_nan=False) + '</script>')
    style=(STATIC/"drive3d.css").read_text(encoding="utf-8")
    page=page.replace('<link rel="stylesheet" href="drive3d.css">',"<style>\n"+style+"\n</style>")
    vendor = ROOT / "operator_ui/vendor/three-r160"
    code = (vendor / "three.min.js").read_bytes()
    if hashlib.sha256(code).hexdigest() != "170c6789f43217c96b3170f4b42fafe135de7f7cd48497a4218f9757ee1d49fa":
        raise ValueError("Unexpected Three.js renderer build")
    page = page.replace('<script src="../vendor/three-r160/three.min.js"></script>',
                        '<!--\n'+(vendor / "LICENSE").read_text(encoding="utf8")+'\n-->\n'
                        '<script id="three-r160">'+code.decode("utf8")+'</script>')
    sources=("drive3d_model.js","pedestrian_assist.js","drive3d_props.js","drive3d_scene.js",
             "drive3d_carrier.js","drive3d_depot.js","drive3d_pbr.js","drive3d_fork.js","drive3d_plan.js","drive3d.js")
    for name in sources:
        marker='<script src="'+name+'"></script>'
        path=STATIC/name
        code=path.read_text(encoding="utf-8")
        if "</script" in code.lower() or marker not in page:
            raise ValueError("Unexpected script boundary: "+name)
        page=page.replace(marker,"<script>\n"+code+"\n</script>")
    return page.encode("utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    data=artifact()
    if args.check:
        if not OUTPUT.is_file() or data!=OUTPUT.read_bytes():
            raise SystemExit("The offline driving yard differs from its current sources")
    else:
        OUTPUT.write_bytes(data)
    print(f"Drive-3D.html verified ({len(data):,} bytes)")
