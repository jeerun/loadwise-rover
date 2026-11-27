"""Join paired control replies to their applied forces, free loads and actual floor transfer."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from gazebo_bridge.check_forklift import body, corners, world as transform
from gazebo_bridge.check_lift_cycle import matches
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.mixed_floor import write
from scripts.provenance import source_sha256
from sim.parameters import SPEC


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results/endurance-v2/twin-mobile-pick"
BAYS = ("a", "b")
WHEELS = ("fl", "fr", "rl", "rr")
INPUTS = ("x_m", "y_m", "forward_mps", "yaw_rad", "q_m", "dq_mps",
          "pallet_x_m", "pallet_y_m", "bottom_m", "left", "right", "ground")
OUTPUTS = ("phase", "target_x_m", "mast_ref_m", "drive_n", "mast_n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def document(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as stream:
            return json.load(stream)
    return json.loads(path.read_bytes())


def near(a, b, tol=1e-8):
    return math.isclose(a, b, rel_tol=0.0, abs_tol=tol)


def same_numbers(actual, expected, label):
    require(len(actual) == len(expected) and all(near(a, b) for a, b in zip(actual, expected)), label)


def collision_points(model, link, prefix):
    return [p for c in model.findall(f"link[@name='{link}']/collision")
            if c.get("name").startswith(prefix) for p in corners(c)]


def classify_contacts(packet, names):
    """Use only solver messages naming both bodies and at least one contact point."""
    hits = []
    for contact in decode(base64.b64decode(packet, validate=True)):
        if contact["points"] == 0:
            continue
        pair = frozenset((contact["collision1"]["name"], contact["collision2"]["name"]))
        if pair in names:
            hits.append((contact["sim_s"], *names[pair]))
        else:
            agents = {n.split("::", 1)[0] for n in pair}
            for bay in BAYS:
                other = "b" if bay == "a" else "a"
                require(not (f"forklift_{bay}" in agents and
                             (f"pallet_{other}" in agents or f"forklift_{other}" in agents)),
                        "Cross-bay solver contact")
    return hits


def contact_names():
    table = {}
    floor = "ground::floor::ground"
    for bay in BAYS:
        truck, load = f"forklift_{bay}", f"pallet_{bay}::load"
        for side in ("left", "right"):
            table[frozenset((f"{truck}::fork::tine_{side}", f"{load}::pallet_deck"))] = (bay, side)
        for runner in ("left", "center", "right"):
            table[frozenset((f"{load}::runner_{runner}", floor))] = (bay, "ground")
        for wheel in WHEELS:
            table[frozenset((f"{truck}::wheel_{wheel}::tire", floor))] = (bay, wheel)
    return table


@dataclass
class LaneState:
    time: float
    phase: str
    base_x: float
    base_y: float
    load_x: float
    load_y: float
    bottom: float
    lead_gap: float
    local_load_xy: tuple
    supported: bool
    floor: bool
    drive: float
    mast: float


def lane_geometry(scene, order, bay, plan, offset):
    machine, load = "forklift_" + bay, "pallet_" + bay
    truck = scene.find(f"model[@name='{machine}']")
    pallet = scene.find(f"model[@name='{load}']")
    require(truck is not None and pallet is not None and not scene.findall("joint"),
            "Registered independent truck and pallet")
    for model in (truck, pallet):
        name = model.get("name")
        require(model.findtext("static", "false") != "true" and
                order[name] == [link.get("name") for link in model.findall("link")], "Dynamic link inventory")
    require(not pallet.findall("joint") and len(order[load]) == 1 and
            near(float(pallet.findtext("link/inertial/mass")), plan["palletized_mass_kg"]),
            "Free registered palletized mass")
    lane_y = plan["lanes_y_m"][BAYS.index(bay)]
    same_numbers(list(map(float, truck.findtext("pose").split()))[:2], [plan["start_x_m"], lane_y], "Truck spawn")
    load_y = lane_y + (plan["second_pallet_offset_m"] if bay == "b" and offset else 0)
    same_numbers(list(map(float, pallet.findtext("pose").split()))[:2], [plan["pallet_x_m"], load_y], "Load spawn")
    require(truck.find("joint[@name='lift']").get("type") == "prismatic", "Physical mast joint")
    radius = float(truck.findtext("link[@name='wheel_fl']/collision/geometry/sphere/radius"))
    return {"base": order[machine].index("base"), "fork": order[machine].index("fork"),
            "runners": collision_points(pallet, "load", "runner_"), "tines": collision_points(truck, "fork", "tine_"),
            "radius": radius}


def verify_controller(folder, trial, world_hash, plan_hash, samples, native):
    from runtime.check_scout_arm import PROOF

    session = document(folder / ("native.json" if native else "controller.json"))
    build, run = session["build"], trial["run_id"]
    require(session["status"] == "complete" and session["run_id"] == run and
            session["world_sha256"] == world_hash and world_hash in build["world_hashes"] and
            session["wrong_world_exit"] == 6 and session["invalid_pair_exit"] == 3 and build["plan_sha256"] == plan_hash and
            session["end"] == f"LWTM1 END {run} {samples}", "Completed model-bound paired session")
    require(build["source_sha256_lf"] == source_sha256(ROOT / "runtime/twin_mobile_pick.cpp"),
            "Registered controller source")
    if native:
        require(session["guest_identity"]["system"] == "QNX" and session["guest_identity"]["release"] == "8.0.0" and
                build["target"] == "QNX x86_64" and session["pid"] > 1 and
                session["guest_elf_sha256"] == build["elf_sha256"] and
                session["proof_sha256"] == digest(PROOF.read_bytes()), "QNX target and deployed binary")
    return build["elf_sha256"]


def load_run(folder, plan):
    from gazebo_bridge.twin_mobile_world import world

    trial = document(folder / "trial.json")
    require(trial["case"] in ("aligned", "offset-b") and trial["mode"] in ("QNX", "HOST"), "Trial type")
    native, offset = trial["mode"] == "QNX", trial["case"] == "offset-b"
    names = {"poses.json.gz", "actuation.json.gz", "wire.json.gz", "contact-packets.json.gz",
             "trace.csv", "world.sdf", "native.json" if native else "controller.json"}
    require(names == set(trial["files"]) and all(digest((folder / name).read_bytes()) == trial["files"][name]
                                                for name in names), "Trial artifact digests")
    plan_hash = digest((STUDY / "plan.json").read_bytes())
    require(trial["plan_sha256"] == plan_hash and
            trial["acceptance_sha256"] == digest((STUDY / "acceptance.json").read_bytes()), "Frozen plan and acceptance")
    require(trial["source_sha256_lf"] and all(source_sha256(ROOT / path) == value for path, value in
                                             trial["source_sha256_lf"].items()), "Production source identity")
    step = trial["step_s"]
    data = (folder / "world.sdf").read_bytes()
    require(step in plan["physics_steps_s"] and data == world(step, offset) and trial["world_sha256"] == digest(data),
            "Canonical world geometry")
    scene = ET.fromstring(data).find("world")
    poses = document(folder / "poses.json.gz")
    wire = document(folder / "wire.json.gz")
    acts = document(folder / "actuation.json.gz")
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    samples = round(plan["duration_s"] / plan["control_s"])
    require(poses["run_id"] == trial["run_id"] and len(poses["frames"]) == len(rows) ==
            len(wire) == trial["samples"] == samples and
            len(acts["rows"]) == trial["physics_steps"] == round(plan["duration_s"] / step),
            "Uninterrupted paired history and physics iterations")
    elf = verify_controller(folder, trial, digest(data), plan_hash, samples, native)
    names = contact_names()
    contacts = [classify_contacts(packet, names) for packet in document(folder / "contact-packets.json.gz")]
    require(len(contacts) == trial["contact_packets"], "Solver packet count")
    expected = {f"{machine}_{bay}" for machine in ("forklift", "pallet") for bay in BAYS}
    require(set(poses["link_order"]) == expected, "All moving models on one clock")
    geom = {bay: lane_geometry(scene, poses["link_order"], bay, plan, offset) for bay in BAYS}
    for model in expected:
        links = scene.findall(f"model[@name='{model}']/link")
        masses = trial["mass_readback_kg"][model]
        require(set(masses) == set(poses["link_order"][model]) and
                all(near(masses[link.get("name")], float(link.findtext("inertial/mass"))) for link in links),
                "Gazebo mass readback matches every moving link")
    return trial, poses, rows, wire, acts, contacts, geom, elf


def observed_state(frame, order, bay, geom, obs, phase, command, last_hits, plan, acceptance):
    model = "forklift_" + bay
    machine, pallet = frame["poses"][model], frame["poses"]["pallet_" + bay]
    require(len(machine) == len(order[model]) and len(pallet) == 1 and all(
        len(p) == 7 and all(map(math.isfinite, p)) and near(sum(v*v for v in p[3:]), 1)
        for p in machine + pallet), "Measured dynamic link poses")
    base, fork, load = machine[geom["base"]], machine[geom["fork"]], pallet[0]
    qx, qy, qz, qw = base[3:]
    yaw = math.atan2(2*(qw*qz + qx*qy), 1 - 2*(qy*qy + qz*qz))
    require(1 - 2*(qx*qx+qy*qy) >= math.cos(math.radians(acceptance["max_base_tilt_deg"])) and
            abs(base[1]-plan["lanes_y_m"][BAYS.index(bay)]) <= acceptance["max_base_side_drift_m"],
            "Upright truck in its registered lane")
    local_load = body(base, [load[:3]])[0]
    all_runners = transform(load, geom["runners"])
    tines = transform(fork, geom["tines"])
    bottom = min(p[2] for p in all_runners)
    gap = min(p[0] for p in all_runners) - max(p[0] for p in tines)
    mast = body(base, [fork[:3]])[0][2]
    same_numbers([obs[0], obs[1], obs[3], obs[6], obs[7], obs[8]], [*base[:2], yaw, *load[:2], bottom],
                 f"{bay} observation joined to measured truck and free pallet")
    require(near(mast, obs[4], .002), "Measured mast and encoder agreement")
    # The producer records how many raw messages had arrived at each dispatch. Never borrow later arrivals.
    tick_ns = round(frame["time_s"] * 1e9)
    def recent(name, window):
        return 0 <= tick_ns - last_hits.get((bay, name), -10**18) <= round(window * 1e9)
    bits = [int(recent(name, plan["contact_memory_s"])) for name in ("left", "right", "ground")]
    same_numbers(obs[9:], bits, f"{bay} native contact inputs and received Gazebo packets")
    window = acceptance["max_tine_contact_age_s"]
    supported = recent("left", window) and recent("right", window)
    return LaneState(frame["time_s"], phase, *base[:2], *load[:2], bottom, gap, tuple(local_load[:2]),
                     supported, recent("ground", window), command[2], command[3])


def verify_samples(tables, plan, acceptance):
    trial, poses, rows, wire, _, contacts, geom, _ = tables
    histories = {bay: [] for bay in BAYS}
    applied_commands = [{bay: (0., 0.) for bay in BAYS}]
    cursor, last_hits = 0, {}
    for seq, (row, frame, exchange) in enumerate(zip(rows, poses["frames"], wire), 1):
        t, run, world_hash = seq*plan["control_s"], trial["run_id"], trial["world_sha256"]
        require(seq == int(row["seq"]) == frame["seq"] == exchange["seq"] and near(t, frame["time_s"]) and
                near(float(row["time_s"]), t), "Synchronized control sample")
        prefix = int(row["contact_packets_seen"])
        require(cursor <= prefix <= len(contacts), "Causal solver receipt prefix")
        for packet in contacts[cursor:prefix]:
            for stamp, bay, name in packet:
                last_hits[bay, name] = max(round(stamp*1e9), last_hits.get((bay, name), -10**18))
        cursor = prefix
        inp, out = exchange["request"].split(), exchange["command"].split()
        require(len(inp) == 29 and inp[:4] == ["LWTM1", run, world_hash, str(seq)] and near(float(inp[4]), t)
                and len(out) == 14 and out[:4] == ["LWTM1", "C", run, str(seq)] and
                exchange["host_roundtrip_ns"] > 0, "Paired QNX exchange identity")
        commands = {}
        for i, bay in enumerate(BAYS):
            observation = list(map(float, inp[5+12*i:17+12*i]))
            phase = out[4+5*i]
            command = list(map(float, out[5+5*i:9+5*i]))
            cap = SPEC["brake_force_n"] if command[2]*observation[2] < 0 else SPEC["drive_force_n"]
            require(all(map(math.isfinite, observation + command)) and
                    abs(command[2]) <= cap and abs(command[3]) <= plan["max_effort_n"], "Finite bounded authority")
            same_numbers(observation, [float(row[bay+"_"+name]) for name in INPUTS], "Paired native observation")
            require(phase == row[bay+"_phase"], "Native per-bay motion phase")
            same_numbers(command, [float(row[bay+"_"+name]) for name in OUTPUTS[1:]], "Native per-bay effort and targets")
            histories[bay].append(observed_state(frame, poses["link_order"], bay, geom[bay], observation,
                                                 phase, command, last_hits, plan, acceptance))
            commands[bay] = command[2:]
        applied_commands.append(commands)
    require(all((bay, wheel) in last_hits for bay in BAYS for wheel in WHEELS), "Named wheel-floor solver contacts")
    return histories, applied_commands


def verify_actuation(tables, plan, commands):
    trial, _, _, _, actuators, _, geom, _ = tables
    tags = ([f"wheel_{w}_nm" for w in WHEELS] + [f"steer_{w}_nm" for w in WHEELS] + ["mast_n"] +
            [f"steer_{w}_rad" for w in WHEELS] + [f"steer_{w}_radps" for w in WHEELS])
    columns = ["iteration", "source_seq"] + [f"{bay}_{tag}" for bay in BAYS for tag in tags]
    require(actuators["columns"] == columns, "Applied channels and units")
    stride = round(plan["control_s"] / trial["step_s"])
    for i, row in enumerate(actuators["rows"], 1):
        seq = i // stride
        require(len(row) == len(columns) and row[:2] == [i, seq], "Actuator iteration and decision sequence")
        for index, bay in enumerate(BAYS):
            fields = row[2+17*index:19+17*index]
            drive, mast = commands[seq][bay]
            wheels = [drive*geom[bay]["radius"]/4] * 4
            steering = [max(-2., min(2., -10.*q-.09*dq)) for q, dq in zip(fields[9:13], fields[13:17])]
            require(all(map(math.isfinite, fields)), "Finite applied efforts and steering encoders")
            same_numbers(fields[:9], wheels + steering + [mast], "Native decision mapped to four wheels, mast and steering")


def longest_interval(flags):
    return max((sum(1 for _ in members) for value, members in groupby(flags) if value), default=0)


def physical_outcome(states, bay, denied, plan, criteria):
    start, end = states[0], states[-1]
    load_xy = lambda s: (s.load_x, s.load_y)
    rest = [s for s in states if s.time >= end.time-criteria["terminal_rest_window_s"]]
    require(start.lead_gap >= criteria["min_initial_fork_to_load_x_gap_m"] and
            abs(start.bottom) <= criteria["max_terminal_floor_error_m"], "Both forks initially clear of the floor load")
    require(all(s.floor and abs(s.bottom) <= criteria["max_terminal_floor_error_m"] for s in rest),
            "Final pallet supported by floor contacts and geometry")
    require(all(math.dist(load_xy(s), load_xy(end)) <= criteria["max_final_drift_m"] and
                math.hypot(s.base_x-end.base_x, s.base_y-end.base_y) <= criteria["max_final_drift_m"] for s in rest),
            "Final pallet and truck at rest")
    phases = {}
    for s in states:
        phases.setdefault(s.phase, s.time)
    summary = dict(terminal_phase=end.phase, approach_m=max(s.base_x for s in states)-start.base_x,
                   peak_clearance_m=max(s.bottom for s in states), loaded_reverse_m=0.0,
                   pallet_travel_m=math.dist(load_xy(start), load_xy(end)), terminal_pallet_xy_m=list(load_xy(end)),
                   maximum_pallet_displacement_xy_m=max(math.dist(load_xy(start), load_xy(s)) for s in states),
                   maximum_base_displacement_xy_m=max(math.hypot(s.base_x-start.base_x, s.base_y-start.base_y)
                                                      for s in states),
                   maximum_drive_effort_n=max(abs(s.drive) for s in states),
                   maximum_mast_effort_n=max(abs(s.mast) for s in states),
                   decision_counts=dict(Counter(s.phase for s in states)), phase_start_s=phases)
    if denied:
        require(end.phase == "OFFSET_HOLD" and all(s.phase in ("CHECK", "OFFSET_HOLD") for s in states) and
                all(not s.supported and s.bottom-start.bottom <= criteria["max_denied_load_rise_m"] and
                    math.dist(load_xy(s), load_xy(start)) <= criteria["max_denied_load_xy_motion_m"] for s in states),
                "Misaligned bay refused throughout and its free pallet retained on the floor")
        return summary, [False]*(len(states)-1)

    require([phase for phase, _ in groupby(s.phase for s in states)] ==
            ["CHECK", "APPROACH", "LIFT", "CARRY", "LOWER", "WITHDRAW", "PARKED"], "Completed ordered work cycle")
    rise = next((s for s in states if s.bottom >= criteria["min_clearance_at_lift_m"]), None)
    require(rise and rise.base_x-start.base_x >= criteria["min_base_approach_m"] and rise.supported,
            "Free truck approached and lifted the load on both named tines")
    is_supported = lambda s: s.supported and s.bottom >= criteria["min_clearance_while_carrying_m"] and not s.floor
    # Measure one continuous contact-supported departure, independently from the requested displacement.
    best = None
    for ok, group in groupby(states, is_supported):
        if not ok:
            continue
        block = list(group)
        first = max(range(len(block)), key=lambda k: block[k].base_x)
        last = min(range(first, len(block)), key=lambda k: block[k].base_x)
        start_of_carry, end_of_carry = block[first], block[last]
        reverse = min(start_of_carry.base_x-end_of_carry.base_x, start_of_carry.load_x-end_of_carry.load_x)
        if best is None or reverse > best[0]:
            best = (reverse, block[first:last+1])
    require(best and best[0] >= criteria["min_loaded_reverse_m"], "Truck and free pallet reversed on both tines")
    reverse, block = best
    slip = max(math.dist(s.local_load_xy, block[0].local_load_xy) for s in block)
    require(slip <= criteria["max_supported_slip_xy_m"], "Pallet retained relative to the moving truck")
    placed = next((s for s in states if s.time > block[-1].time and s.floor and
                   abs(s.bottom) <= criteria["max_terminal_floor_error_m"]), None)
    require(placed and placed.base_x-end.base_x >= criteria["min_release_withdrawal_m"] and
            all(not s.supported and s.lead_gap >= criteria["min_terminal_tine_to_load_gap_m"] for s in rest),
            "Forks withdrew completely after pallet setdown")
    expected_xy = [plan["pallet_x_m"] + plan["setdown_x_m"] - plan["pick_x_m"], plan["lanes_y_m"][BAYS.index(bay)]]
    error = math.dist(load_xy(end), expected_xy)
    require(error <= criteria["max_receiver_center_error_xy_m"] and
            abs(end.base_x-plan["park_x_m"]) <= criteria["max_terminal_park_error_x_m"],
            "Pallet placed at receiving location and truck parked")
    summary.update(loaded_reverse_m=reverse, supported_slip_xy_m=slip, terminal_receiver_error_m=error,
                   withdrawal_after_setdown_m=placed.base_x-end.base_x, final_tine_gap_m=end.lead_gap)
    flags = [is_supported(a) and is_supported(b) and a.base_x-b.base_x > .01*plan["control_s"] and
             a.load_x-b.load_x > .01*plan["control_s"] for a, b in zip(states, states[1:])]
    return summary, flags


def audit(tables, plan, criteria):
    trial, _, _, _, _, _, _, elf = tables
    states, commands = verify_samples(tables, plan, criteria)
    verify_actuation(tables, plan, commands)
    lanes, flags = {}, {}
    for bay in BAYS:
        lanes[bay], flags[bay] = physical_outcome(states[bay], bay, bay == "b" and trial["case"] == "offset-b",
                                                 plan, criteria)
    overlap = longest_interval(a and b for a, b in zip(flags["a"], flags["b"])) * plan["control_s"]
    require(overlap == 0 if trial["case"] == "offset-b" else overlap >= criteria["min_overlap_loaded_reverse_s"],
            "Simultaneous measured loaded reverse in the nominal case")
    return dict(run_id=trial["run_id"], mode=trial["mode"], case=trial["case"], physics_step_s=trial["step_s"],
                simulated_duration_s=plan["duration_s"], source_samples=trial["samples"], physics_steps=trial["physics_steps"],
                world_sha256=trial["world_sha256"], controller_sha256=elf, lanes=lanes,
                simultaneous_loaded_reverse_s=overlap, retained_solver_packets=trial["contact_packets"])


def reject_mutations(tables, plan, criteria):
    """Change parsed evidence after the file hash check to exercise the physical and temporal joins."""
    _, poses, rows, wire, acts, _, _, _ = tables
    # Mutate the offset case so that crossing the two lane commands is observably different.
    index = next(i for i, r in enumerate(rows) if r["a_phase"] == "CARRY")
    sample = next(i for i, r in enumerate(rows) if r["a_phase"] == "WITHDRAW")
    reply = wire[index]["command"].split()
    frozen = poses["frames"][0]["poses"]["pallet_a"]
    cases = [
        ("crossed bay decisions", wire[index], "command", " ".join(reply[:4]+reply[9:]+reply[4:9])),
        ("frozen free load", poses["frames"][sample]["poses"], "pallet_a", frozen),
        ("missing solver packets", rows[index], "contact_packets_seen", 0),
        ("unapplied wheel effort", acts["rows"][len(acts["rows"])//2], 2,
         acts["rows"][len(acts["rows"])//2][2] + 1),
    ]
    rejected = []
    for label, item, key, value in cases:
        previous = item[key]
        item[key] = value
        try:
            audit(tables, plan, criteria)
        except ValueError as exc:
            rejected.append({"mutation": label, "reason": str(exc)})
        else:
            raise ValueError("Mutation escaped: " + label)
        finally:
            item[key] = previous
    return rejected


def verify(root):
    plan, criteria = document(STUDY/"plan.json"), document(STUDY/"acceptance.json")
    cases, rejected = {}, []
    for name, expected, step, mode in (("native", "aligned", .001, "QNX"), ("native-offset", "offset-b", .001, "QNX"),
                                       ("host-2ms", "aligned", .002, "HOST")):
        tables = load_run(root/name, plan)
        case = audit(tables, plan, criteria)
        require((case["case"], case["physics_step_s"], case["mode"]) == (expected, step, mode), "Declared case matrix")
        cases[name] = case
        if expected == "offset-b":
            rejected = reject_mutations(tables, plan, criteria)
    require(cases["native"]["run_id"] != cases["native-offset"]["run_id"] and
            cases["native"]["controller_sha256"] == cases["native-offset"]["controller_sha256"],
            "Matched native executable and separate trials")
    return dict(schema="loadwise-twin-mobile-pick/audit-1", plan_sha256=digest((STUDY/"plan.json").read_bytes()),
                acceptance_sha256=digest((STUDY/"acceptance.json").read_bytes()), cases=cases, rejected_mutations=rejected)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=STUDY)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--case", type=Path, help="Audit an individual run directory, including host commissioning")
    args = cli.parse_args()
    if args.case:
        p, c = document(STUDY/"plan.json"), document(STUDY/"acceptance.json")
        print(json.dumps(audit(load_run(args.case, p), p, c), indent=2, allow_nan=False))
    else:
        result = verify(args.root)
        if args.write:
            write(args.root/"report.json", result)
        else:
            require(matches(result, document(args.root/"report.json")), "Published audit equals fresh observations")
        for name, case in result["cases"].items():
            print(name, case["run_id"], {k: lane["terminal_phase"] for k, lane in case["lanes"].items()},
                  round(case["simultaneous_loaded_reverse_s"], 3), "s concurrent loaded reverse")
