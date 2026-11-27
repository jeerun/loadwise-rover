"""Register the missing straight transfer between PT1 staging and the West deck."""
import argparse
import copy
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from sim.ground_freight import WEST, box_geometry, xyz
from sim.shipping_west_route import GROUND, ROOT, ROUTE, encode
from sim.square_rail import read, require, signature


STUDY = ROOT / "results/endurance-v2/west-apron-study"
RUNS = STUDY / "native/report.json"
WHEELS = ROOT / "results/endurance-review/factory-square/ground-freight/browser.json"
REPORT = ROOT / "results/endurance-v2/west-dock-interface/registration.json"
ROUTES = {"baseline": ROUTE, "existing": STUDY / "existing-route.json", "alternative": STUDY / "route.json"}


def bounds(world, model, link, collision="solid"):
    model_node = world.find(f"model[@name='{model}']")
    link_node = model_node.find(f"link[@name='{link}']")
    center, size = box_geometry(model_node, link_node, link_node.find(f"collision[@name='{collision}']"))
    return [(c - s / 2, c + s / 2) for c, s in zip(center, size)]


def centered_gap(interval, center, size):
    return min(center - size / 2 - interval[0], interval[1] - center - size / 2)


def measure(staging, feeder, world, mesh, lateral_error=0.):
    sx, sy, yaw = staging
    require(math.isclose(yaw, math.pi / 2, abs_tol=1e-8), "Registered through-pockets face north")
    deck, pusher, apron = (bounds(world, *key) for key in
                           (("lift", "deck"), ("lift", "pusher"), ("south_apron", "slab")))
    board = bounds(world, "freight", "pallet", "top_board")
    runners = [bounds(world, "freight", "pallet", name + "_runner") for name in ("left", "middle", "right")]
    vehicle, load = feeder["vehicle"], feeder["load"]
    fork = vehicle["fork"]
    board_x, board_y = ((left + right) / 2 for left, right in board[:2])
    width, length = (right - left for left, right in board[:2])
    require(math.isclose(length, load["size_m"][0]) and math.isclose(width, load["size_m"][1]),
            "West pallet board and PT1 load footprint disagree")
    dx, dy = load["offset_xy_m"]
    require(math.isclose(sx - dy, board_x), "Deck centerline needs a lateral maneuver")
    destination_x = board_x + lateral_error
    aligned_y = board_y - dx
    require(math.isclose(deck[2][1], apron[2][1], abs_tol=1e-8), "West deck and apron differ in height")
    fork_tip = fork["heel_x_m"] + fork["length_m"]
    deck_margins = [centered_gap(deck[0], destination_x, width), centered_gap(deck[1], board_y, length)]
    side_gap = destination_x - width / 2 - pusher[0][1]
    require(min(deck_margins) > 0, "Pallet extends beyond the deck")
    require(board[1][0] < pusher[1][1] and pusher[1][0] < board[1][1]
            and board[2][0] < pusher[2][1] and pusher[2][0] < board[2][1],
            "Expected adjacent pusher at board height")
    require(side_gap > 0, "Pallet would contact the parked side pusher")
    underside = board[2][0] - xyz(world.find("model[@name='freight']"))[2]
    require(math.isclose(load["entry_top_m"], underside)
            and math.isclose(fork["raised_top_m"], load["transport_bottom_m"] + underside),
            "Raised forks must meet the pocket ceiling under the carried board")
    release_depth = underside - fork["lowered_top_m"]
    floor_gap = fork["lowered_top_m"] - fork["thickness_m"] - deck[2][1]
    require(min(floor_gap, release_depth) > 0, "Lowered tines must clear deck and board")
    pocket_side_gap = min(
        max(left - (lane + fork["width_m"] / 2), lane - fork["width_m"] / 2 - right)
        for lane in (sx - cy for cy in fork["center_y_m"])
        for left, right in (r[0] for r in runners))
    require(pocket_side_gap > 0, "Tines intersect a pallet runner")

    require(abs(mesh["yaw_rad"]) < 1e-8 and len(mesh["wheel_centres_m"]) == 4, "Wheel datum differs")
    wheel_offsets = [point[0] - mesh["x_m"] for point in mesh["wheel_centres_m"]]
    wheel_gap = apron[1][0] - (sy + min(wheel_offsets))
    return {
        "staging_xy_yaw_rad": staging,
        "staged_pallet_center_xy_m": [sx - dy, sy + dx],
        "setdown_pallet_center_xy_m": [destination_x, board_y],
        "setdown_pt1_xy_yaw_rad": [destination_x + dy, aligned_y, yaw],
        "additional_straight_travel_m": aligned_y - sy,
        "staged_tine_tip_to_near_deck_m": deck[1][0] - (sy + fork_tip),
        "deck_side_and_end_clearance_m": deck_margins,
        "board_side_to_parked_pusher_m": side_gap,
        "pocket_to_tine_side_clearance_m": pocket_side_gap,
        "lowered_fork_clearance_above_deck_m": floor_gap,
        "lowered_fork_clearance_below_board_m": release_depth,
        "apron_to_deck_seam_m": deck[1][0] - apron[1][1],
        "staged_rear_wheel_center_short_of_archived_apron_m": wheel_gap,
        "withdrawal_until_tine_tips_exit_deck_m": aligned_y + fork_tip - deck[1][0],
        "staged_conservative_vehicle_envelope_to_deck_m": deck[1][0] - (sy + vehicle["length_m"] / 2),
    }


