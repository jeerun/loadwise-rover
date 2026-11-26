"""Build the self-contained square factory layout from recorded native routing decisions."""
import argparse
import base64
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from operator_ui.export_shipping_door import ARCHIVE, UI, check, digest, payload, read, recording, unpack_page
from operator_ui.export_endurance import factory_hdr_loader
from operator_ui.display_font import display_font
from operator_ui.square_fleet_cargo import build_fleet_cargo
from operator_ui.square_rail_records import public_rail
from operator_ui.practice_edition import recorded_pilot
from operator_ui import export_mobile_battery
from sim.square_layout import surveyed_solids
from sim.endurance import parts

PAGE = ROOT / "submission/Factory-Square.html"
FLEET_PAGE = ROOT / "submission/Fleet-Dispatch.html"
TWIN_PAGE = ROOT / "submission/Twin-Lifts.html"
HISTORICAL_FLEET_JS = "square_fleet_dispatch.4241f42d.js.gz"
HISTORICAL_FLEET_SHA = "14581bfba4bf39b1e7a7cb9f79d3917769180b297ac9915a9f10702e736d8541"
PLANNER = ROOT / "results/endurance-v2/square-dispatch"


def inventory():
    register = read(ROOT/"sim/square_equipment.json")
    models = {}
    mixed = ROOT/"results/endurance-v2/mixed-floor"
    baked = ROOT/"results/endurance-review/mixed-floor/orbit/scene.json.gz"
    mesh = read(baked)
    journal = read(mixed/"poses.json.gz")
    check(mesh["run"]==journal["run_id"] and mesh["poses_sha256"]==digest(mixed/"poses.json.gz"),"A different fleet owns the optical mesh")
    frame = next(f for f in journal["frames"] if f["tick"]==mesh["tick"])
    for key,actors in {"forklift":["rover","pallet"],"scout":["balance_scout"],"carrier":["carrier"]}.items():
        parts = [m for m in mesh["meshes"] if m["actor"] in actors]
        mats = {k:mesh["materials"][k] for k in sorted({p["material"] for p in parts})}
        maps={m[channel] for m in mats.values() for channel in ("albedo","normal") if m.get(channel)}
        models[key]=dict(kind="mixed", parts=parts, materials=mats,images={ref:mesh["images"][ref] for ref in sorted(maps)},
                         link_order={k:journal["link_order"][k] for k in actors},
                         origin=frame["poses"][actors[0]][0][:2]+[0], poses={k:frame["poses"][k] for k in actors},
                         source=dict(run_id=mesh["run"],tick=frame["tick"],time_s=frame["time_s"],optical_sha256=digest(baked),poses_sha256=mesh["poses_sha256"]))
    arm=ROOT/"results/endurance-v2/outbound-arm/native/poses.json.gz"
    j=read(arm);f=next(v for v in j["frames"] if v["tick"]==712)
    models["arm"]=dict(kind="arm",link_order=j["link_order"],poses=f["poses"],origin=f["poses"]["arm"][0][:3],
                       source=dict(run_id=j["run_id"],tick=f["tick"],time_s=f["time_s"],poses_sha256=digest(arm)))
    battery=ROOT/"results/endurance-v2/mobile-battery/native"
    b=export_mobile_battery.run(battery);frame=next(f for f in b["poses"]["frames"] if abs(f["time_s"]-4.90)<1e-8)
    models["battery_carrier"]=dict(kind="battery",model=dict(poses=dict(link_order=b["poses"]["link_order"]),plan=b["plan"],shape=b["shape"]),
                                   finish=export_mobile_battery.finish_geometry(),poses=frame["poses"],origin=frame["poses"]["carrier"][0][:2]+[0],
                                   source=dict(run_id=b["poses"]["run_id"],tick=frame["tick"],time_s=frame["time_s"],poses_sha256=digest(battery/"poses.json.gz")))
    return dict(inventory=register,models=models)


