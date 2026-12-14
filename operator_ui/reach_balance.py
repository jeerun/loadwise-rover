"""Inputs to the F-RT balance lens. No simulated result comes from the drawing."""

import csv
import gzip
import hashlib
import json
import math
from xml.etree import ElementTree as ET

from gazebo_bridge.check_shipping_loaded_turn import BASE, CASES, floor_geometry, wheel_packets
from gazebo_bridge.shipping_matrix_mechanics import body, vector
from operator_ui.rack_order_edition import PLAN


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked(path, digest):
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == digest, f"Wrong balance input: {path.name}")
    return content


def centroid(parts):
    m = math.fsum(p[0] for p in parts)
    xyz = [math.fsum(w * c[i] for w, c, _ in parts) / m for i in range(3)]
    return [m, *xyz]


def spec():
    """F-RT coordinates are forward, left, up. Translation of the fork is separate."""
    plan = json.loads(PLAN.read_bytes())
    turns = json.loads((BASE / "plan.json").read_bytes())
    slot = turns["donor_slot"]
    location = PLAN.parent / slot
    trial = json.loads((location / "trial.json").read_bytes())
    require(trial["run_id"] == turns["donor_run"] and trial["slot"] == slot
            and trial["model_id"] == plan["model_id"], "Different turn donor")
    checked(PLAN, trial["plan_sha256"])
    sdf = ET.fromstring(checked(location / "world.sdf", trial["world_sha256"])).find("world")
    truck = sdf.find("model[@name='rover']")
    parts = {}
    for link in truck.findall("link"):
        name = link.get("name")
        require(not any(vector(link.find("pose"))[3:]), "Recheck rotated F-RT mass axes")
        parts[name] = body(link, (0, 0, 0))
        require(parts[name][0] == trial["mass_readback_kg"]["rover"][name], "Truck mass mismatch")
    frame = centroid(list(parts.values()))
    fork = centroid([parts["fork"]])
    board = body(sdf.find("model[@name='pallet']/link"), (0, 0, 0), True)
    require(frame[0] == plan["truck_mass_kg"] and fork[0] == plan["fork_mass_kg"]
            and board[0] == plan["pallet_mass_kg"] and board[1][:2] == [0., 0.]
            and abs(frame[2]) < 1e-12, "Expected centered truck and rack pallet")
    assembly = truck.find("link[@name='mast_assembly']")
    pieces = {node.get("name"): vector(node.find("pose"))[:3] for node in assembly.findall("collision")}
    ballast = [plan["counterweight_mass_kg"], *pieces["counterweight"]]
    rails = [[plan["mast_rail_mass_kg"], *pieces[k]] for k in ("mast_left", "mast_right")]
    widths = {tuple(vector(shape.find("geometry/box/size"))) for shape in assembly.findall("collision")
              if shape.get("name") in ("mast_left", "mast_right")}
    require(len(widths) == 1, "Recheck guide faces")
    width, depth, length = widths.pop()
    require(length == plan["mast_rails_length_m"], "Mast length mismatch")
    # The 48 kg body is already in mast_assembly. Check the disaggregation before subtracting it.
    mast = centroid([(p[0], p[1:], None) for p in [ballast, *rails]])
    require(all(math.isclose(a, b, abs_tol=1e-10) for a, b in
                zip(mast, centroid([parts["mast_assembly"]]), strict=True)), "Ballast moment mismatch")
    front, rear = [parts["wheel_" + name][1][0] for name in ("fl", "rl")]
    for key, x in (("fl", front), ("fr", front), ("rl", rear), ("rr", rear)):
        w = parts["wheel_" + key][1]
        require(w[0] == x and w[2] == plan["wheel_radius_m"] and
                abs(w[1]) == parts["wheel_fl"][1][1], "Unexpected ground support")
    tine = truck.find("link[@name='fork']/collision[@name='tine_left']")
    face = vector(tine.find("pose"))[2] + vector(tine.find("geometry/box/size"))[2] / 2
    timber = [{"at": vector(p.find("pose"))[:3], "size": vector(p.find("geometry/box/size"))}
              for p in sdf.findall("model[@name='pallet']/link/collision")]
    retract = [r for r in csv.DictReader(checked(location / "trace.csv", trial["files"]["trace.csv"])
               .decode().splitlines()) if r["phase"] == "RETRACT"]
    require(retract and all(r["slot"] == slot for r in retract), "Expected a straight withdrawal")
    reg = trial["registration"]
    return dict(model=plan["model_id"], world=trial["world_sha256"], frame=frame, fork=fork,
                gravity=plan["gravity_mps2"], brake=plan["brake_force_limit_n"],
                ballast=ballast, rails=rails, web=[width, depth], length=length,
                front=front, rear=rear, halfTrack=parts["wheel_fl"][1][1],
                pallet=board[0], palletZ=board[1][2], pocket=plan["runner_height_m"] - face,
                timber=timber, stackBase=plan["runner_height_m"] + plan["deck_thickness_m"],
                reach=reg["carton_center_m"][1] - plan["pickup_base_y_m"],
                travel=plan["travel_mast_m"], lift=plan["lifting_relative_to_board_m"],
                limit=plan["maximum_mast_travel_m"], radius=plan["wheel_radius_m"],
                donor=dict(id=slot, run=trial["run_id"], size=reg["carton_size_m"],
                           net=trial["mass_readback_kg"]["selected_carton"]["parcel"],
                           maskCount=sum(int(r["wheel_mask"]) == 15 for r in retract), samples=len(retract),
                           memory=plan["contact_memory_s"]))


