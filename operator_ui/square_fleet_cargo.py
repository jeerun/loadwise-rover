"""Load the handled masses and receiving surfaces available to square-floor dispatch."""
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "results"
ENDURANCE = RECORDS / "endurance-v2"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_world(directory, expected):
    path = directory / "world.sdf"
    require(digest(path) == expected, f"Changed physical scene at {directory.name}")
    return ET.parse(path).getroot().find("world")


def mass(world, model, link):
    return float(world.findtext(f"model[@name='{model}']/link[@name='{link}']/inertial/mass"))


def source(path, run, href):
    return {"record": path.relative_to(ROOT).as_posix(), "sha256": digest(path),
            "run_id": run, "href": href}


def receiving_surfaces():
    directory = ENDURANCE / "shelf"
    audited = read(directory / "native-audit.json")["trials"]
    surfaces = {}
    case_mass = None
    for key, station in (("low", "cell-a"), ("raised", "cell-a"), ("conveyor", "cell-b")):
        path = directory / key / "trial.json"
        trial = read(path)
        check = audited[key]
        require(trial["status"] == check["physical_outcome"] == "PASS"
                and trial["transfer_completed"] and check["deposited"]
                and trial["run_id"] == check["run_id"] and check["station_id"] == station
                and check["joined_decisions"] == trial["frames"]
                and trial["shelf_contact_events"] > 0, f"Incomplete native receiving trial {key}")
        world = verified_world(path.parent, trial["files"]["world.sdf"])
        measured_mass = mass(world, "free_case", "parcel")
        require(measured_mass == trial["instantiated"]["free_case_kg"]
                and (case_mass is None or case_mass == measured_mass), "Receiving case differs")
        case_mass = measured_mass
        receiver = world.find("model[@name='receiver']")
        link = receiver.find("link[@name='shelf']")
        top = link.find("collision[@name='support']")
        z = sum(float(e.findtext("pose").split()[2]) for e in (receiver, link, top))
        z += float(top.findtext("geometry/box/size").split()[2]) / 2
        require(math.isclose(z, trial["shelf_top_m"], abs_tol=1e-9), "Receiving surface changed")
        href = "index.html#conveyor" if key == "conveyor" else "index.html#shelftransfer"
        surfaces[key] = {"height_m": trial["shelf_top_m"], "station_id": station,
                         **source(path, trial["run_id"], href)}
    require(surfaces["raised"]["height_m"] > surfaces["low"]["height_m"], "Ambiguous shelf levels")
    return case_mass, surfaces


def build_fleet_cargo():
    case_mass, surfaces = receiving_surfaces()
    mixed = ENDURANCE / "mixed-floor"
    path = mixed / "report.json"
    report = read(path)
    trial = read(mixed / "trial.json")
    world = verified_world(mixed, trial["files"]["world.sdf"])
    pallet_mass = mass(world, "pallet", "load")
    require(report["run_id"] == trial["run_id"] and report["trial_sha256"] == digest(mixed / "trial.json")
            and report["status"] == "PASS" and report["mass_kg"]["pallet"] == pallet_mass
            and min(report["hold_tine_contacts"].values()) > 0, "Forklift pallet registration changed")
    pallet = source(path, report["run_id"], "Forklift-Replay.html")

    scout = RECORDS / "shoulder-transfer" / "native"
    path = scout / "nominal/motion/receipt.json"
    grip = read(path)
    proof = read(scout / "review.json")["nominal"]
    world = verified_world(path.parent, grip["files_sha256"]["world.sdf"])
    specimen_mass = mass(world, "specimen", "specimen")
    require(grip["run_id"] == proof["run_id"] and proof["physical"]["status"] == grip["status"] == "PASS"
            and proof["physical"]["gates"]["payload_transferred"]
            and proof["physical"]["gates"]["independent_receiver_support"]
            and grip["plant"]["specimen_mass_kg"] == specimen_mass, "Scout carried part changed")
    specimen = source(path, grip["run_id"], "Industrial-Scout.html#native-transfer")

    return {"schema": "loadwise-fleet-cargo/1", "surfaces": surfaces, "loads": [
        {"id": "parts-case", "name": "Parts case", "mass_kg": case_mass, "vehicles": ["carrier"],
         "demonstration": "Case transferred to a receiving shelf", "source": surfaces["low"]},
        {"id": "loaded-pallet", "name": "Loaded pallet", "mass_kg": pallet_mass, "vehicles": ["forklift"],
         "demonstration": "Loaded pallet raised on both tines", "source": pallet},
        {"id": "service-part", "name": "Service part", "mass_kg": specimen_mass, "vehicles": ["scout"],
         "demonstration": "Loose part carried to a second stand", "source": specimen},
        {"id": "travel", "name": "Travel only", "mass_kg": None, "vehicles": ["carrier", "forklift", "scout"],
         "demonstration": "Travel order without a cargo assignment", "source": None},
    ]}


if __name__ == "__main__":
    print(json.dumps(build_fleet_cargo(), indent=2))
