"""Integrate a direct shelf-to-PT1 job with the interactive order map.

The signed offline fleet, its two workcell scripts and their historical
receipts are inputs. Apply the same hooks for a local preview and on Pages.
"""

import argparse
import base64
import csv
import gzip
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

from operator_ui import export_fleet_orders, export_freight_orders
from operator_ui.rack_order_edition import PLAN, ROOT, STATIC

RELAY = "submission/factory-relay.js"
BALANCE = "submission/relay-balance.js"
WHEELS = "submission/relay-wheels.js"
FOOTPRINT = "submission/relay-footprint.js"
CELL = "submission/relay-freight.js"
OPTICS = "submission/relay-rollers.js"
APP = "submission/Fleet-Orders.html"


def source(name):
    return (STATIC / ("rack_carrier_" + name)).read_text(encoding="utf-8").rstrip()


def apply(text, bindings):
    for before, after in bindings.items():
        if text.count(before) != 1:
            raise ValueError(f"Expected one relay attachment point for {before[:80]!r}, found {text.count(before)}")
        text = text.replace(before, after, 1)
    return text


def tines():
    setup = json.loads(PLAN.read_bytes())
    reference = PLAN.parent / setup["conditions"][0] / "world.sdf"
    world = ElementTree.parse(reference)
    parts = [
        {"size": list(map(float, part.findtext("geometry/box/size").split())),
         "pose": list(map(float, part.findtext("pose").split()))}
        for part in world.findall(".//model[@name='rover']/link[@name='fork']/collision")
        if part.attrib["name"].startswith("tine_")
    ]
    if len(parts) != 2:
        raise ValueError("Expected the two rack truck tines")
    return parts


def steering():
    """Read joint limits and wheel travel geometry from the registered rack rig."""
    setup = json.loads(PLAN.read_bytes())
    model = ElementTree.parse(PLAN.parent / setup["conditions"][0] / "world.sdf").find(".//model[@name='rover']")
    wheels = []
    for suffix in ("fl", "fr", "rl", "rr"):
        link = model.find(f"link[@name='wheel_{suffix}']")
        joint = model.find(f"joint[@name='steer_{suffix}']")
        spin = model.find(f"joint[@name='spin_{suffix}']")
        if joint.findtext("axis/xyz") != "0 0 1" or spin.findtext("axis/xyz") != "0 1 0":
            raise ValueError("New wheel axes require a new rack manoeuvre")
        limit = joint.find("axis/limit")
        wheels.append(dict(
            id=suffix,
            radius_m=float(link.findtext("collision[@name='tire']/geometry/sphere/radius")),
            min_rad=float(limit.findtext("lower")), max_rad=float(limit.findtext("upper")),
        ))
    # Browser motion assumptions. The historical SDF supplies angles but no
    # finite steering velocity. Stop completely before changing the angle.
    return dict(wheels=wheels, slew_rad_s=1.2, acceleration_rad_s2=3.0, reserve_rad=.10)


