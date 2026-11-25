"""Project the registered factory furniture into the orthographic floor survey."""
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path


def packing_layout(path=Path(__file__).with_name("factory_annex.json")):
    """Validate the proposed extension in the existing hall frame before exporting it."""
    raw = path.read_bytes()
    layout = json.loads(raw)
    if (layout["schema"], layout["status"], layout["units"]) != (
        "loadwise/factory-layout-extension/1", "layout_preview", "m"
    ):
        raise ValueError("Unsupported packing layout or measurement status")

    def coords(values, length):
        if len(values) != length or not all(type(n) in (int, float) and math.isfinite(n) for n in values):
            raise ValueError("Invalid packing layout coordinates")
        return values

    def bounds(values):
        x0, x1, y0, y1 = coords(values, 4)
        if x0 >= x1 or y0 >= y1:
            raise ValueError("Invalid packing footprint")
        return x0, x1, y0, y1

    def overlaps(a, b):
        return a[0] < b[1] and a[1] > b[0] and a[2] < b[3] and a[3] > b[2]

    old_left, seam, bottom, top = bounds(layout["original_bounds_xy_m"])
    left, right, low, high = bounds(layout["bounds_xy_m"])
    if (left, low, high) != (seam, bottom, top):
        raise ValueError("Annex must meet the original hall's east edge")
    entry_x, entry_y = coords(layout["entry_xy_m"], 2)
    aisle = bounds(layout["transfer_aisle_bounds_xy_m"])
    clear_height, = coords([layout["clear_height_m"]], 1)
    if (clear_height <= 0 or entry_x != seam or aisle[:2] != (seam, right) or
            not low <= aisle[2] < entry_y < aisle[3] <= high):
        raise ValueError("Transfer aisle must reach the entrance and span the packing area")
    x, y, z = coords(layout["anchor_xyz_m"], 3)
    if not (left < x < right and low < y < high and z >= 0):
        raise ValueError("Packing pin is outside the annex")

    used = {}
    for fixture in layout["fixtures"]:
        name = fixture["id"]
        x, y = coords(fixture["center_xy_m"], 2)
        width, depth = coords(fixture["size_xy_m"], 2)
        if not name or name in used or fixture["kind"] not in {"outfeed", "bench", "pallet", "supply-rack"}:
            raise ValueError(f"Unknown or repeated packing fixture {name}")
        rect = bounds([x-width/2, x+width/2, y-depth/2, y+depth/2])
        if not (left <= rect[0] < rect[1] <= right and low <= rect[2] < rect[3] <= high):
            raise ValueError(f"Fixture {name} extends outside the annex")
        if overlaps(rect, aisle) or any(overlaps(rect, other) for other in used.values()):
            raise ValueError(f"Fixture {name} overlaps the transfer aisle or another fixture")
        used[name] = rect
    if not used or layout["buffer_capacity_cases"] != 1:
        raise ValueError("Packing layout requires fixtures and one planned buffer place")

    height = high - low
    layout["floor_area_m2"] = {
        "existing": round((seam-old_left)*height, 2), "annex": round((right-left)*height, 2),
        "combined": round((right-old_left)*height, 2),
    }
    layout["layout_sha256"] = hashlib.sha256(raw).hexdigest()
    return layout


def factory_plan(path,scout):
    original=path.read_bytes()
    layout=json.loads(gzip.decompress(original))
    boxes={}
    for key,g in layout["geometry"].items():
        v=g["positions"]
        boxes[key]=list(itertools.product(*[(min(v[i::3]),max(v[i::3])) for i in range(3)]))
    marks=[]
    for instance in layout["instances"]:
        if "hall" not in instance["views"]:
            continue
        matrix=instance["matrix"]
        transformed=[[sum(matrix[4*j+i]*p[j] for j in range(3))+matrix[12+i] for i in range(3)]
                     for p in boxes[instance["geometry"]]]
        low=list(map(min,zip(*transformed)));high=list(map(max,zip(*transformed)))
        dx,dy,dz=[b-a for a,b in zip(low,high)]
        if high[2]<.07 or low[2]>3.3 or dx*dy<.025 or dx*dy>23 or dz<.012:
            continue
        marks.append([round(v,3) for v in [*low[:2],dx,dy,high[2]]])
    shot=layout["sources"]["inspection"]
    row=scout["frames"][shot["frame"]]
    if abs(row[0]-shot["simulation_s"])>1e-8 or shot["run_id"]!=scout["mission"]:
        raise ValueError("Scout frame and floor survey differ")
    body=shot["link_matrices"]["body"]
    shift=[round(body[12+i]-row[1][scout["links"].index("body")][i],6) for i in (0,1)]
    return dict(scout_origin_xy_m=shift,footprints=sorted(marks,key=lambda row:row[4]),anchors=layout["anchors"],
                scene_sha256=hashlib.sha256(original).hexdigest(), expansion=packing_layout())
