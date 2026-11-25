"""Export the west receiving workcell as a self-contained native-trial replay."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/endurance-v2/freight-berth"
PAGE = ROOT / "submission/Freight-Loading.html"
STATIC = ROOT / "operator_ui/static"
LINKS = {"lift": ["base", "deck", "pusher"], "train": ["deck"], "freight": ["pallet"]}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registered_shapes(path):
    world = ET.parse(path).find("world")
    shapes = {}
    for model, order in LINKS.items():
        shapes[model] = {}
        for link in order:
            visuals = world.findall(f"model[@name='{model}']/link[@name='{link}']/visual")
            require(visuals, f"Missing {model}/{link} in archived world")
            shapes[model][link] = [
                {"name": v.attrib["name"],
                 "size": list(map(float, v.findtext("geometry/box/size").split())),
                 "pose": list(map(float, v.findtext("pose", "0 0 0 0 0 0").split()))}
                for v in visuals]
    return shapes


def read_trial(key):
    folder = ARCHIVE / key
    trial = json.loads((folder / "trial.json").read_bytes())
    native = json.loads((folder / "native.json").read_bytes())
    with gzip.open(folder / "poses.json.gz", "rt", encoding="utf-8") as poses:
        recording = json.load(poses)
    run_id = trial["run_id"]
    signatures = {f: digest(folder / f) for f in
                  ("world.sdf", "native.json", "poses.json.gz", "trace.csv", "wire.jsonl.gz")}
    require(all(trial["files"].get(k) == v for k, v in signatures.items()), "Archive digest mismatch")
    require(trial["mode"] == native["mode"] == "QNX" and native["status"] == "complete"
            and native["guest_identity"]["release"] == "8.0.0"
            and native["guest_elf_sha256"] == native["build"]["elf_sha256"]
            and run_id == native["run_id"] == recording["run_id"]
            and signatures["world.sdf"] == native["world_sha256"] == trial["world_sha256"]
            and signatures["wire.jsonl.gz"] == native["wire_sha256"], "Incomplete native proof")
    require(recording["link_order"] == LINKS, "Unexpected measured link order")
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
        trace = {int(row["seq"]): row for row in csv.DictReader(stream)}
    with gzip.open(folder / "wire.jsonl.gz", "rt", encoding="ascii") as stream:
        wire = {row["seq"]: row for row in map(json.loads, stream)}
    require(len(wire) == len(trace) == native["samples"] and wire.keys() == trace.keys(),
            "Missing native decisions or applied samples")
    frames = recording["frames"]
    for frame in frames:
        tick = frame["tick"]
        row, packet = trace[tick], wire[tick]
        require(packet["applied"]["action"] == row["action"] == frame["action"]
                and packet["applied"]["reason"] == row["reason"] == frame["reason"]
                and frame["time_s"] == float(row["time_s"])
                and abs(packet["time_s"] - frame["time_s"]) < 1e-8, "Pose and command clocks differ")
        frame["support"] = [int(row["lift_contacts"]), int(row["train_contacts"])]
    marks = {"ground": 0, "aligned": None, "received": None}
    if key == "native":
        marks["aligned"] = next(i for i, f in enumerate(frames) if f["action"] == "FEED")
        marks["received"] = next(i for i, f in enumerate(frames) if f["action"] == "RETRACT"
                                 and f["support"][1] == 7)
        require(frames[-1]["action"] == "COMPLETE" and frames[-1]["support"][1] == 7,
                "The receiver did not retain the pallet")
    else:
        require(all(f["action"] == "HOLD" and f["reason"] == "UNDOCKED" for f in frames),
                "Displaced receiver unexpectedly admitted motion")
    return {"run_id": run_id, "period_s": recording["period_s"], "frames": frames, "marks": marks,
            "hashes": signatures, "elf_sha256": native["guest_elf_sha256"],
            "samples": native["samples"], "mass_kg": trial["gross_pallet_mass_kg"],
            "inlet": trial["initial_xyz_m"], "target": trial["landing_xyz_m"],
            "offset_m": trial["offset_m"], "shapes": registered_shapes(folder / "world.sdf")}


def render():
    rail = json.loads((ROOT / "sim/square_rail.json").read_bytes())
    trials = {key: read_trial(key) for key in ("native", "native-offset")}
    require(all(r["target"][2] == rail["car"]["deck_top_m"] and
                r["mass_kg"] == rail["car"]["pallets"][0]["design_loaded_kg"] for r in trials.values()),
            "Workcell and railcar design differ")
    bundle = json.dumps({"rail": rail, "trials": trials}, separators=(",", ":"), allow_nan=False)
    data = base64.b64encode(gzip.compress(bundle.encode(), compresslevel=9, mtime=0)).decode()
    vendor = ROOT / "operator_ui/vendor/three-r160"
    # The released workcell page embedded this notice using Windows-1252.
    # Preserve those historical comment bytes on every host.
    released_notice = (vendor / "LICENSE").read_text(encoding="cp1252")
    replacements = {"DATA": data, "THREE": "/*\n" + released_notice + "\n*/\n"
                    + (vendor / "three.min.js").read_text(encoding="utf-8"),
                    "MESH": "\n".join((STATIC / name).read_text(encoding="utf-8") for name in
                                      ("square_rail_mesh.js", "rail_loading_mesh.js")),
                    "DESK": (STATIC / "freight_loading.js").read_text(encoding="utf-8")}
    text = (STATIC / "freight_loading.html").read_text(encoding="utf-8")
    for key, value in replacements.items():
        require(text.count(f"@@{key}@@") == 1, f"Missing template marker {key}")
        text = text.replace(f"@@{key}@@", value)
    return text.encode("utf-8")


def unpack_page(page):
    # gzip headers differ between supported Python versions. Compare every decoded byte.
    marker = b'<script id="record" type="application/octet-stream">'
    before, found, rest = page.partition(marker)
    encoded, end, after = rest.partition(b"</script>")
    require(found and end, "Missing embedded freight records")
    return before, gzip.decompress(base64.b64decode(encoded, validate=True)), after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=PAGE)
    args = parser.parse_args()
    result = render()
    if args.check:
        require(unpack_page(args.out.read_bytes()) == unpack_page(result), "Regenerate Freight-Loading.html")
    else:
        args.out.write_bytes(result)
    print(f"{args.out.name}: {len(result):,} bytes, SHA-256 {hashlib.sha256(result).hexdigest()}")