def inputs():
    site = read(ROOT / "sim/factory_square.json")
    bounds = site["bounds_xy_m"]
    check(abs(bounds[1] - bounds[0] - 36) < 1e-8 and abs(bounds[3] - bounds[2] - 36) < 1e-8, "Square survey changed")
    check(set(d["id"] for d in site["departments"]) == set("ABCDEF"), "Six departments required")
    for dept in site["departments"]:
        check((ROOT / "submission" / dept["href"].split("#")[0]).is_file(), "Missing workcell recording")
    shipping_site = read(ROOT / "sim/shipping_f.json")
    rec = recording(ARCHIVE / "nominal", shipping_site)
    frames = rec["poses"]["frames"]
    pick = next(i for i, f in enumerate(frames) if f["tick"] == 528)
    check(rec["samples"][pick][1] == "CROSS" and rec["mode"] == "QNX", "Gate snapshot is missing its recorded decision")
    rec["poses"]["frames"] = [frames[0], frames[pick]]
    rec["samples"] = [rec["samples"][0], rec["samples"][pick]]
    rec.pop("events")
    optical=payload([rec],shipping_site)
    optical["squareFleet"]=inventory()
    optical["fleetCargo"]=build_fleet_cargo()
    optical["pilotSolids"]=surveyed_solids(site,optical["squareFleet"]["inventory"])
    carrier=read(ROOT/"sim/endurance-v2.json")
    optical["pilotVehicle"]={key:carrier[key] for key in ("contact_half_length_m","wheel_radius_m","steer_limit_rad","steer_rate_rad_s")}
    optical["carrierFinishParts"]={p["name"]:p for p in parts("raised_centered")
                                   if p["name"].startswith("arm_") or p["name"] in ("tray","payload")}
    plate_path=ROOT/"results/endurance-review/factory-square/drive-plates/plates.json"
    optical["drivePhotography"]=read(plate_path)
    check(optical["drivePhotography"]["schema"]=="loadwise-square-drive-plates/1"
          and set(optical["drivePhotography"]["views"])=={"start","gate","dock"},
          "The three shipping-aisle cameras require their calibrated, empty-stage capture")
    return site,optical


def planner(source,site):
    report = read(source / "report.json")
    check(read(source / "site.json") == site, "Native planner used a different layout")
    files = {n:digest(source/n) for n in ("site.json", "report.json", "native.json", "requests.json", "wire.json.gz")}
    cases = report["cases"]
    check(isinstance(cases,list) and len(cases)>2 and len(set(c["case"] for c in cases))==len(cases),"Missing native route choices")
    native=read(source/"native.json")
    check(native["guest_identity"]["system"]=="QNX" and native["guest_identity"]["release"]=="8.0.0" and
          native["site_sha256"]==files["site.json"] and native["sample_count"]==len(cases),"Native survey registration failed")
    replies={r["case"]:r["command"].split() for r in read(source/"wire.json.gz")}
    graph = {p["id"]:p["xy_m"] for p in site["nodes"]}
    for case in cases:
        check(case["vehicle"] in site["vehicles"] and all(k in case for k in ("origin","destination","reason","closed_edges","door_open")),"Route case registration mismatch")
        coords = [graph[node] for node in case["waypoints"]]
        check(coords == case["xy_m"], "Displayed route differs from the surveyed graph")
        distance = sum(math.dist(a,b) for a,b in zip(coords,coords[1:]))
        check(abs(distance-case["distance_m"])<.01,"Registered QNX route length differs from plotted path")
        reply=replies[case["case"]]
        check(reply[:3]==["LWSQ1","C",native["run_id"]] and reply[4:6]==[case["decision"],case["reason"]] and
              int(reply[8])==len(coords) and reply[9:-1]==case["waypoints"] and abs(float(reply[6])-distance)<.01,
              "Planner display disagrees with native reply")
    return dict(cases=cases, files=files, source=source.relative_to(ROOT).as_posix(),run_id=native["run_id"],
                raw_wire_b64=base64.b64encode((source/"wire.json.gz").read_bytes()).decode("ascii"))


