"""Build selectors from the actual 4K all-pallet shutter and its same-frame depth."""
import json
from pathlib import Path

from isaac_bridge.capture_pallet_rack import OUT
from isaac_bridge.capture_square_factory import require,sha
from isaac_bridge.shipping_stock_picks import verify_picks
from operator_ui.shelf_label_picks import shelf_labels

ROOT=Path(__file__).resolve().parents[1]


def payload():
    receipt=json.loads((OUT/"camera.json").read_bytes())
    picks=json.loads((OUT/"picks.json").read_bytes())
    view=receipt["views"]["rack"]
    require(receipt["schema"]=="loadwise-palletized-rack-shutter/1" and
            view["sha256"]==sha(OUT/view["file"]) and view["dimensions"]==[3840,2160],
            "Wrong full-rack geometry or shutter")
    verify_picks(OUT,view,receipt["slots"])
    site=json.loads((ROOT/"sim/shipping_f.json").read_bytes())
    # The orange strip is mounted to the original shelf, below the 110-mm timber pallet.
    beam_slots=[dict(s,bottom_m=s["pallet_origin_m"][2]+.005-(.001 if s["id"]==receipt["world_slot"] else 0.))
                for s in receipt["slots"]]
    labels=shelf_labels(view,beam_slots,site["fixtures"],OUT/picks["depth_file"])
    slots=[]
    for s,hit in zip(receipt["slots"],picks["items"],strict=True):
        require(s["id"]==hit["id"] and hit["visible"],"A physical stock face is missing")
        poly=hit["pick_polygon_px"]
        path="M"+" L".join(" ".join(str(v) for v in p) for p in poly)+" Z"
        _,rack,level,bay=s["id"].split("-")
        slots.append(dict(id=s["id"],rack=rack,level=int(level[1:]),bay=int(bay[1:]),
                          bottom_m=s["bottom_m"],pallet_origin_m=s["pallet_origin_m"],polygon=poly,
                          hit=path,outline=path,beam_hit=labels.get(s["id"],""),verified_pixels=hit["verified_pixels"],
                          point=[sum(p[a] for p in poly)/len(poly) for a in (0,1)]))
    return dict(image="../"+(OUT/view["file"]).relative_to(ROOT).as_posix(),w=3840,h=2160,slots=slots,
                photo_sha256=view["sha256"],camera_sha256=sha(OUT/"camera.json"),picks_sha256=sha(OUT/"picks.json"))
