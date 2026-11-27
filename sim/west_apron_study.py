"""Compare an inset Outbound E wall with the as-recorded West staging approach."""
import argparse
import copy
import math
from pathlib import Path

from sim import shipping_west_route as original
from sim.ground_freight import rectangle
from sim.square_rail import ROOT, read, require, signature


OUT = ROOT / "results/endurance-v2/west-apron-study"
ROUTE = OUT / "route.json"
SURVEY = OUT / "survey.json"
LAYOUT = "west-closed-apron-recess-v1"
LEFT, RIGHT = 25.40, 29.50
BACK_Y, THICKNESS = 8.60, 0.16
WALLS = ("e_north_wall/facility/envelope", "square/wall_024")


def candidate_obstacles(feeder):
    """Move just the overlapping north-wall envelopes. Both source surveys include this wall."""
    boxes = original.obstacles(feeder)
    face_y = max(boxes[key][1] + boxes[key][3] for key in WALLS)
    for key in WALLS:
        x, y, hx, hy, c, s = boxes.pop(key)
        require((c, s) == (1., 0.) and x-hx < LEFT < RIGHT < x+hx, "Recess outside source wall")
        for suffix, (left, right) in (("west", (x-hx, LEFT)), ("east", (RIGHT, x+hx))):
            boxes[f"{key}/{suffix}"] = rectangle((left+right)/2, y, right-left, 2*hy)
    boxes["recess/back"] = rectangle((LEFT+RIGHT)/2, BACK_Y, RIGHT-LEFT, THICKNESS)
    for side, x in (("west", LEFT+THICKNESS/2), ("east", RIGHT-THICKNESS/2)):
        boxes["recess/"+side] = rectangle(x, (BACK_Y+face_y)/2, THICKNESS, face_y-BACK_Y)
    return boxes


def route_from_parking(baseline, feeder, parking, route_id):
    """Join the registered east doorway approach to a tangent parking path built outward from West."""
    require(parking and parking[-1][0] > 0., "A full stop must separate court transit from low-speed parking")
    route = copy.deepcopy(baseline)
    join = route["west_pose"]
    for signed_length, curvature in parking:
        join = original.step(join, signed_length, curvature)
    require(abs(join[2]-math.pi) < 1e-8, "Parking must meet the westbound court tangent")
    east = next(c for c in route["checkpoints"] if c["id"] == "east_arcade")
    segments = [s for s in route["segments"] if s["s_m"] < east["s_m"]-1e-7]
    pose = segments[-1]["end_pose"]
    total = east["s_m"]
    checkpoints = [dict(id="shipping_repack", s_m=0.), east]

    def add(distance, curvature=0.):
        nonlocal pose, total
        require(abs(distance) > 1e-8, "Empty route primitive")
        end = original.step(pose, distance, curvature)
        segments.append(dict(s_m=round(total, 10), length_m=round(abs(distance), 10),
                             start_pose=pose, end_pose=end, direction=1 if distance > 0 else -1,
                             curvature_per_m=curvature))
        total += abs(distance)
        pose = end

    radius = feeder["vehicle"]["guide_radius_m"]
    require(pose[1] < join[1]-radius and abs(pose[2]-math.pi/2) < 1e-8, "East arcade tangent")
    add(join[1]-radius-pose[1])
    add(radius*math.pi/2, 1/radius)
    checkpoints.append(dict(id="south_court", s_m=round(total, 10)))
    require(pose[0] > join[0], "West join must lie inside court")
    add(pose[0]-join[0])
    checkpoints.append(dict(id="west_approach", s_m=round(total, 10)))
    approach = round(total, 10)
    for distance, curvature in reversed(parking):
        add(-distance, curvature)
    require(math.dist(pose, route["west_pose"]) < 1e-8, "Detached West staging")
    checkpoints.append(dict(id="west_staging", s_m=round(total, 10)))
    legs = []
    for segment in segments:
        end = round(segment["s_m"] + segment["length_m"], 10)
        gear = segment["direction"]
        if legs and legs[-1]["gear"] == gear:
            legs[-1]["end_s_m"] = end
        else:
            cap = 0.16 if segment["s_m"] >= approach-1e-8 else feeder["control"]["max_speed_mps"]
            legs.append(dict(start_s_m=segment["s_m"], end_s_m=end, gear=gear, max_speed_mps=cap))
    route.update(id=route_id, segments=segments, checkpoints=checkpoints, legs=legs, length_m=round(total, 10),
                 stops_s_m=[0., *(leg["end_s_m"] for leg in legs)])
    return route