def build(site,art,dispatch,rail=None,*,fleet=False):
    static = UI/"static"
    data = json.dumps(dict(site=site,shipping=art,dispatch=dispatch,rail=public_rail() if rail is None else rail),separators=(",",":"),allow_nan=False).encode()
    encode = lambda v: base64.b64encode(v).decode("ascii")
    vendor = UI/"vendor/three-r160"
    assets = ROOT/"assets/factory-optics"
    files = ["factory_shop_light.js","factory_interior.js","factory_annex.js","outbound_hall.js","shipping_f_optics.js",
             "shipping_f_van.js","outbound_arm.js","mobile_battery_optics.js","square_asset.js","square_carrier_finish.js",
             "square_factory_optics.js","square_aisle_finish.js","square_live_panel.js","square_drive_camera.js","square_drive_stick.js",
             "square_pilot.js","square_fleet_orders.js","square_fleet_dispatch.js","square_rail_mesh.js","square_rail_desk.js"]
    if fleet:
        files.extend(["fleet_rack_geometry.js", "fleet_carton_finish.js", "fleet_rack_stock.js"])
    scripts = [factory_hdr_loader()]
    for filename in files:
        if filename == "square_fleet_dispatch.js" and not fleet:
            source = gzip.decompress((static/HISTORICAL_FLEET_JS).read_bytes())
            check(hashlib.sha256(source).hexdigest() == HISTORICAL_FLEET_SHA, "Historical dispatch script changed")
            scripts.append(source.decode("utf-8"))
        elif filename == "square_pilot.js":
            # The filmed editions bind the full application, including its driver.
            scripts.append(recorded_pilot().decode("utf-8"))
        elif filename == "fleet_rack_geometry.js":
            from operator_ui.shipping_rack_source import rack_geometry_script
            scripts.append(rack_geometry_script(static))
        else:
            scripts.append((static/filename).read_text("utf-8"))
    values = {"CSS":"\n".join([display_font(),(static/"factory_square.css").read_text("utf8"),(static/"square_console.css").read_text("utf8"),(static/"square_rail.css").read_text("utf8")]),
              "DATA":encode(gzip.compress(data,compresslevel=9,mtime=0)),
              "VIS":(static/"factory_square.js").read_text("utf8"),"THREE":(vendor/"three.min.js").read_text("utf8"),
              "SHARED":"\n".join(scripts),
              "MIT":(vendor/"LICENSE").read_text("utf8"),"GROUND":encode((assets/"concrete_floor_02_diff_1k.jpg").read_bytes()),
              "GRAIN":encode((assets/"concrete_floor_02_nor_gl_1k.jpg").read_bytes()),"PLYWOOD":encode((assets/"plywood_diff_1k.jpg").read_bytes()),
              "HDR":encode((assets/"machine_shop_01_1k.hdr").read_bytes())}
    template = (static/"factory_square.html").read_text("utf8")
    if fleet:
        check(values["VIS"].count("const requested=location.hash;") == 1, "Fleet entry selector changed")
        template=template.replace("<title>Factory floor · LoadWise Rover</title>",
                                  "<title>Fleet dispatch · LoadWise Rover</title>")
        start, end = template.index("<main>"), template.index('<div id="map">')
        template = template[:start] + (static/"fleet_entry.html").read_text("utf8") + template[end:]
        template = template.replace("<body>", '<body class="fleetEdition">')
        values["CSS"] += "\n" + (static/"fleet_entry.css").read_text("utf8")
        values["VIS"]=values["VIS"].replace("const requested=location.hash;",
                                            'const requested=location.hash||"#fleet";')
        fleet_options = "fit:()=>department(null),photo:params.has(\"photo\")"
        check(values["VIS"].count(fleet_options) == 1, "Fleet camera integration changed")
        # Look along the accessible face of the rack so the tier above does not cover the selected carton.
        camera_access = "camera,focusRack:(point,scale)=>{streetView=false;focus=point;zoom=scale;az=-1.39;el=scale>.10?.30:.19;render();},"
        fitting = "function fitCamera(){"
        check(values["VIS"].count(fitting) == 1, "Factory orthographic camera changed")
        # The overview camera sits 88 m from its target. In the rack cutaway retain the last
        # 2.2 m in front of that target; omitting the foreground conveyor exposes the low shelves.
        values["VIS"] = values["VIS"].replace(fitting, fitting + '\n    cam.near=dept==="F"&&focus?.length===3&&document.body.dataset.fleetStockLens?85.8:.3;')
        recorded_lift = read(ROOT / "results/endurance-v2/floor-lift/report.json")["runs"]["nominal"]
        height_reference = json.dumps(recorded_lift["terminal_tray_top_m"], allow_nan=False)
        values["VIS"] = values["VIS"].replace(fleet_options, camera_access + "floorLiftReferenceM:" + height_reference + "," + fleet_options)
        if TWIN_PAGE.is_file():
            twin=ROOT/"results/endurance-v2/twin-forklift"
            check(all((twin/case/"native.json").is_file() for case in ("native","native-offset")),
                  "Both native twin-forklift cases are required for the fleet evidence link")
            entry='fit:()=>department(null),photo:params.has("photo")});'
            check(values["VIS"].count(entry)==1 and 'id="fleetNativeLifts"' in values["SHARED"],
                  "Missing evidence link position in the fleet workspace")
            values["VIS"]=values["VIS"].replace(entry, entry+"""
  const liftLink=document.createElement("a");
  liftLink.href="Twin-Lifts.html";
  liftLink.textContent="Inspect two lifts in Gazebo and QNX ↗";
  document.getElementById("fleetNativeLifts").append(liftLink);""")
    for key,val in values.items():
        token = "@@"+key+"@@"
        check(template.count(token)==1,"Missing square dispatch template field "+key)
        template = template.replace(token,val)
    return template.encode()


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--check",action="store_true");cli.add_argument("--out",type=Path)
    cli.add_argument("--fleet",action="store_true",help="Build the fleet operations edition with dispatch open by default")
    cli.add_argument("--layout-preview",action="store_true",help="Inspect the surveyed optics before native route results exist; requires an explicit build output")
    opts=cli.parse_args();opts.out=opts.out or (FLEET_PAGE if opts.fleet else PAGE);survey,art=inputs()
    if opts.layout_preview:
        check(opts.out.resolve().is_relative_to(ROOT/"build"),"A commissioning layout goes under build/")
        dispatch=dict(cases=[],source="",files={})
    else:
        dispatch=planner(PLANNER,survey)
    raw=build(survey,art,dispatch,fleet=opts.fleet)
    if opts.check:
        check(unpack_page(opts.out.read_bytes())==unpack_page(raw),"Rebuild "+opts.out.name)
    else:
        opts.out.parent.mkdir(parents=True,exist_ok=True);opts.out.write_bytes(raw)
    print(opts.out.name,opts.out.stat().st_size,"bytes",digest(opts.out))