def rack_edits():
    """Share the original rack reservation, load IDs, visible stock and clock."""
    truck = '  return {preview,submit,cancel,update,reset,snapshot,subscribe,reserveFreight,'
    return {
        '"truck_link_poses":{': '"direct_steer":' + json.dumps(steering(), separators=(",", ":")) +
            ',"tines":' + json.dumps(tines(), separators=(",", ":"), allow_nan=False) + ',"truck_link_poses":{',
        "let freightPickupTicket=null;": "let freightPickupTicket=null, relay=null;",
        'if(active) return deny("busy","The reach truck': 'if(active||relay) return deny("busy","The reach truck',
        "const executing=active?history.at(-1):null;": "const executing=active?history.at(-1):null, truck=relay||executing;",
        """held_load:executing?.picked_s!=null?{...parcels.get(executing.cargo_id).load}:null,
      vehicle_xy_m:executing?executing.vehicle_xy_m:[...rest.xy],mast_m:executing?executing.mast_m:rest.mast,
      vehicle_heading_rad:Math.PI/2,""":
            """relay:relay?copy(relay):null,
      held_load:(relay?.on_forks||executing?.picked_s!=null)?{...parcels.get(truck.cargo_id).load}:null,
      vehicle_xy_m:truck?[...truck.vehicle_xy_m]:[...rest.xy],mast_m:truck?truck.mast_m:rest.mast,
      vehicle_heading_rad:relay?.vehicle_heading_rad??Math.PI/2,""",
        "freightClaims.clear();handedOff.clear();": "relay=null;freightClaims.clear();handedOff.clear();",
        "if(!ticket || active || freightClaims.size": "if(!ticket || active || relay || freightClaims.size",
        truck: source("inventory.js") + "\n" + truck + "relaySource,reserveRelay,trackRelay,receiveRelay,",
        "get busy(){return active!==null;}": "get busy(){return active!==null||relay!==null;}",
        "const busy = rack.busy;": "window.factoryWorkcells?.stepRelay?.(dt);\n      const busy = rack.busy;",
    }


def scene_edits():
    scene = (STATIC / "rack_slot_scene.js").read_text(encoding="utf-8")
    place = scene[scene.index("  function placeCargo("):scene.index("  return state =>")].rstrip()
    return {
        "const tmp = new T.Vector3(), start = new T.Vector3();": "const placement=new T.Matrix4(), around=new T.Matrix4();",
        "const timber = new T.MeshStandardMaterial({color:0xa47f54,roughness:.84});": """
  const surfaces = fleetPackingMaterials(world);
  const timber = surfaces.timber || new T.MeshStandardMaterial({color:0xa47f54,roughness:.84});
  if(surfaces.fibre) {
    const stock = new Set(registry.items.flatMap(item=>item.parts.map(p=>p.mesh)));
    for (const mesh of stock) if(mesh.material.name==="Shipping / kraft") mesh.material=surfaces.fibre;
  }""",
        "wood.frustumCulled = false; group.add(wood);": """wood.frustumCulled = false; group.add(wood);
  wood.castShadow=wood.receiveShadow=true;
  const stands=new T.Group();stands.name="Removable receiving stands";group.add(stands);""",
        "part.scale.set(w,d,h); group.add(part);": "part.scale.set(w,d,h); stands.add(part);",
        "instance:part.instanceId,matrix:origin.clone(),": "instance:part.instanceId,global:mesh.matrixWorld.clone().multiply(origin),",
        place: '  group.userData.inspection = {byCargo, timber, prints, box};\n' + source("placement.js"),
        'return {pos, original:pos.array.slice(), stride:pos.count/registry.items.length};':
            'return {mesh, pos, original:pos.array.slice(), stride:pos.count/registry.items.length};',
        "    const job = state.active;": """    stands.visible=!state.relay;
    if (state.relay?.picked) {
      const r=state.relay;
      placeCargo(r.cargo_id,r.cargo_center_xyz_m,changed,r.cargo_yaw_rad);
    }
    const job = state.active;""",
        "anchors.set(name,joint);": 'anchors.set(name,joint);joint.name="F-RT/"+name;',
        "anchor.add(mesh);\n    }\n  };\n  const loader=": """anchor.add(mesh);
    }
    const shade=window.fleetContactShade?.(root);
    if (shade) {shade.raycast=()=>{};root.add(shade);}
  };
  const loader=""",
        "    anchors.get(\"fork\").position.z=state.mast_m;": """    anchors.get("fork").position.z=state.mast_m;
    plan.direct_steer.wheels.forEach(({id},i)=>{
      const angle=state.relay?.steer_rad?.[i]??0;
      anchors.get("knuckle_"+id).rotation.z=angle;
      anchors.get("wheel_"+id).rotation.set(0,state.relay?.roll_rad?.[i]??0,angle,"ZYX");
    });""",
        "root.position.set(...state.vehicle_xy_m,.005);": """root.rotation.z=state.vehicle_heading_rad;
    root.position.set(...state.vehicle_xy_m,state.relay?0:.005);""",
        r"rover\/wheel_(?:fl|fr|rl|rr)|balance_scout\/(?:left|right))$/.test(link.name)":
            r"(?:rover|F-RT)\/wheel_(?:fl|fr|rl|rr)|balance_scout\/(?:left|right)|(?:Power wheel|Fork load roller) -?1)$/.test(link.name)",
        "const footprints = new Map();": "const footprints = new Map();\n  window.fleetContactShade=footprint;",
        "function installFleetWorkshopLighting(": source("materials.js") + "\nfunction installFleetWorkshopLighting(",
        "    rail?.positionPin();": """    rail?.positionPin();
    if(window.paintRackRoute) {
      const width=area.clientWidth,height=area.clientHeight;
      window.paintRackRoute((x,y,z=0)=>project(x,y,z,width,height));
    }""",
        "      gl.render(world,camera());": """      const relayLens=window.rackRelayCamera?.(w,h);
      if(relayLens) window.renderRackRelay(gl,relayLens);
      else if(window.renderFleetView) window.renderFleetView(gl,world,camera());
      else gl.render(world,camera());""",
    }


