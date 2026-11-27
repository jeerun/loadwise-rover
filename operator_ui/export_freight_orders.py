"""Build the on-demand west receiving workcell from the registered equipment."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
ASSET = ROOT / "submission/factory-freight.js"
MACHINES = ROOT / "submission/factory-rollers.js"
ARCHIVE = ROOT / "results/endurance-v2/freight-berth/native"


def equipment():
    trial = json.loads((ARCHIVE / "trial.json").read_bytes())
    freight = ElementTree.parse(ARCHIVE / "world.sdf").find(".//model[@name='freight']/link[@name='pallet']")
    board = freight.find("collision[@name='top_board']")
    if board is None:
        board = next(c for c in freight.findall("collision") if "top_board" in c.get("name"))
    deck_top = float(board.findtext("pose").split()[2]) + float(board.findtext("geometry/box/size").split()[2])/2
    # SDF aggregates the secured bin and support into one rigid body. Its component
    # mass breakdown resides in the workcell generator; verify its aggregate first.
    from gazebo_bridge.freight_berth_world import PALLET
    if sum(p[1] for p in PALLET) != trial["gross_pallet_mass_kg"]:
        raise ValueError("Freight unit mass differs from the recorded lift trial")
    proof=json.loads((ROOT/"results/endurance-v2/west-freight-transfer/report.json").read_bytes())
    held=proof["cases"]["restraint_hold"]
    summary={k:proof[k] for k in ("run_id","guest_identity","carton_id","gross_kg")}
    summary["cases"]={"restraint_hold":{"held_replies":held["held_replies"],"events":held["events"]}}
    return {
        "transferRoute": json.loads((ROOT / "sim/shipping_west_route.json").read_bytes()),
        "transferEvidence": summary,
        "rail": json.loads((ROOT / "sim/square_rail.json").read_bytes()),
        "feeder": json.loads((ROOT / "sim/ground_freight.json").read_bytes()),
        "berth": {k: trial[k] for k in ("initial_xyz_m","landing_xyz_m","run_id","gross_pallet_mass_kg")},
        "carrier_kg": sum(p[1] for p in PALLET if p[0] != "secured_parts_bin"),
        "board_top_m": deck_top,
    }


def render_machines():
    """Reuse the registered PT1 optical assembly without instantiating the old E–F hall or its freight."""
    src = (STATIC / "ground_freight_mesh.js").read_text("utf-8")
    def part(begin, end):
        if src.count(begin) != 1 or src.count(end) != 1:
            raise ValueError("Review PT1 optical source boundaries after changing the ground carrier")
        return src[src.index(begin):src.index(end)]
    kit = part("function groundFreightWorkshop(", "// A reduced optical view")
    body = part("  const headBack=", "  const [l,w,h]=ld.size_m")
    linkage = part("    const u=new T.Vector3(0,0,1);","    root.updateMatrixWorld(true);")
    truck = """function createTruck(T,parent,v){
      const kit=groundFreightWorkshop(T),{group,box,axle,bolt,sign}=kit;
      const body=group(parent,"PT1 / ground feeder"),fork=group(body,"Through-pocket forks"),f=v.fork;
    """+body+"""kit.finish();return {body,pose(state){
      body.position.set(state.x_m,state.y_m,0);body.rotation.z=state.yaw_rad;
      const tine=state.fork_top_m;fork.position.z=tine;
    """+linkage+"}};}"
    rollers = "\n".join((STATIC / name).read_text("utf-8") for name in ("rail_loading_sequence.js","rail_loading_visual.js"))
    optical_map=(STATIC / "freight_map.js").read_text("utf-8")
    return ("(() => {\n'use strict';\n"+kit+truck+"\n"+rollers+"\n"+optical_map+
            "\nwindow.LoadWiseRailLoading={railLoadingLayout,railLoadingStroke,createRailLoadingSequence,mountRailLoadingVisual,createTransferMap};})();\n").encode()


def render():
    css = "\n".join((STATIC / name).read_text("utf-8") for name in (
        "rail_loading_visual.css","factory_freight_jobs.css","freight_map.css"))
    js = "\n".join((STATIC / name).read_text("utf-8") for name in (
        "freight_transfer_sequence.js","factory_freight_jobs.js"))
    spec = json.dumps(equipment(), allow_nan=False, separators=(",", ":"))
    return ("(() => {\n'use strict';\nconst {railLoadingLayout,railLoadingStroke,createRailLoadingSequence,mountRailLoadingVisual,createTransferMap}=window.LoadWiseRailLoading;\nconst equipment="+spec+
            ";\nwindow.createFactoryTransferMap=context=>createTransferMap(context,equipment,freightRouteMotion);\nconst style=document.createElement('style');"
            +"style.textContent="+json.dumps(css)+";document.head.append(style);\n"+js+"\n})();\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    for path, build in ((MACHINES, render_machines), (ASSET, render)):
        raw = build()
        if opts.check:
            if path.read_bytes() != raw:
                raise SystemExit(f"Rebuild {path.name}")
        else:
            path.write_bytes(raw)
        print(path.name, len(raw), "bytes")
