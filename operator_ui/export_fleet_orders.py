"""Add task-first fleet controls to the signed, offline pallet map."""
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
from operator_ui.practice_edition import current_practice
from operator_ui.rack_order_edition import rack_order_edition
from operator_ui.factory_shelf_catalog import build_shelf_catalog
from operator_ui.factory_conveyor_control import conveyor_record
from operator_ui.workcell_photos import read_strip

SOURCE = ROOT / "submission" / "Pallet-Fleet.html"
PAGE = ROOT / "submission" / "Fleet-Orders.html"
STATIC = ROOT / "operator_ui" / "static"
ROUTES = ROOT / "results" / "endurance-v2" / "square-dispatch"


def control_room_facts(data):
    """Quote the recorded QNX route-admission run that every route on the map comes from."""
    report = json.loads((ROUTES / "report.json").read_bytes())
    native = json.loads((ROUTES / "native.json").read_bytes())
    guest = native["guest_identity"]
    counts = report["counts"]
    if (report["mode"] != "QNX" or native["mode"] != "QNX" or report["run_id"] != native["run_id"]
            or data["dispatch"]["run_id"] != report["run_id"] or native["exit_code"] != 0
            or counts["ADMIT"] + counts["HOLD"] != native["sample_count"]
            or len(report["cases"]) != native["sample_count"] or guest["system"] != "QNX"
            or report["site_sha256"] != native["site_sha256"]
            or report["wire_sha256"] != native["files"]["wire.json.gz"]
            or report["wire_sha256"] != data["dispatch"]["files"]["wire.json.gz"]):
        raise ValueError("The map's routes and the recorded QNX route-admission run disagree")
    return {"guest": f'{guest["system"]} {guest["release"]} {guest["processor"]}', "route_run": report["run_id"],
            "route_site_sha256": report["site_sha256"], "route_wire_sha256": report["wire_sha256"],
            "requests": native["sample_count"], "admitted": counts["ADMIT"], "held": counts["HOLD"]}


def operator_map_edits():
    hook = '  for(const el of document.querySelectorAll("[data-mode]"))el.onclick='
    binding = """  const bindNavigation = () => installFleetMapNavigation({
    area, canvas, plan, project, getZoom: () => zoom, orbitView: () => mode === "orbit",
    enabled: () => fleet?.active && !streetView && !rail?.following && !params.has("photo"),
    setView(x, y, scale) {
      focus = [Math.max(xmin-3, Math.min(xmax+3, x)), Math.max(ymin-3, Math.min(ymax+3, y))];
      zoom = scale; render();
    },
    rotate(dx, dy) {
      az -= dx * .007;
      el = Math.max(.25, Math.min(1.4, (el ?? overviewElevation()) + dy * .006)); render();
    },
    fit: () => $("whole").click()
  });
  if (typeof installFleetMapNavigation === "function") bindNavigation();
  else window.addEventListener("loadwise:map-navigation-ready", bindNavigation, {once:true});
"""
    order_row = "    history.push({order:serial,vehicle:id,from:a.station,to:destination,"
    # Persist the fields of this particular reply before another order replaces
    # the actor's job. A held route has no traversed distance or side clearance.
    receipt = """    const evidence = {};
    if (typeof c.reason === "string" && c.reason) evidence.reason = c.reason;
    const fields = ["required_margin_m", "guest_decision_ns", "host_roundtrip_ns"];
    if (c.decision === "ADMIT") fields.push("distance_m", "min_clearance_m");
    for (const field of fields) {
      if (Number.isFinite(c[field]) && c[field] >= 0) evidence[field] = c[field];
    }
    if (live && typeof c.request === "string" && typeof c.reply === "string") {
      evidence.request = c.request;
      evidence.reply = c.reply;
    }
"""
    fleet_ready = "  window.squareFleetInspection=info;"
    camera_scene = """  window.fleetTelemetrySnapshot = () => ({...model.snapshot(), selected, paused});
  window.fleetVehicleCameraScene = () => ({
    T, world, reg, stage, rigs, trails, actors: model.actors,
    active: () => active, paused: () => paused, selected: () => selected, clock: () => model.time
  });
"""
    map_painted = "    fleet?.positionPins();"
    map_start = """  function render(){
    if($("pilot")?.open||!area.clientWidth)return;
    rail?.sync(fleet?.active);"""
    budget_covered_map = """
    // The onboard viewer covers the map except for its 4 Hz return thumbnail.
    // The fleet still advances and synchronizes its rigs on every animation frame.
    if (fleet?.active && $("fleetCameras")?.dataset.view === "camera") {
      const now = performance.now();
      if (now - lastCoveredMapPaint < 200) return;
      lastCoveredMapPaint = now;
    } else {
      lastCoveredMapPaint = -Infinity;
    }"""
    map_resize = "gl.setSize(area.clientWidth,area.clientHeight,false);gl.render(world,camera());"
    size_if_changed = """const w = area.clientWidth, h = area.clientHeight, ratio = gl.getPixelRatio();
      if (canvas.width !== Math.floor(w * ratio) || canvas.height !== Math.floor(h * ratio)) {
        gl.setSize(w, h, false);
      }
      gl.render(world,camera());"""
    stage_ready = "for(const a of model.actors.values())makeRig(a);world.add(stage);"
    workshop_lighting = """const finishWorkshop = () => installFleetWorkshopLighting(T, world, rigs, site, shipping, reg);
      if (typeof installFleetWorkshopLighting === "function") finishWorkshop();
      else window.addEventListener("loadwise:workshop-ready", finishWorkshop, {once:true});"""
    return {hook: binding + hook, order_row: receipt + order_row + "route_evidence:Object.freeze(evidence),",
            fleet_ready: camera_scene + fleet_ready,
            map_start: "  let lastCoveredMapPaint = -Infinity;\n" + map_start + budget_covered_map,
            map_resize: size_if_changed,
            stage_ready: stage_ready + workshop_lighting,
            map_painted: '    window.observeFleetMapCanvas?.(mode === "plan" || !gl ? plan : canvas);\n' + map_painted}