def desk_edits(assets):
    slot = '<p id="rackSlotFeedback"'
    opener = 'find("rackSlotMap").onclick ='
    loader = "const el=document.createElement(\"script\");el.src=src;el.onload=resolve;"
    pins = {Path(k).name: "sha256-" + base64.b64encode(hashlib.sha256(v).digest()).decode()
            for k, v in assets.items()}
    verified = loader + """
        const hashes=""" + json.dumps(pins, separators=(",", ":")) + """;
        if (location.protocol!=="file:" && hashes[src]) {
          el.integrity=hashes[src];el.crossOrigin="anonymous";
        }"""
    return {
        slot: '<button type="button" id="rackDirect" aria-haspopup="dialog">Relay this box to West →</button>\n      '+slot,
        'setText(find("rackSlotTruck"),state.active': '''find("rackDirect").hidden = !window.factoryWorkcells?.openRelay || operation !== "pick";
    find("rackDirect").disabled = !slot.cargo_id || Boolean(slot.reserved_by || state.active || state.relay);
    setText(find("rackSlotTruck"),state.relay ? "On relay" : state.active''',
        opener: 'find("rackDirect").onclick = () => {close();window.factoryWorkcells.openRelay(slotId);};\n  '+opener,
        "if(fetching)return;": "if(fetching)return fetching;",
        loader: verified,
        'if(!window.LoadWiseRailLoading)await script("factory-rollers.js");':
            'if(!window.LoadWiseRailLoading)await script("relay-rollers.js");',
        'if(!window.mountFactoryFreightJobs)await script("factory-freight.js");':
            '''if(!window.installCarrierDesk)await script("factory-relay.js");
      if(!window.installReachLens)await script("relay-balance.js");
      let floorTask;
      window.loadReachFloor=async()=>{
        if(!window.mountReachFloor){
          floorTask??=(async()=>{await script("relay-footprint.js");})().finally(()=>{floorTask=null;});
          await floorTask;
        }
        return window.mountReachFloor;
      };
      window.loadReachWheels=async()=>{
        if(!window.mountReachWheels)await script("relay-wheels.js");
        return window.mountReachWheels;
      };
      if(!window.mountFactoryFreightJobs)await script("relay-freight.js");''',
        "}).finally(()=>{fetching=null;});": "}).finally(()=>{fetching=null;});\n    return fetching;",
        '  return {open,receiveCase,focusCargo(id){if(!freight)return;open("receiving");freight.focusCargo(id);},':
            source("loader.js"),
        "freight?.reset();rail?.reset();": "direct?.reset();freight?.reset();rail?.reset();",
        "freight_orders:freight?.snapshot()": """direct_delivery:freight?.relay.state()??null,west_receipts:freight?.relay.receipts()??[],
    freight_orders:freight?.snapshot()""",
        "    window.factoryWorkcells=plant;": "    window.factoryWorkcells=plant;\n" + source("launch.js"),
        'if (entry.searchParams.has("rack"))': '''if (entry.searchParams.has("relay")) plant.openRelay(entry.searchParams.get("relay"));
    else if (entry.searchParams.has("rack"))''',
    }