def build():
    baseline, feeder = read(original.ROUTE), read(original.GROUND)
    _, origin, home = original.dock_registration(read(original.MATRIX), read(original.STOCK), feeder)
    require(math.dist(origin, baseline["origin_pose"]) < 1e-8 and math.dist(home, baseline["west_pose"]) < 1e-8,
            "Original docks do not match current sources")
    # Outward construction fixes both the dock registration and a total 90-degree tangent turn.
    # Three checked short strokes provide clearance for the final long arc into the court.
    radius = feeder["vehicle"]["guide_radius_m"]
    lengths = [0.715, 0.725, 0.845]
    lengths.append(math.pi*radius/2 - sum(lengths))
    parking = [(g*length, g/radius) for g, length in zip((-1, 1, -1, 1), lengths)]
    route = route_from_parking(baseline, feeder, parking, "shipping-f-west-pt1-recess-v1")
    route["layout_id"] = LAYOUT
    route["reservation"] += " The closed West apron recess must be installed and clear."
    return route


def corners(box):
    x, y, hx, hy, c, s = box
    return [(x+c*u-s*v, y+s*u+c*v) for u, v in ((-hx,-hy),(hx,-hy),(hx,hy),(-hx,hy))]


def check_slab(route, feeder):
    """Every swept hull stays within the square slab, including between sampled poses."""
    xmin, xmax, ymin, ymax = read(original.SITE)["bounds_xy_m"]
    best = math.inf
    for seg in route["segments"]:
        distance, k = seg["length_m"], seg["curvature_per_m"]
        n = math.ceil(distance / original.STEP)
        initial_hulls = original.freight_hulls(feeder, seg["start_pose"])
        reach = max(math.dist(c, seg["start_pose"][:2]) for h in initial_hulls for c in corners(h))
        bound = distance/n/2 * (1 + abs(k)*reach)
        for i in range(n+1):
            p = original.step(seg["start_pose"], seg["direction"]*distance*i/n, k)
            for hull in original.freight_hulls(feeder, p):
                for x, y in corners(hull):
                    best = min(best, min(x-xmin, xmax-x, y-ymin, ymax-y)-bound)
    require(best >= original.MIN_GAP, "Vehicle leaves the surveyed square slab")
    return round(best, 6)


def survey(route):
    feeder = read(original.GROUND)
    before, after = original.obstacles(feeder), candidate_obstacles(feeder)
    report = original.audit(route, feeder, after)
    # The court-facing surface is the outermost of the two overlapping source definitions.
    face_y = max(before[key][1] + before[key][3] for key in WALLS)
    depth = face_y - (BACK_Y+THICKNESS/2)
    rack = after["e_rack_1/facility/envelope"]
    rack_gap = BACK_Y-THICKNESS/2 - (rack[1]+rack[3])
    require(rack_gap >= original.MIN_GAP, "New rear wall overlaps Outbound E racking")
    require(all(after[key] == value for key, value in before.items() if key not in WALLS),
            "Unexpected change to fixed envelopes")
    # A variant must never certify this path on the original wall.
    try:
        original.audit(route, feeder, before)
    except ValueError as exc:
        require("Found " in str(exc) and any(key in str(exc) for key in WALLS), "Unexpected original-layout failure")
        rejection = str(exc)
    else:
        raise ValueError("Route does not distinguish the two wall layouts")
    report["sources_sha256_lf"].update({path.relative_to(ROOT).as_posix(): signature(path)
                                        for path in (Path(__file__).resolve(), original.ROUTE)})
    report["layout_id"] = LAYOUT
    report["recess"] = dict(x_interval_m=[LEFT,RIGHT], original_court_face_y_m=round(face_y,6),
        back_wall_y_m=BACK_Y, wall_thickness_m=THICKNESS, occupied_wall_envelopes_replaced=list(WALLS),
        clear_width_m=round(RIGHT-LEFT-2*THICKNESS,6), clear_depth_m=round(depth,6),
        additional_clear_apron_area_m2=round((RIGHT-LEFT-2*THICKNESS)*depth,6),
        back_wall_to_existing_rack_m=round(rack_gap,6),
        description="Closed U-shaped inset in the existing facade. The rack, hoist and gantry shoes retain their original footprints. The new clear apron area occupies former Outbound E space and excludes the side returns.")
    report["continuous_floor_boundary_gap_lower_bound_m"] = check_slab(route, feeder)
    report["original_layout_rejection"] = rejection
    report["fixed_layout_scope"] = ("Proposed geometry on the continuous Factory Square slab. No clearance through "
        "a wall or beneath a lintel is assumed at the recess. Wall structure, services, slab load rating and pit "
        "construction have not been validated. The dedicated West hoist contact world is unchanged.")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    route = build()
    report = survey(route)
    for path, data in ((ROUTE, route), (SURVEY, report)):
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(original.encode(data))
        else:
            require(path.read_bytes().replace(b"\r\n", b"\n") == original.encode(data),
                    f"Stale study artifact {path}")
    print(f"{route['id']} | {route['length_m']:.3f} m | {report['stopped_direction_changes']} reversals | "
          f"{report['continuous_fixed_gap_lower_bound_m']:.4f} m swept gap")


if __name__ == "__main__":
    main()
