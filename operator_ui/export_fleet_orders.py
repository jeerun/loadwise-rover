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


def render():
    original = SOURCE.read_bytes()
    if original.count(b"</body>") != 1 or b'id="deliveryEdition"' in original:
        raise ValueError("Expected the original pallet fleet document")
    embedded = re.search(rb'<script id="records" type="text/plain">([^<]+)</script>', original)
    if embedded is None:
        raise ValueError("The pallet map is missing its registered route records")
    data = json.loads(gzip.decompress(base64.b64decode(embedded[1], validate=True)))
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
    for name in ("factory_controls.css", "factory_shelf_directory.css", "factory_conveyor_control.css"):
        style += "\n" + (STATIC / name).read_text(encoding="utf-8")
    strip = base64.b64encode(read_strip()).decode("ascii")
    style += "\n.workcellSurfaces{--workcell-strip:url(data:image/jpeg;base64," + strip + ")}"
    brand = (STATIC / "fleet_brand.css").read_text(encoding="utf-8")
    ident = (STATIC / "loadwise_ident.html").read_text(encoding="utf-8").strip()
    script = "\n".join((STATIC / name).read_text(encoding="utf-8")
                       for name in ("fleet_shift_log.js", "rack_slot_desk.js", "factory_shelf_directory.js",
                                    "factory_berth_release.js", "factory_conveyor_control.js", "factory_rail_control.js",
                                    "factory_controls.js", "pallet_orders.js"))
    block = (f'<style id="deliveryStyle">{style}\n{brand}</style>\n'
             f'<script id="deliveryCatalog" type="application/json">{payload}</script>\n'
             f'<script id="deliveryEdition" data-pallet-sha256="{digest}">\n{script}\n</script>\n{ident}\n')
    current = rack_order_edition(current_practice(original))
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