def rollers():
    from operator_ui.paired_optics_build import checked_bundle
    # Reuse PT1 from the recorded workcell. The original inventory renderer
    # owns the small pallet and carton throughout this special delivery.
    edits = {
        "path.computeLineDistances();root.add(path);": 'path.name="PT1 floor route";path.computeLineDistances();root.add(path);',
        "const truck=createTruck(T,root,equipment.feeder.vehicle);": """const truck=createTruck(T,root,equipment.feeder.vehicle);
  const shade=window.fleetContactShade?.(truck.body);
  if(shade){shade.raycast=()=>{};truck.body.add(shade);}""",
        "const board=new T.MeshStandardMaterial({color:0xae8963": "const board=fleetPackingMaterials(world).timber||new T.MeshStandardMaterial({color:0xae8963",
        "    let g=goods.get(id);": "    let g=goods.get(id);\n" + source("deck.js"),
        "    g.group.visible=true;g.group.position.set(xyz[0]": "    g.body.visible=g.band.visible=true;\n    g.group.visible=true;g.group.position.set(xyz[0]",
        "trace.hidden=!(rows.length&&visible);": "trace.hidden=state?.direct||!(rows.length&&visible);",
        "if(goods.get(item.unit_id)?.group.visible)": "if(!item.direct&&goods.get(item.unit_id)?.group.visible)",
    }
    machines = apply(export_freight_orders.render_machines().decode(), edits)
    return (machines + "\n").encode() + checked_bundle(bundle="relay-finish")


def road_edits():
    return {
        '  let mode="";': source("road.js"),
        'occupy(){mode="transfer";}': 'occupy(pad){reserved=covered(pad);mode="transfer";}',
        "blocker(actors){": "blocker(actors,pad){\n      const area=covered(pad);",
        "if(cover.some(b=>overlaps(body,b)))": "if(area.some(b=>overlaps(body,b)))",
        "crossing(a.path,a.radius,cover)": "crossing(a.path,a.radius,area)",
        'mode==="parked"?parked:cover': 'mode==="parked"?parked:reserved',
    }


def workcell():
    before = '  function start(){\n    if(phase!=="draft"||at!=="west")return;'
    after = source("workcell.js") + """
  function start(){
    if(relay.busy()) throw Error("PT1 is on a direct delivery. Finish that delivery first.");
    if(phase!=="draft"||at!=="west")return;"""
    edits = {
        before: after,
        "  function advance(dt){": "  function advance(dt){\n    if(relay.busy())return;",
        "function snapshot(){const deck=mapState();": """function snapshot(){
    if(relay.busy())return {phase:"direct",deck:relay.deck(),authority:"browser handling model",
      road_reservation:road.mode,relay:relay.state(),history:structuredClone(history),delivered:structuredClone(delivered)};
    const deck=mapState();""",
        'el("notice").textContent=notice;': '''if(relay.busy())el("go").disabled=true;
    el("notice").textContent=relay.busy()?"PT1 is on a direct delivery. Follow it on the map.":notice;''',
        "    road.clear();": "    relay.reset();road.clear();",
        "seed();paint();return {advance,reset,paint,focusCargo,snapshot,ownsDeck:()=>occupied};":
            "seed();paint();return {relay,advance,reset,paint,focusCargo,snapshot,ownsDeck:()=>occupied||relay.busy()};",
        'const equipment={"transferRoute":': 'const equipment={"relay_turn_radius_m":' + str(turn_radius()) + ',"transferRoute":',
    }
    return apply(export_freight_orders.render().decode(), road_edits() | edits).encode()