def contact_readings(keys=("direct-high", "direct-low"), last=350):
    """Extract same-tick reactions for the two compared turns. No contact memory."""
    report = json.loads((BASE / "report.json").read_bytes())
    registered = {r["run_id"]: r for r in report["runs"]}
    rows = []
    for key in keys:
        folder = BASE / key
        trial = json.loads((folder / "trial.json").read_bytes())
        run = trial["run_id"]
        checked(folder / "trial.json", registered[run]["trial_sha256"])
        require((trial["mode"], trial["height"], trial["step_s"]) == CASES[key],
                "Unexpected turn for the wheel display")
        packet = "contact-packets.json.gz"
        source = trial["files"][packet]
        checked(folder / packet, source)
        poses = json.loads(gzip.decompress(checked(folder / "poses.json.gz", trial["files"]["poses.json.gz"])))
        require(poses["run_id"] == run, "Different wheel and truck runs")
        samples, _ = wheel_packets(folder)
        by_time = {round(t * 1e9): forces for t, forces in samples}
        require(len(by_time) == len(samples), "Repeated axle reading")
        values = []
        for seq in range(75, last+1):
            frame = poses["frames"][seq - 1]
            tick = round(frame["time_s"] * 1e9)
            require(frame["seq"] == seq and tick == seq * 20_000_000, "Different camera clock")
            forces = by_time.get(tick, {})
            require(all(math.isfinite(v) and 0 <= v <= 1600 for v in forces.values()),
                    "Force outside the wheel chart scale")
            values.append([forces.get(w) for w in ("fl", "fr", "rl", "rr")])
        rows.append(dict(run=run, source=source, first=75, dt=.02, newtons=values))
    return rows


