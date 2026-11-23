"""Pack the playable browser driving practice into one offline HTML file."""
import argparse
import base64
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/"operator_ui/static"
OUTPUT=ROOT/"submission/Drive-3D.html"


def artifact():
    page=(STATIC/"drive3d.html").read_text(encoding="utf-8")
    style=(STATIC/"drive3d.css").read_text(encoding="utf-8")
    page=page.replace('<link rel="stylesheet" href="drive3d.css">',"<style>\n"+style+"\n</style>")
    sources=("drive3d_model.js","pedestrian_assist.js","drive3d_props.js","drive3d_scene.js","drive3d.js")
    for name in sources:
        marker='<script src="'+name+'"></script>'
        path=STATIC/name
        code=path.read_text(encoding="utf-8")
        if "</script" in code.lower() or marker not in page:
            raise ValueError("Unexpected script boundary: "+name)
        page=page.replace(marker,"<script>\n"+code+"\n</script>")
    assets={name:"data:image/jpeg;base64,"+base64.b64encode((STATIC/name).read_bytes()).decode()
            for name in ("warehouse-floor.jpg","warehouse-yard.jpg")}
    page=page.replace("</head>","<script>window.LoadWiseYardAssets="+json.dumps(assets,separators=(",",":"))+";</script></head>")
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