def turn_radius():
    plan = json.loads((ROOT / "results/endurance-v2/shipping-loaded-turn/plan.json").read_bytes())
    return 1 / plan["requested_left_curvature_per_m"]


def turn_excerpt():
    """Bind the explicit, separate turn example to the native log and trace."""
    folder = ROOT / "results/endurance-v2/shipping-loaded-turn/native-high"
    trial = json.loads((folder / "trial.json").read_bytes())
    run = trial["run_id"]
    donor = ROOT / "results/endurance-v2/shipping-pallet-matrix/F-N2-L3-B5/trial.json"
    if trial["mode"] != "QNX" or trial["donor_run"] != json.loads(donor.read_bytes())["run_id"]:
        raise ValueError("Expected the recorded native turn from F-N2-L3-B5")

    def read(name):
        raw = (folder / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != trial["files"][name]:
            raise ValueError(f"Changed native turn record {name}")
        return raw

    trace = {int(r["seq"]): r for r in csv.DictReader(read("trace.csv").decode().splitlines())}
    wire = {r["seq"]: r for r in json.loads(gzip.decompress(read("wire.json.gz")))}
    rows = []
    for seq, reason in ((75, "SET_TRAVEL_HEIGHT"), (686, "ADMIT"), (754, "ADMIT")):
        row = trace[seq]
        command = wire[seq]["command"].split()
        request = wire[seq]["request"].split()
        wanted = [float(row[k]) for k in ("time_s", "requested_speed_mps", "requested_curvature_inv_m",
                                           "speed_mps", "mast_m", "mast_mps")]
        allowed = [float(row[k]) for k in ("approved_speed_mps", "approved_curvature_inv_m", "mast_goal_m")]
        if (request[:4] != ["LWLT1", run, trial["world_sha256"], str(seq)]
                or list(map(float, request[4:])) != wanted or row["reason"] != reason
                or command[:5] != ["LWLT1", "C", run, str(seq), reason]
                or list(map(float, command[5:])) != allowed):
            raise ValueError(f"Turn sample disagrees with the native log at {seq}")
        rows.append(dict(seq=seq, time=wanted[0], mast=wanted[4], request=wanted[1],
                         approved=allowed[0], measured=wanted[3], reply=reason))
    return dict(run=run, kg=trial["mass_readback_kg"]["selected_carton"]["parcel"], rows=rows)


def controller():
    from operator_ui.paired_optics_build import checked_bundle
    room = json.loads((ROOT / "sim/shipping_f.json").read_bytes())
    geometry = {key: room[key] for key in ("bounds_xy_m", "shell")}
    # Loaded with the two workcell assets on request.
    return ("""(() => {
"use strict";
const style=document.createElement("style");
style.textContent=""" + json.dumps(source("desk.css")) + """;
document.head.append(style);
const turnExample=""" + json.dumps(turn_excerpt(), separators=(",", ":")) + """;
const relayRoom=""" + json.dumps(geometry, separators=(",", ":")) + """;
const {railLoadingLayout,railLoadingStroke}=window.LoadWiseRailLoading;
window.bindRackCarrier=function(freightRouteMotion) {
const checkWithdrawal=window.checkRackWithdrawal;
""" + source("relay.js") + """
return createRackCarrierRelay;
};
""" + checked_bundle(bundle="relay-desk").decode() + "\n})();\n").encode()


def balance():
    from operator_ui import reach_balance
    from operator_ui.paired_optics_build import checked_bundle
    model = reach_balance.spec()
    settings = {"rig": model, "historySet": reach_balance.recordings(model)}
    config = json.dumps(settings, separators=(",", ":"), allow_nan=False)
    # Store repeated CSS fragments once in the 64 KiB lazy chunk, preserving
    # specificity. Restore them before the browser sees the stylesheet.
    sheet = source("lens.css")
    aliases = {"#!": "#rackRelay", "#@": "#reachPanel", "#%": ".testContact", "#~": ".balanceTools",
               "#^": ".wheelDetail", "#=": ".tireReadings", "#?": ".reachLines", "#+": ".reachHUD",
               "#&": ".benchSwitch", "#|": ".benchCaption", "#$": ".traceValues", "#>": ".benchPair",
               "#A": "font-size:", "#B": "background:", "#C": "var(--mint)", "#D": "display:"}
    compact, restore = "\n".join(line.strip() for line in sheet.splitlines()), ""
    for alias, selector in aliases.items():
        if alias in sheet or any(alias in other for other in aliases if alias != other):
            raise ValueError("Reserved rack selector alias in lens.css")
        compact = compact.replace(selector, alias)
        restore += f".replaceAll('{alias}','{selector}')"
    return ("(() => {\n\"use strict\";\nconst {rig,historySet}=" + config + ";\n"
            "const css=document.createElement('style');css.textContent="
            + json.dumps(compact) + restore + ";document.head.append(css);\n"
            + checked_bundle(bundle="reach-lens").decode("utf-8")
            + "\nwindow.checkRackWithdrawal=screenWithdrawal.bind(null,rig);\n})();\n").encode()


def wheel_display():
    from operator_ui.reach_balance import contact_readings
    data = json.dumps(contact_readings(), separators=(",", ":"), allow_nan=False)
    return ("(() => {\n\"use strict\";\nconst sources=" + data + ";\nconst sheet="
            + json.dumps(source("wheels.css")) + ";\n" + source("wheels.js") + "\n})();\n").encode()


def footprint_display():
    from operator_ui.reach_balance import native_footprint
    data = json.dumps(native_footprint(), separators=(",", ":"), allow_nan=False)
    return ("(() => {\n\"use strict\";\nconst evidence=" + data + ";\nconst sheet="
            + json.dumps(source("footprint.css")) + ";\n" + source("footprint.js") + "\n})();\n").encode()


def register(files):
    assets = {OPTICS: rollers(), CELL: workcell(), RELAY: controller(), BALANCE: balance(),
              WHEELS: wheel_display(), FOOTPRINT: footprint_display()}
    if files.keys() & assets.keys():
        raise ValueError("Duplicate relay assets")
    files.update(assets)
    return rack_edits() | scene_edits() | desk_edits(assets)


def offline():
    files = {}
    edits = register(files)
    files[APP] = apply(export_fleet_orders.render().decode(), edits).encode()
    return files


def models():
    from operator_ui import reach_balance
    # The no-browser test executes the actual functions used in the public bindings.
    inventory = (STATIC / "rack_slot_orders.js").read_text(encoding="utf-8")
    edits = {k:v for k,v in rack_edits().items() if k in inventory}
    road = (STATIC / "freight_transfer_sequence.js").read_text(encoding="utf-8")
    return {"inventory":apply(inventory, edits), "road":apply(road, road_edits()), "rig":reach_balance.spec(),
            "tines":tines(), "steering":steering(), "radius":turn_radius()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Private preview folder under build")
    parser.add_argument("--models", action="store_true")
    args = parser.parse_args()
    if args.models:
        print(json.dumps(models(), ensure_ascii=True))
    elif args.out:
        base = args.out.resolve()
        if not base.is_relative_to((ROOT / "build").resolve()):
            parser.error("Choose a folder under build")
        truck = "results/endurance-review/pallet-rack/truck.js"
        plot = "results/endurance-v2/shipping-loaded-turn/loaded-turn.png"
        journal = "results/endurance-v2/shipping-loaded-turn/native-high/wire.json.gz"
        from operator_ui import reach_balance
        inputs = {truck, plot, journal}
        for case, run in reach_balance.recordings(reach_balance.spec())["runs"].items():
            inputs.update(f"results/endurance-v2/shipping-loaded-turn/{case}/{f}" for f in run["files"])
        for name, data in (offline() | {f: (ROOT / f).read_bytes() for f in sorted(inputs)}).items():
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(name, len(data), hashlib.sha256(data).hexdigest())
    else:
        parser.error("Specify --out or --models")