def native_footprint():
    """One native replay, with the actual local inertia centers and vertical wheel readings."""
    key = "native-high"
    folder = BASE / key
    model = spec()
    case = recordings(model)["runs"][key]
    first = round(case["request"]/case["dt"])
    last = round((case["stop"]+1.5)/case["dt"])
    require(first == 75 and last <= case["samples"], "Unexpected native timeline")
    series, = contact_readings((key,), last)
    require((series["run"], series["dt"]) == (case["id"], case["dt"]), "Wrong footprint source")
    trial = json.loads((folder/"trial.json").read_bytes())
    world = ET.fromstring(checked(folder/"world.sdf", case["world"])).find("world")
    track = json.loads(gzip.decompress(checked(folder/"poses.json.gz", case["files"]["poses.json.gz"])))
    links = {}
    groups = {"rover": model["frame"][0], "pallet": model["pallet"], "selected_carton": model["donor"]["net"]}
    require(set(track["link_order"]) == set(groups), "Unexpected supported bodies")
    for group, kg in groups.items():
        readback = trial["mass_readback_kg"][group]
        names = track["link_order"][group]
        require(len(set(names)) == len(names) and set(names) == set(readback)
                and math.isclose(math.fsum(readback.values()), kg), "Physical mass or link order changed")
        links[group] = []
        for name in names:
            inertia = world.find(f"model[@name='{group}']/link[@name='{name}']/inertial")
            mass = float(inertia.findtext("mass"))
            center = inertia.find("pose")
            require(mass == readback[name] and (center is None or not center.get("relative_to")),
                    "Unsupported center frame or measured mass")
            links[group].append([mass, *vector(center)[:3]])
    # Keep the resting and moving forces separate. The chart shows tenths
    # of a newton. Preserve nonzero values, measured zero and absent packets.
    series["newtons"] = [[round(v, 6) if v is not None and v >= 1e-6 else v for v in row]
                         for row in series["newtons"]]
    return dict(**series, order=track["link_order"]["rover"], links=links, kg=sum(groups.values()),
                world=case["world"], files=case["files"], floor=case["floor"], last=last)


def recordings(model):
    """Only metadata is bundled. The recorded lens verifies the selected bytes at first use."""
    report = json.loads((BASE / "report.json").read_bytes())
    plan = json.loads(checked(BASE / "plan.json", report["plan_sha256"]))
    data = {}
    for case in ("direct-high", "direct-low", "native-high", "direct-high-fine"):
        path = BASE / case
        trial = json.loads((path / "trial.json").read_bytes())
        audit, = [r for r in report["runs"] if r["run_id"] == trial["run_id"]]
        checked(path / "trial.json", audit["trial_sha256"])
        require((trial["mode"], trial["height"], trial["step_s"]) == CASES[case]
                and trial["donor_run"] == model["donor"]["run"]
                and trial["world_sha256"] == audit["world_sha256"]
                and trial["plan_sha256"] == report["plan_sha256"]
                and trial["mass_readback_kg"]["rover"]["fork"] == model["fork"][0],
                f"Turn source changed for {case}")
        top, radii, masses, _ = floor_geometry(ET.fromstring(
            checked(path / "world.sdf", trial["world_sha256"])).find("world"))
        require(set(radii.values()) == {model["radius"]} and masses == {
            "rover": model["frame"][0], "pallet": model["pallet"], "selected_carton": model["donor"]["net"]
        }, "Unmatched truck or pallet")
        files = ["poses.json.gz", "trace.csv"]
        if trial["mode"] == "QNX":
            files.append("wire.json.gz")
        hashes = {name: trial["files"][name] for name in files}
        for name, digest in hashes.items():
            checked(path / name, digest)
        motion = audit["motion"]
        result = audit["outcome"]
        gates = audit["authorization"]
        require(result["corner_exercised"] and result["stopped"] and not result["overturned"]
                and not result["sustained_wheel_lift"], "Review recorded conclusion")
        data[case] = dict(
            id=trial["run_id"], world=trial["world_sha256"], files=hashes, samples=trial["samples"],
            dt=trial["control_s"], step=trial["step_s"], floor=top, mode=trial["mode"],
            peak=motion["maximum_wheel_floor_gap_m"]["rl"] * 1000,
            peakTime=motion["maximum_gap_time_s"]["rl"], count=motion["samples_above_wheel_gap"]["rl"],
            inside=motion["comparison_normal_load_n"]["inside_mean_n"],
            request=gates["first_turn_request_s"], stop=gates["stop_request_s"],
            admit=gates["first_curve_approval_s"])
    gates = plan["measured_outcomes"]
    return dict(runs=data, threshold=gates["wheel_lift_gap_m"] * 1000,
                sustained=gates["sustained_lift_s"], yaw=gates["turn_comparison_yaw_deg"])