def render():
    original = SOURCE.read_bytes()
    if original.count(b"</body>") != 1 or b'id="deliveryEdition"' in original:
        raise ValueError("Expected the original pallet fleet document")
    embedded = re.search(rb'<script id="records" type="text/plain">([^<]+)</script>', original)
    if embedded is None:
        raise ValueError("The pallet map is missing its registered route records")
    data = json.loads(gzip.decompress(base64.b64decode(embedded[1], validate=True)))
    # The hosted cameras consume this exact map. Refuse a mixed survey
    # before signing any geometry, routes or operator views.
    if data["site"] != json.loads((ROOT / "sim/factory_square.json").read_bytes()):
        raise ValueError("The recorded fleet map and the factory survey differ")
    catalog = data["shipping"]["fleetCargo"]
    choices = {
        "departments": data["site"]["departments"],
        "shelves": build_shelf_catalog(data),
        "conveyor": conveyor_record(),
        "loads": [{key: load[key] for key in ("id", "name", "mass_kg", "vehicles")}
                  for load in catalog["loads"] if load["id"] in ("loaded-pallet", "parts-case", "travel")],
        "stations": data["site"]["stations"],
        "height_m": {key: surface["height_m"] for key, surface in catalog["surfaces"].items()},
        "routes": [[r["vehicle"], r["origin_station"], r["destination"], r["door_open"], r["distance_m"]]
                   for r in data["dispatch"]["cases"] if r["decision"] == "ADMIT"
                   and not r["closed_edges"] and r["input_age_ms"] == 0],
    }
    payload = json.dumps(choices, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    digest = hashlib.sha256(original).hexdigest()
    style = (STATIC / "pallet_orders.css").read_text(encoding="utf-8")
    style += "\n" + (STATIC / "rack_slot_desk.css").read_text(encoding="utf-8")
    for name in ("factory_controls.css", "factory_shelf_directory.css", "factory_conveyor_control.css",
                 "fleet_control_room.css", "fleet_camera_dock.css"):
        style += "\n" + (STATIC / name).read_text(encoding="utf-8")
    strip = base64.b64encode(read_strip()).decode("ascii")
    style += "\n.workcellSurfaces{--workcell-strip:url(data:image/jpeg;base64," + strip + ")}"
    brand = (STATIC / "fleet_brand.css").read_text(encoding="utf-8")
    ident = (STATIC / "loadwise_ident.html").read_text(encoding="utf-8").strip()
    script = "\n".join((STATIC / name).read_text(encoding="utf-8")
                       for name in ("fleet_shift_log.js", "rack_slot_desk.js", "factory_shelf_directory.js",
                                    "factory_berth_release.js", "factory_conveyor_control.js", "factory_rail_control.js",
                                    "factory_controls.js", "fleet_map_navigation.js", "fleet_route_exchange.js",
                                    "fleet_command_feed.js", "fleet_wire_console.js", "fleet_motion_monitor.js",
                                    "fleet_workshop_lighting.js", "fleet_vehicle_cameras.js", "fleet_camera_dock.js",
                                    "pallet_orders.js", "fleet_control_room.js"))
    facts = json.dumps(control_room_facts(data), separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    block = (f'<style id="deliveryStyle">{style}\n{brand}</style>\n'
             f'<script id="deliveryCatalog" type="application/json">{payload}</script>\n'
             f'<script id="controlRoomFacts" type="application/json">{facts}</script>\n'
             f'<script id="deliveryEdition" data-pallet-sha256="{digest}">\n{script}\n</script>\n{ident}\n')
    current = rack_order_edition(current_practice(original))
    for hook, replacement in operator_map_edits().items():
        if current.count(hook.encode()) != 1:
            raise ValueError(f"Expected one operator map binding for {hook!r}")
        current = current.replace(hook.encode(), replacement.encode())
    return current.replace(b"</body>", block.encode("utf-8") + b"</body>")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    result = render()
    if args.check:
        if PAGE.read_bytes() != result:
            raise SystemExit("Regenerate submission/Fleet-Orders.html")
    else:
        PAGE.write_bytes(result)
    print(PAGE.name, len(result), "bytes", hashlib.sha256(result).hexdigest())
