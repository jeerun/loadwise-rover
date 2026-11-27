"""Register and audit a second PT1 approach using the original factory floor."""
import argparse
import math
from pathlib import Path

from sim.shipping_west_route import (
    GROUND, MIN_GAP, ROOT, ROUTE, audit, encode, freight_hulls, margin, obstacles,
    read, require, signature, step,
)
from sim.west_apron_study import route_from_parking

DEST = ROOT / "results/endurance-v2/west-apron-study"
CONTROL = DEST / "existing-route.json"
SURVEY = DEST / "existing-survey.json"
TRIAL_INCREMENT_M = 0.001
PLANNING_GAP_M = MIN_GAP + 0.009


def existing_parking(west, feeder, fixed):
    """Search outwards from the registered endpoint to a westbound tangent."""
    radius = feeder["vehicle"]["guide_radius_m"]
    # The parking turn covers pi*R/2 of path. Broad-phase exclusion uses
    # circumscribed radii so rotation and the carried pallet are included.
    hulls = freight_hulls(feeder, west)
    reach = radius*math.pi/2 + max(
        math.dist(west[:2], h[:2]) + math.hypot(*h[2:4]) for h in hulls
    ) + PLANNING_GAP_M
    local = [box for box in fixed.values()
             if math.dist(west[:2], box[:2]) <= reach + math.hypot(*box[2:4])]
    pose, gear, parking = west, -1, []
    while pose[2] < math.pi - 1e-10:
        remaining = (math.pi - pose[2])*radius
        distance = 0.
        while distance < remaining:
            trial = min(remaining, distance + TRIAL_INCREMENT_M)
            proposed = step(pose, gear*trial, gear/radius)
            shapes = freight_hulls(feeder, proposed)
            if any(margin(shape, box) < PLANNING_GAP_M for shape in shapes for box in local):
                break
            distance = trial
        require(distance > 0. and len(parking) < 100, "Existing apron turn is blocked")
        parking.append((gear*distance, gear/radius))
        pose = step(pose, *parking[-1])
        gear *= -1
    return parking


def build():
    baseline, feeder = read(ROUTE), read(GROUND)
    fixed = obstacles(feeder)
    parking = existing_parking(baseline["west_pose"], feeder, fixed)
    route = route_from_parking(baseline, feeder, parking, "shipping-f-west-pt1-existing-refined-v1")
    report = audit(route, feeder, fixed)
    for source in (Path(__file__).resolve(), ROOT / "sim/west_apron_study.py", ROUTE):
        report["sources_sha256_lf"][source.relative_to(ROOT).as_posix()] = signature(source)
    report["layout"] = "Original factory, with every registered wall and fixture retained."
    report["parking_search"] = {
        "first_gear_outward": -1, "trial_increment_m": TRIAL_INCREMENT_M,
        "trial_gap_m": PLANNING_GAP_M, "required_continuous_gap_m": MIN_GAP,
        "criterion": "Extend each alternating 3 m radius shunt to its first blocked increment. This is one feasible route.",
    }
    return route, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    route, survey = build()
    for path, document in ((CONTROL, route), (SURVEY, survey)):
        data = encode(document)
        if args.check:
            require(path.read_bytes().replace(b"\r\n", b"\n") == data, f"Stale {path.name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(f"{survey['stopped_direction_changes']} gear changes over {route['length_m']:.3f} m, "
          f"continuous fixed clearance >= {survey['continuous_fixed_gap_lower_bound_m']:.6f} m")


if __name__ == "__main__":
    main()
