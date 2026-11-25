"""Build the at-grade shipping desk from the native guest journal and registered floor plan."""
import argparse
import base64
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from operator_ui.export_freight_loading import ROOT, STATIC, digest, require, unpack_page


ARCHIVE = ROOT / "results/endurance-v2/ground-freight"
PAGE = ROOT / "submission/Ground-Freight.html"
CASES = ("clear", "occupied", "off_berth_load", "closed_door", "unreserved", "stale", "unsecured")


def records():
    site = json.loads((ARCHIVE / "site.json").read_bytes())
    report = json.loads((ARCHIVE / "report.json").read_bytes())
    native = json.loads((ARCHIVE / "native.json").read_bytes())
    hashes = {name: digest(ARCHIVE / file) for name, file in
              (("site","site.json"), ("report","report.json"), ("wire","wire.jsonl.gz"))}
    require(hashes["site"] == digest(ROOT / "sim/ground_freight.json") == report["site_sha256"] == native["site_sha256"],
            "Archived run uses a different ground plan")
    require(native["status"] == "complete" and native["mode"] == report["authority"] == "QNX"
            and native["run_id"] == report["run_id"] and native["guest_identity"]["release"] == "8.0.0"
            and native["files"]["report.json"] == hashes["report"]
            and native["files"]["wire.jsonl.gz"] == hashes["wire"], "Missing native ground trial")
    with gzip.open(ARCHIVE / "wire.jsonl.gz", "rt", encoding="ascii") as source:
        journal = {(r["case"],r["tick"]): r["reply"].split() for r in map(json.loads, source)}
    cases = {}
    for key in CASES:
        case = report["cases"][key]
        frames = case["frames"]
        for i, row in enumerate(frames):
            reply = journal[key,row["tick"]]
            require(reply[0:4] == ["LWFRT1","C",report["run_id"]+"-"+key,str(row["seq"])]
                    and reply[4] == row["reason"] and int(reply[5])/1000 == row["command_m_s"]
                    and (reply[6] == "1") == row["load_accepted"] and (reply[7] == "1") == row["release_permit"]
                    and row["tick"] == i and abs(row["time_s"]-i*report["sample_period_s"]) < 1e-7,
                    f"Command or frame identity mismatch in {key}")
        def first(predicate):
            return next((i for i,r in enumerate(frames) if predicate(r)), -1)
        pickup = first(lambda r: r["load_accepted"] or r["request"] == "LOAD")
        delivery = first(lambda r: r["release_permit"])
        crossing = first(lambda r: r["occupied"] and r["v_m_s"] < .012)
        if crossing < 0 and case["arrived"]:
            crossing = min(range(len(frames)), key=lambda i: abs(frames[i]["s_m"]-site["shared"]["portal_s_m"]))
        cases[key] = {"frames": frames, "arrived": case["arrived"], "marks": {
            "pickup": pickup, "delivery": delivery, "crossing": crossing}}
    square = json.loads((ROOT / "sim/factory_square.json").read_bytes())
    shipping = json.loads((ROOT / "sim/shipping_f.json").read_bytes())
    by_id = {n["id"]: n["xy_m"] for n in square["nodes"]}
    roads = [{"ends": [by_id[e["a"]],by_id[e["b"]]], "width_m":e["width_m"]}
             for e in square["edges"] if e["id"] in ("outbound_west","outbound_approach","ef_gate","shipping_east")]
    require(len(roads) == 4 and site["shared"]["portal_x_m"] == shipping["door"]["center_xy_m"][0],
            "Ground route is no longer registered to the Shipping F site")
    survey = json.loads((ARCHIVE / "survey.json").read_bytes())
    require(survey["source_sha256_lf"]["sim/ground_freight.json"] == hashes["site"], "Wrong swept-path survey")
    return {"site":site,"shippingF":shipping,"run_id":report["run_id"],"cases":cases,"roads":roads,
            "pocket_gaps_m":[survey["pockets"][s["id"]]["paint_to_road_m"] for s in site["stations"]],
            "period":report["sample_period_s"],"hashes":hashes}


def render():
    vendor = ROOT / "operator_ui/vendor/three-r160"
    optical = ROOT / "assets/factory-optics"
    encode = lambda b: base64.b64encode(b).decode("ascii")
    bundle = json.dumps(records(), separators=(",",":"), allow_nan=False).encode()
    values = {"DATA":encode(gzip.compress(bundle, compresslevel=9, mtime=0)),
              "ALBEDO":encode((optical/"concrete_floor_02_diff_1k.jpg").read_bytes()),
              "NORMAL":encode((optical/"concrete_floor_02_nor_gl_1k.jpg").read_bytes()),
              "THREE":"/*\n"+(vendor/"LICENSE").read_text(encoding="utf-8")+"\n*/\n"
                      +(vendor/"three.min.js").read_text(encoding="utf-8"),
              "MESH":(STATIC/"ground_freight_mesh.js").read_text(encoding="utf-8"),
              "DESK":(STATIC/"ground_freight.js").read_text(encoding="utf-8")}
    html = (STATIC/"ground_freight.html").read_text(encoding="utf-8")
    for k,v in values.items():
        token = "@@"+k+"@@"
        require(html.count(token) == 1, "Missing ground desk token "+k)
        html = html.replace(token, v)
    return html.encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=PAGE)
    args = parser.parse_args()
    result = render()
    if args.check:
        require(unpack_page(args.out.read_bytes()) == unpack_page(result), "Rebuild Ground-Freight.html")
    else:
        args.out.write_bytes(result)
    print(args.out.name, args.out.stat().st_size, digest(args.out))
