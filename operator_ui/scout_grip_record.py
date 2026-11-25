"""Join the native balancing Scout's original display frames, wheel decisions and physical grip contacts."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_scout_place import bounds
from runtime.check_scout_qnx import parse_command

SOURCE = Path("results/scout-balanced/native/place/2g-2ms")
ITEM = "specimen::specimen::loose"
PAD_LEFT = "balance_scout::pad_l::"
PAD_RIGHT = "balance_scout::pad_r::"
SOURCE_TABLE = "source_table::source::support"
RECEIVER = "receiving_table::receiver::support"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_lines(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def shape(world, model, collision):
    box = world.find(f"model[@name='{model}']/link/collision[@name='{collision}']")
    pose = [float(v) for v in box.findtext("pose", "0 0 0 0 0 0").split()]
    require(pose[3:] == [0., 0., 0.], f"Unexpected collision rotation for {model}")
    return pose[:3], [float(v) for v in box.findtext("geometry/box/size").split()]


def load_grip():
    """Return visualization inputs after matching the 25 Hz poses to their original 100 Hz control ticks."""
    root = ROOT / SOURCE
    motion = root / "motion"
    native_bytes = (root / "native.json").read_bytes()
    native = json.loads(native_bytes)
    hashes = {(SOURCE / "native.json").as_posix(): hashlib.sha256(native_bytes).hexdigest()}
    for name, expected in native["artifact_sha256"].items():
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        require(actual == expected, f"Scout grip artifact differs: {name}")
        hashes[(SOURCE / name).as_posix()] = actual
    summary = json.loads((root / "summary.json").read_bytes())["summary"]
    geometry = json.loads((motion / "geometry.json").read_bytes())
    world = ET.fromstring((motion / "world.sdf").read_bytes()).find("world")
    item = world.find("model[@name='specimen']")
    require(item.findtext("static", "false").lower() == "false" and not item.findall("joint") and
            all("specimen" not in (joint.findtext(end) or "") for joint in world.iter("joint")
                for end in ("child", "parent")), "The specimen must remain a free body")
    mass_g = 1000 * float(item.findtext("link/inertial/mass"))
    require(mass_g == native["mass_g"] == summary["mass_g"] and
            native["session_id"] == summary["session_id"] and
            native["build"]["binary_sha256"] == native["downloaded_guest_elf_sha256"] and
            geometry["world_sha256"] == summary["world_sha256"], "Inconsistent Scout source identities")
    require(world.find("model[@name='source_table']").findtext("static") == "true" and
            world.find("model[@name='receiving_table']").findtext("static") == "true", "Moving transfer support")
    specimen_shape = shape(world, "specimen", "loose")
    table_shape = shape(world, "source_table", "support")
    links = [entry["name"] for entry in geometry["links"]]
    periods = json.loads((motion / "receipt.json").read_bytes())
    period, step = periods["control_period_s"], native["step_s"]
    rows = read_lines(motion / "control.ndjson.gz")
    exchange = read_lines(root / "exchange.jsonl.gz")
    require(len(rows) == len(exchange) == native["samples"], "Incomplete Scout control loop")
    for tick, (r, packet) in enumerate(zip(rows, exchange, strict=True), 1):
        reply = parse_command(packet["reply"])
        actual = r["telemetry"]
        require(r["native"]["tick"] == reply["tick"] == packet["tick"] == tick and
                abs(r["time_s"] - tick * period) < 1e-8 and
                actual["left_torque_nm"] == actual["right_torque_nm"] == reply["wheel_torque_nm"] and
                actual["hinge_target_rad"] == reply["hinge_target_rad"], f"Native actuation mismatch at {tick}")

    contacts = json.loads(gzip.decompress((motion / "contact-times.json.gz").read_bytes()))
    bits = {}
    for pair, times in contacts.items():
        a, b = pair.split(" | ")
        if ITEM not in (a, b):
            continue
        other = b if a == ITEM else a
        bit = (1 if other.startswith(PAD_LEFT) else 2 if other.startswith(PAD_RIGHT) else
               4 if other == SOURCE_TABLE else 8 if other == RECEIVER else 0)
        require(bit, "Unattributed specimen contact: " + other)
        for time in times:
            k = round(time / step)
            require(abs(time-k*step)<1e-8,"Contact off the physical solver clock")
            bits[k] = bits.get(k, 0) | bit
    events = dict(first_grip=min(k for k,v in bits.items() if v & 3 == 3)*step,
                  last_source=max(k for k,v in bits.items() if v & 4)*step,
                  last_pad=max(k for k,v in bits.items() if v & 3)*step,
                  first_receiver=min(k for k,v in bits.items() if v & 8)*step)
    for key, registered in (("last_source","last_source_contact_s"),("last_pad","last_pad_contact_s"),
                            ("first_receiver","first_receiver_contact_s")):
        require(abs(events[key] - summary[registered]) < 1e-8, "Solver events do not match registered summary")
    frames = []
    display = read_lines(motion / "frames.ndjson.gz")
    for seq, f in enumerate(display, 1):
        t, poses = f["time_s"], f["poses"]
        tick = round(t/period)
        r = rows[tick-1]
        require(f["seq"] == seq and f["session_id"] == native["session_id"] and
                f["links"] == r["links"] == links and t == r["time_s"] and poses == r["poses"],
                f"Published frame differs from physics tick at {t}")
        measured = r["telemetry"]
        bottom = bounds(poses[links.index("specimen")], specimen_shape)[2][0]
        top = bounds(poses[links.index("source")], table_shape)[2][1]
        require(abs(bottom-measured["obj_low_m"]) < 1e-8 and abs(top-measured["source_top_m"]) < 1e-8,
                "Free-object or source height differs from the measured geometry")
        frames.append([t, seq, poses, (bottom-top)*1000, measured["pitch_deg"], bits.get(round(t/step),0),
                       measured["left_torque_nm"], measured["right_torque_nm"]])
    require(len(frames) == periods["physical_samples"] and sorted(events.values()) == list(events.values()),
            "Incomplete Scout frames or unordered lift and release")
    guest = native["guest_identity"]
    return dict(source=SOURCE.as_posix(),run_id=native["session_id"],mass_g=mass_g,step_s=step,geometry=geometry,
                links=links,frames=frames,events=events,summary=summary,source_sha256=hashes,
                native=dict(guest=guest,binary_sha256=native["build"]["binary_sha256"],commands=len(rows),
                            control_period_s=period,decision_owner=native["decision_owner"],
                            observation_owner=native["observation_owner"]))
