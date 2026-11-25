"""Check a three-pallet overhead shuttle against the registered square-factory plan."""

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SURVEY = ROOT / "sim/square_rail.json"
SITE = ROOT / "sim/factory_square.json"
FLEET = ROOT / "sim/square_equipment.json"
OUT = ROOT / "results/endurance-review/factory-square/rail-survey.json"


def read(path):
    return json.loads(path.read_bytes())


def signature(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gap(a, b):
    """Signed interval separation. A negative value means the intervals overlap."""
    return max(b[0] - a[1], a[0] - b[1])


def interval(center, length):
    return [center - length / 2, center + length / 2]


def separation(box1, box2):
    """Signed distance for planar, axis-aligned envelopes."""
    gx, gy = (gap(a, b) for a, b in zip(box1, box2))
    return math.hypot(max(0, gx), max(0, gy)) if max(gx, gy) > 0 else max(gx, gy)


def sweep_boxes(spec):
    """World-space xyz intervals. Grouted feet intentionally touch the floor finish."""
    car, track, gantry = (spec[k] for k in ("car", "track", "gantries"))
    x0, x1 = [s["x_m"] for s in spec["stations"]]
    y = track["center_y_m"]
    yield "moving_car", [[x0-car["length_m"]/2, x1+car["length_m"]/2],
                         interval(y, car["width_m"]), [car["bottom_m"], car["top_m"]]]
    for side in (-1, 1):
        beam_y = y + side * track["gauge_m"] / 2
        yield f"beam_{side}", [track["x_m"], interval(beam_y, track["beam_width_m"]),
                               [track["beam_bottom_m"], track["beam_top_m"]]]
    for i, x in enumerate(gantry["x_m"]):
        ys = gantry["column_y_m"]
        yield f"bridge_{i}", [interval(x, gantry["crossmember_width_m"]),
                              [min(ys)-gantry["column_xy_m"][1]/2,max(ys)+gantry["column_xy_m"][1]/2],
                              [gantry["crossmember_bottom_m"],gantry["crossmember_top_m"]]]
        for j, column_y in enumerate(ys):
            size = gantry["column_xy_m"]
            yield f"column_{i}_{j}", [interval(x, size[0]), interval(column_y, size[1]), [0.04, gantry["crossmember_bottom_m"]]]
            size = gantry["shoe_xy_m"]
            yield f"shoe_{i}_{j}", [interval(x, size[0]), interval(column_y, size[1]), [0.011, 0.04]]


def analyse(spec, site, inventory):
    car, track, gantry, ctl = (spec[k] for k in ("car", "track", "gantries", "control"))
    west, east = spec["stations"]
    y = track["center_y_m"]
    journey = east["x_m"] - west["x_m"]
    require(west["id"] == "west" and east["id"] == "east" and journey > 0 and west["s_m"] == 0
            and abs(east["s_m"] - journey) < 1e-8 and all(s["y_m"] == y for s in [west,east]), "Berth registration")
    boxes = dict(sweep_boxes(spec))
    moving = boxes["moving_car"]
    x0, x1 = track["x_m"]
    end_margin = min(moving[0][0] - x0, x1 - moving[0][1])
    require(end_margin >= 0.15, "Body extends beyond rail terminal allowance")
    require(len(car["pallets"]) >= 3, "Three pallet footprints required")
    pallets = []
    for p in car["pallets"]:
        footprint = [interval(c, d) for c, d in zip(p["offset_xy_m"], p["size_xy_m"])]
        require(all(max(abs(v) for v in a) < m/2 for a,m in zip(footprint,[car["length_m"],car["width_m"]]))
                and car["deck_top_m"] < p["top_m"] < track["beam_bottom_m"], "Cargo exceeds deck envelope")
        require(p["design_loaded_kg"] > 0, "Invalid design freight mass")
        pallets.append(footprint)
    pallet_spacing = min(separation(a,b) for a,b in itertools.combinations(pallets,2))
    require(pallet_spacing >= 0.10 and sum(p["design_loaded_kg"] for p in car["pallets"]) <= car["design_payload_limit_kg"], "Pallet spacing or load")
    wheel_width = car["wheel_width_m"]
    wheel_y = car["wheel_offset_outboard_m"]
    tread_margin = min(wheel_y-wheel_width/2-track["beam_web_width_m"]/2,
                       track["beam_width_m"]/2-(wheel_y+wheel_width/2))
    require(tread_margin > 0 and car["top_m"] >= track["running_surface_m"] + 2*car["wheel_radius_m"], "Wheel not supported on lower flange")
    wheel_offsets = [center+offset for center in car["bogie_center_offsets_x_m"] for offset in car["axle_offsets_x_m"]]
    require(len(set(wheel_offsets)) >= 4 and max(abs(s) for s in wheel_offsets) + car["wheel_radius_m"] < car["length_m"]/2,
            "Bogie or tandem axle registration")
    overhead_gap = gantry["crossmember_bottom_m"] - car["top_m"]
    require(overhead_gap >= 0.09, "Car top intersects steel bridge")
    nodes = {n["id"]:n["xy_m"] for n in site["nodes"]}
    shoes = [b[:2] for key,b in boxes.items() if key.startswith("shoe_")]
    lane_margin = float("inf")
    for edge in site["edges"]:
        a, b = nodes[edge["a"]], nodes[edge["b"]]
        require(a != b and (a[0]==b[0] or a[1]==b[1]), "Lane is not a registered straight orthogonal segment")
        band = [interval(lo,edge["width_m"]) if lo==hi else [min(lo,hi),max(lo,hi)] for lo,hi in zip(a,b)]
        lane_margin = min(lane_margin, *(separation(shoe,band) for shoe in shoes))
    require(lane_margin > 0, "A gantry shoe occupies the ground travel aisle")
    portals = []
    for door in site["portals"]:
        x, yy = door["xy_m"]
        portals.append([[x,x],interval(yy,door["width_m"])] if door["axis"]=="x" else [interval(x,door["width_m"]),[yy,yy]])
    portal_margin = min(separation(shoe,p) for shoe in shoes for p in portals)
    require(portal_margin > 0, "Gantry foot blocks a registered doorway")
    fixed = []
    for obj in site["fixtures"]:
        xy = [interval(c,d) for c,d in zip(obj["center_xy_m"],obj["size_m"])]
        xy_gap = separation(moving[:2],xy)
        z_gap = moving[2][0]-obj["size_m"][2]
        require(xy_gap > 0 or z_gap > 0, f"Car intersects {obj['id']}")
        require(all(separation(shoe,xy)>0 for shoe in shoes), "Gantry shoe intersects court equipment")
        fixed.append({"id":obj["id"],"overlapped_in_plan":xy_gap<0,"vertical_gap_m":round(z_gap,5)})
    envelopes = [r for r in inventory["equipment"] if r["kind"] in ("forklift","scout","carrier","battery_carrier")]
    high = max(envelopes,key=lambda r:r["envelope_m"][2])
    clearance = moving[2][0] - high["envelope_m"][2]
    require(clearance >= 0.60, "Insufficient clearance over registered ground vehicles")
    require(all(separation(shoe,moving[:2])>0 for shoe in shoes), "Full-height gantry pier intersects car")
    return {
        "schema":"loadwise-square-rail-survey/1","id":spec["id"],"sources_sha256_lf":{
            p.relative_to(ROOT).as_posix():signature(p) for p in (SURVEY,SITE,FLEET)},
        "travel_m":round(journey,6),"car_swept_xyz_m":[[round(x,5) for x in axis] for axis in moving],
        "berth_to_rail_end_body_margin_m":round(end_margin,5),"pallet_count":len(pallets),
        "minimum_pallet_spacing_m":round(pallet_spacing,5),"design_freight_kg":sum(p["design_loaded_kg"] for p in car["pallets"]),
        "bogies":len(car["bogie_center_offsets_x_m"]),"tandem_load_wheels":len(wheel_offsets)*2,
        "wheel_axis_height_m":round(track["running_surface_m"]+car["wheel_radius_m"],5),
        "minimum_wheel_tread_edge_margin_m":round(tread_margin,5),"bridge_underface_to_car_top_m":round(overhead_gap,5),
        "highest_mobile_reference":high["id"],"highest_mobile_envelope_m":high["envelope_m"][2],
        "minimum_vertical_clearance_above_ground_vehicle_m":round(clearance,5),
        "gantry_count":len(gantry["x_m"]),"ground_lane_count":len(site["edges"]),
        "minimum_shoe_to_ground_aisle_m":round(lane_margin,5),"minimum_shoe_to_portal_m":round(portal_margin,5),
        "court_fixtures":fixed,
        "service_stop_distance_at_max_speed_m":round(ctl["max_speed_mps"]**2/(2*ctl["service_brake_mps2"]),6),
        "scope":spec["scope"]
    }


def negative(spec, site, fleet):
    import copy
    for section,key,value in (("car","width_m",7.0),("car","bottom_m",2.0),("gantries","column_y_m",[10.85,15.36]),
                              ("track","beam_width_m",0.09),("gantries","crossmember_bottom_m",3.84)):
        changed=copy.deepcopy(spec)
        changed[section][key]=value
        try:
            analyse(changed,site,fleet)
        except ValueError:
            continue
        raise ValueError(f"Unsafe geometry admitted: {section}.{key}")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument("--write",action="store_true")
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--boxes",action="store_true")
    cli.add_argument("--negative",action="store_true")
    args=cli.parse_args()
    spec,site,fleet=map(read,(SURVEY,SITE,FLEET))
    result=analyse(spec,site,fleet)
    if args.negative:
        negative(spec,site,fleet)
    if args.boxes:
        result=dict(sweep_boxes(spec))
    if args.write:
        OUT.parent.mkdir(parents=True,exist_ok=True)
        OUT.write_bytes((json.dumps(result,indent=2)+"\n").encode())
    if args.check:
        require(read(OUT)==result,"Archived survey differs from current geometry")
    print(json.dumps(result,indent=2))