def inputs():
    mesh = read(WHEELS)["views"]["desktop"]["samples"]["pickup"]["mesh"]
    return read(ROUTE)["west_pose"], read(GROUND), ET.parse(WEST).find("world"), mesh


def registration():
    native = read(RUNS)
    staging, feeder, world, mesh = inputs()
    for name, source in ROUTES.items():
        require(signature(source) == native["layouts"][name]["route_sha256"]
                and math.dist(read(source)["west_pose"], staging) < 1e-8, "Source stage or run identity differs")
    result = measure(staging, feeder, world, mesh)
    # Format at micrometre precision. This is reproducible drawing arithmetic, not metrology.
    for key, value in result.items():
        result[key] = [round(x, 6) for x in value] if isinstance(value, list) else round(value, 6)
    return {
        "schema": "loadwise-west-dock-interface/1", "frame": feeder["frame"],
        "carton_id": native["cargo_id"], "gross_order_kg": native["gross_kg"],
        "route_run_ids": {k: r["run_id"] for k, r in native["layouts"].items()},
        "geometry": result,
        "sources_sha256_lf": {p.relative_to(ROOT).as_posix(): signature(p) for p in
                              (*ROUTES.values(), GROUND, WEST, WHEELS, RUNS, Path(__file__).resolve())},
        "scope": "Nominal registration of two separate experiments. The rear-wheel location comes from the optical "
                 "mesh. Actuator tracking, wheel support, lifting forces and release require contact trials.",
    }


def negatives():
    staging, feeder, world, mesh = inputs()
    thick_fork = copy.deepcopy(feeder)
    thick_fork["vehicle"]["fork"]["thickness_m"] = .080
    # This 20 mm west error still fits the deck but clips the parked side pusher.
    for pose, unit, error, expected in (
        (staging, feeder, -.020, "side pusher"),
        (staging, thick_fork, 0., "clear deck and board"),
        ([*staging[:2], staging[2] + math.pi], feeder, 0., "face north"),
    ):
        try:
            measure(pose, unit, world, mesh, error)
        except ValueError as exc:
            require(expected in str(exc), f"Unexpected rejection: {exc}")
        else:
            raise ValueError(f"Accepted geometry inconsistent with {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--negative", action="store_true")
    options = parser.parse_args()
    report = registration()
    if options.negative:
        negatives()
    if options.write:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_bytes(encode(report))
    else:
        require(read(REPORT) == report, "Stale West dock interface registration")
    values = report["geometry"]
    print(f'Transfer beyond staging: {values["additional_straight_travel_m"]:.3f} m; '
          f'board to pusher: {values["board_side_to_parked_pusher_m"]:.3f} m')


if __name__ == "__main__":
    main()
