"""Build the on-demand west receiving workcell from the registered equipment."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
ASSET = ROOT / "submission/factory-freight.js"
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
    return {
        "rail": json.loads((ROOT / "sim/square_rail.json").read_bytes()),
        "feeder": json.loads((ROOT / "sim/ground_freight.json").read_bytes()),
        "berth": {k: trial[k] for k in ("initial_xyz_m","landing_xyz_m","run_id","gross_pallet_mass_kg")},
        "carrier_kg": sum(p[1] for p in PALLET if p[0] != "secured_parts_bin"),
        "board_top_m": deck_top,
    }


def render():
    css = "\n".join((STATIC / name).read_text("utf-8") for name in ("rail_loading_visual.css","factory_freight_jobs.css"))
    js = "\n".join((STATIC / name).read_text("utf-8") for name in ("rail_loading_sequence.js","rail_loading_visual.js","factory_freight_jobs.js"))
    spec = json.dumps(equipment(), allow_nan=False, separators=(",", ":"))
    return ("(() => {\n'use strict';\nconst equipment="+spec+";\nconst style=document.createElement('style');"
            +"style.textContent="+json.dumps(css)+";document.head.append(style);\n"+js+"\n})();\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    raw = render()
    if opts.check:
        if ASSET.read_bytes() != raw:
            raise SystemExit("Rebuild the freight order workcell")
    else:
        ASSET.write_bytes(raw)
    print(ASSET.name, len(raw), "bytes")
