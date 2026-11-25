"""Build an offline, source-joined view of the mobile carrier battery retrofit."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_endurance import factory_hdr_loader

UI = ROOT / "operator_ui"
ARCHIVE = ROOT / "results/endurance-v2/mobile-battery"
OUT = ROOT / "submission/Mobile-Battery.html"
FIELDS = ("x_m", "speed_mps", "approved_mps", "index_m", "lock_m", "wheel_torque_nm",
          "old_surface", "new_surface", "latched", "seated", "id_ok", "departure_latched",
          "action", "reason", "drive_reason", "backstop_contact_s")


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def shapes(file, order):
    world = ET.parse(file).find("world")
    result = {}
    for model, links in order.items():
        result[model] = {}
        for name in links:
            register = []
            for source in world.findall(f"model[@name='{model}']/link[@name='{name}']/visual"):
                geometry = next(iter(source.find("geometry")))
                if geometry.tag == "box":
                    size = list(map(float, geometry.findtext("size").split()))
                elif geometry.tag == "cylinder":
                    size = [float(geometry.findtext("radius")), float(geometry.findtext("length"))]
                else:
                    raise ValueError("Unsupported registered source shape " + geometry.tag)
                register.append(dict(name=source.get("name"), kind=geometry.tag, size=size,
                                     pose=list(map(float, source.findtext("pose", "0 0 0 0 0 0").split()))))
            require(register, f"Missing source geometry {model}/{name}")
            result[model][name] = register
    return result


def run(folder):
    trial, poses, control, plan = [read(folder / f) for f in
                                   ("trial.json", "poses.json.gz", "mobile-native.json", "plan.json")]
    require(trial["run_id"] == poses["run_id"] == control["run_id"], "Run IDs differ")
    files = {**trial["files"], **control["registered_files"]}
    for name, hash_value in files.items():
        require(digest(folder / name) == hash_value, f"Changed source: {folder.name}/{name}")
    require(control["world_sha256"] == files["world.sdf"] and poses["schema"] == "loadwise-mobile-battery-poses/1",
            "Physical model and control world differ")
    require(set(poses["link_order"]) == {"carrier", "dock", "outgoing", "replacement"}, "Wrong machine family")
    native = {}
    if control["mode"] == "QNX":
        for tag in ("station", "drive"):
            n = read(folder / (tag + "-control/native.json"))
            require(n["run_id"] == poses["run_id"] and n["guest_identity"]["system"] == "QNX", "Missing guest identity")
            native[tag] = {k: n[k] for k in ("guest_identity","intake_pid","governor_pid","guest_elf_sha256",
                          "guest_binary_sha256","downloaded_guest_elf_sha256","binary_sha256","route_governor_sha256","guest_pid","mode") if k in n}
    with gzip.open(folder / "mobile-control.jsonl.gz", "rt", encoding="utf8") as src:
        wire = {v["seq"]: v for line in src if (v := json.loads(line))}
    rows = {int(r["tick"]): r for r in csv.DictReader((folder / "trace.csv").read_text("utf8").splitlines())}
    samples, events = [], {}
    for i, f in enumerate(poses["frames"]):
        seq = f["tick"]
        r, w = rows[seq], wire[seq]
        require(abs(float(r["time_s"]) - f["time_s"]) < 1e-9 and abs(w["sim_s"] - f["time_s"]) < 1e-9, "Clock join failed")
        require(r["action"] == w["decision"]["action"] and r["reason"] == w["decision"]["reason"]
                and abs(float(r["approved_mps"]) - w["decision"]["approved_mps"]) < 1e-11, "Native/CSV decision mismatch")
        for name in poses["link_order"]:
            group = f["poses"][name]
            require(len(group) == len(poses["link_order"][name])
                    and all(len(p)==7 and all(map(math.isfinite,p)) for p in group), "Invalid physical poses")
        require(abs(float(r["x_m"]) - f["poses"]["carrier"][0][0]) < 1e-5, "Wrong carrier axle datum")
        for key, label in (("outgoing", "old"), ("replacement", "new")):
            require(all(abs(x - float(r[label+"_"+axis+"_m"])) < 1e-9 for axis,x in
                        zip("xyz", f["poses"][key][0][:3])), "Pack pose and support row differ")
        def typed(k):
            if k in {"old_surface","new_surface","action","reason","drive_reason"}:
                return r[k]
            return float(r[k])
        samples.append([typed(k) for k in FIELDS])
        events.setdefault(r["action"], i)
        if r["docked"] == "1" and r["stationary"] == "1":
            events.setdefault("DOCK", i)
        if r["id_ok"] == "0" and "ID" in r["reason"]:
            events.setdefault("ID_REFUSAL", i)
    controls = [k for k in native]
    require(control["mode"]!="QNX" or controls == ["station","drive"], "Missing dual native authority")
    return dict(poses=poses, samples=samples, events=events, plan=plan, mode=control["mode"], native=native,
                sequence_count=control["samples"], source=folder.relative_to(ROOT).as_posix(), files=files,
                wrong_id=trial["wrong_id"], step_s=trial["step_s"], released=control["departure_latched"],
                shape=shapes(folder/"world.sdf",poses["link_order"]))


def finish_geometry():
    vehicle=read(UI/"static/endurance-v2.json.gz")
    front=read(UI/"static/carrier-front.json.gz")
    group={"base":front["trim"]["base"]}
    mesh=dict(front["geometry"])
    for link, refs in vehicle["profiles"]["low_centered"].items():
        if link=="base":
            continue
        group[link]=refs+front["trim"].get(link,[])
        mesh.update({ref:vehicle["geometry"][ref] for ref in refs})
    used={ref for refs in group.values() for ref in refs}
    mats={**vehicle["materials"],**front["materials"]}
    geo={ref:mesh[ref] for ref in sorted(used)}
    return dict(geometry=geo,groups=group,materials={k:mats[k] for k in sorted({v["material"] for v in geo.values()})})


def b64(raw):
    return base64.b64encode(raw).decode("ascii")


def build(folders):
    runs=[run(p) for p in folders]
    if len(runs)>1:
        require(runs[0]["files"]["world.sdf"]==runs[1]["files"]["world.sdf"] and not runs[0]["wrong_id"] and runs[1]["wrong_id"],"Unmatched ID comparison")
        audit=read(ARCHIVE/"native-audit.json")
        for folder,r in zip(folders,runs,strict=True):
            measured=audit["runs"][folder.name]
            require(measured["run_id"]==r["poses"]["run_id"] and measured["trial_sha256"]==digest(folder/"trial.json")
                    and measured["mobile_native_sha256"]==digest(folder/"mobile-native.json"),"Independent audit differs")
            r["audit"]={k:measured[k] for k in ("outcome","native_replies","departure_travel_m","postrelease_moving_samples",
                "new_tray_contact_moving_samples","max_postrelease_new_seat_error_m","id_refusal_samples","first_release")}
            r["audit_sha256"]=digest(ARCHIVE/"native-audit.json")
    extension=read(UI/"mixed_dispatch.json")["extension"]
    packing=read(ROOT/"operator_ui/factory_annex.json")["bounds_xy_m"]
    bounds=[packing[1], packing[1]+extension["length_m"], packing[2], packing[3]]
    data=dict(fields=FIELDS,runs=runs,optical=finish_geometry(),extension=extension,bounds=bounds)
    content=(UI/"static/mobile_battery.html").read_text("utf8")
    optics=ROOT/"assets/factory-optics"
    items={"@@DATA@@":b64(gzip.compress(json.dumps(data,separators=(",",":"),allow_nan=False).encode(),compresslevel=9,mtime=0)),
           "@@THREE@@":(UI/"vendor/three-r160/three.min.js").read_text("utf8"),
           "@@LICENSE@@":(UI/"vendor/three-r160/LICENSE").read_text("utf8"),
           "@@HDR@@":b64((optics/"machine_shop_01_1k.hdr").read_bytes()),
           "@@GROUND@@":b64((optics/"concrete_floor_02_diff_1k.jpg").read_bytes()),
           "@@NORMAL@@":b64((optics/"concrete_floor_02_nor_gl_1k.jpg").read_bytes()),
           "@@LAMP@@":factory_hdr_loader()+"\n"+(UI/"static/factory_shop_light.js").read_text("utf8"),
           "@@HALL@@":(UI/"static/outbound_hall.js").read_text("utf8"),
           "@@LOOK@@":(UI/"static/mobile_battery_optics.js").read_text("utf8"),
           "@@VIEW@@":(UI/"static/mobile_battery.js").read_text("utf8")}
    for k,v in items.items():
        require(content.count(k)==1,"Template marker changed "+k)
        content=content.replace(k,v)
    return content.encode("utf8")


def uncompressed_template(html):
    """Allow alternative gzip deflate encodings of the same registered JSON bytes."""
    marker=rb'(<script type="text/plain" id="dataset">)([A-Za-z0-9+/=]+)(</script>)'
    matches=list(re.finditer(marker,html))
    require(len(matches)==1,"Expected a single registered dataset")
    a,b=matches[0].span(2)
    return html[:a],gzip.decompress(base64.b64decode(html[a:b],validate=True)),html[b:]


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    cli.add_argument("--preview",type=Path,help="One commissioning run from this checkout")
    cli.add_argument("--out",type=Path,default=OUT)
    opts=cli.parse_args()
    folders=[opts.preview.resolve()] if opts.preview else [ARCHIVE/"native",ARCHIVE/"native-wrong-id"]
    require(not opts.preview or opts.out.resolve()!=OUT,"Commissioning belongs in a separate output file")
    product=build(folders)
    if opts.check:
        require(uncompressed_template(opts.out.read_bytes())==uncompressed_template(product),"Regenerate mobile battery review")
    else:
        opts.out.parent.mkdir(parents=True,exist_ok=True);opts.out.write_bytes(product)
    print(f"Mobile battery review | {len(product):,} bytes | {hashlib.sha256(product).hexdigest()}")
