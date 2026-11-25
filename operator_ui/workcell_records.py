"""Join each Outbound E workcell camera sample to its own native trial."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/endurance-v2"


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def shape_register(world, order):
    root = ET.parse(world).find("world")
    result = {}
    models = dict(order)
    if root.find("model[@name='dock_seat']") is not None:
        models["dock_seat"] = ["backstop"]
    for model, links in models.items():
        if model in {"arm", "rover", "part"}:
            continue
        result[model] = {}
        for link in links:
            entries = []
            for visual in root.findall(f"model[@name='{model}']/link[@name='{link}']/visual"):
                size = visual.findtext("geometry/box/size")
                if size is None:
                    raise ValueError(f"Unregistered optical shape {model}/{link}")
                entries.append(dict(name=visual.get("name"), size=list(map(float, size.split())),
                                    pose=list(map(float, visual.findtext("pose", "0 0 0 0 0 0").split())),
                                    color=list(map(float, visual.findtext("material/diffuse", ".4 .45 .43 1").split()))))
            result[model][link] = entries
    return result


def arm_point(row):
    return [float(row["work_z_m"]), float(row["clearance_m"]), row["reason"],
            f'{row["origin"]} → {row["destination"]} · jaw contacts {row["left_contact"]}/{row["right_contact"]}']


def lift_point(row):
    return [float(row["requested_shelf_m"]), float(row["cargo_deck_top_m"]), row["phase"],
            f'{int(row["wheel_contact_mask"]).bit_count()}/4 wheel contacts · platform {float(row["platform_top_m"]):.3f} m']


def battery_point(row):
    return [float(row["withdraw"]), float(row["insert"]), row["action"]+" / "+row["reason"],
            f'Pack ID {"accepted" if row["id_ok"]=="1" else "rejected"} · latch {"closed" if row["latched"]=="1" else "open"}']


def recording(directory, title, point):
    poses_file = directory / "poses.json.gz"
    poses = json.loads(gzip.decompress(poses_file.read_bytes()))
    native = load(directory / "native.json")
    trial = load(directory / "trial.json")
    hashes = trial["files"]
    for name in ("poses.json.gz", "trace.csv", "world.sdf"):
        if hash_file(directory / name) != hashes[name]:
            raise ValueError("Archive digest mismatch: " + str(directory / name))
    if poses["run_id"] != native["run_id"] or poses["run_id"] != trial["run_id"]:
        raise ValueError("Different physical and native sessions in " + str(directory))
    if native["guest_identity"]["system"] != "QNX" or native["world_sha256"] != hashes["world.sdf"]:
        raise ValueError("Native world identity mismatch in " + str(directory))
    elf = native.get("guest_binary_sha256") or native.get("guest_elf_sha256") or native["downloaded_guest_elf_sha256"]
    if elf != native["build"]["elf_sha256"]:
        raise ValueError("Guest binary differs from recorded build")
    with (directory / "trace.csv").open(newline="", encoding="utf-8") as src:
        by_tick = {int(r["tick"]): r for r in csv.DictReader(src)}
    trace = []
    for frame in poses["frames"]:
        row = by_tick[frame["tick"]]
        if not math.isclose(float(row["time_s"]), frame["time_s"], abs_tol=1e-8):
            raise ValueError("Command and pose timestamps differ")
        trace.append(point(row))
    return dict(title=title, poses=poses, trace=trace, shapes=shape_register(directory/"world.sdf", poses["link_order"]),
                source=directory.relative_to(ROOT).as_posix(), sha256=hashes["poses.json.gz"], elf=elf,
                world=hashes["world.sdf"], commands=len(by_tick), guest=native["guest_identity"]["release"],
                processes=[native.get("intake_pid") or native["ingress_pid"], native.get("governor_pid") or native["arbiter_pid"]])


def workcells():
    arm = ARCHIVE / "outbound-arm"
    lift = ARCHIVE / "floor-lift"
    battery = ARCHIVE / "battery-exchange"
    data = {
        "arm": [recording(arm/name, title, arm_point) for name, title in
                [("native", "Transfer A → B → A"), ("native-clamp-open", "Jaw jam")]],
        "lift": [recording(lift/name, title, lift_point) for name, title in
                 [("nominal", "950 mm shelf"), ("too-high", "1,200 mm request")]],
        "battery": [recording(battery/name, title, battery_point) for name, title in
                    [("native", "Matched cassette"), ("native-wrong-id", "Wrong pack ID")]],
    }
    for kind, plan in (("arm", arm/"native/plan.json"), ("lift", lift/"plan.json"), ("battery", battery/"native/plan.json")):
        for rec in data[kind]:
            per_attempt = ROOT / rec["source"] / "plan.json"
            rec["plan"] = load(per_attempt if per_attempt.exists() else plan)
    return data
