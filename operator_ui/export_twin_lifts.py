"""Export the two recorded QNX/Gazebo workcell trials into a single offline chart."""
import argparse
import base64
import csv
import gzip
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_freight_loading import digest, require, unpack_page

ARCHIVE = ROOT / "results/endurance-v2/twin-forklift"
PAGE = ROOT / "submission/Twin-Lifts.html"
TEMPLATE = ROOT / "operator_ui/static/twin_lifts.html"


def load_trial(folder, case):
    directory = ARCHIVE / folder
    trial = json.loads((directory / "trial.json").read_bytes())
    native = json.loads((directory / "native.json").read_bytes())
    require(trial["mode"] == "QNX" and trial["case"] == case and
            native["guest_identity"]["release"] == "8.0.0" and
            native["guest_elf_sha256"] == native["build"]["elf_sha256"] and
            trial["run_id"] == native["run_id"], "Unregistered native trial")
    for name in ("trace.csv", "native.json", "poses.json.gz", "wire.json.gz", "world.sdf"):
        require(digest(directory / name) == trial["files"][name], f"Changed {folder}/{name}")
    require(native["world_sha256"] == trial["files"]["world.sdf"], "Unexpected QNX world binding")
    wire = json.loads(gzip.decompress((directory / "wire.json.gz").read_bytes()))
    poses = json.loads(gzip.decompress((directory / "poses.json.gz").read_bytes()))
    require(poses["run_id"] == trial["run_id"], "Pose archive belongs to another trial")
    rows = []
    with (directory / "trace.csv").open(encoding="utf-8", newline="") as stream:
        for trace, packet, frame in zip(csv.DictReader(stream), wire, poses["frames"], strict=True):
            seq, time_s = int(trace["seq"]), float(trace["time_s"])
            words = packet["command"].split()
            require(seq == frame["seq"] == packet["seq"] and time_s == frame["time_s"] and
                    words[:4] == ["LWTWIN1", "C", trial["run_id"], str(seq)], "Sample/command mismatch")
            item = dict(seq=seq, time_s=time_s, reply=packet["command"])
            for i, key in enumerate(("a", "b")):
                bay = {k:float(trace[f"{key}_{k}"]) for k in ("q_m", "bottom_m", "target_m", "force_n")}
                reason, target, force = words[4+i*3:7+i*3]
                require(all(math.isfinite(v) for v in bay.values()) and
                        (reason, float(target), float(force)) ==
                        (trace[f"{key}_reason"], bay["target_m"], bay["force_n"]), "Invalid paired decision")
                bay["reason"] = reason
                item[key] = bay
            rows.append(item)
    require(len(rows) == trial["samples"] and len(rows) > 1 and
            all(p["time_s"] < q["time_s"] for p, q in zip(rows, rows[1:])), "Non-monotonic trial")
    # Select actual samples. The raised view is the midpoint of the preregistered hold window.
    plan = json.loads((ARCHIVE / "plan.json").read_bytes())
    require(digest(ARCHIVE / "plan.json") == trial["plan_sha256"], "Trial schedule changed")
    nearest = lambda t: min(range(len(rows)), key=lambda i: abs(rows[i]["time_s"]-t))
    events = dict(start=0, rise=nearest(max(plan["start_s"])+plan["rise_duration_s"]/2),
                  top=nearest(sum(plan["steady_s"])/2), end=len(rows)-1)
    return dict(run_id=trial["run_id"], elf_sha256=native["guest_elf_sha256"],
                pose_sha256=trial["files"]["poses.json.gz"], wire_sha256=trial["files"]["wire.json.gz"],
                events=events, rows=rows)


def render():
    trials = {key:load_trial(key, case) for key, case in (("native", "aligned"), ("native-offset", "offset-b"))}
    audit = json.loads((ARCHIVE / "report.json").read_bytes())["cases"]
    for key, trial in trials.items():
        require(trial["run_id"] == audit[key]["run_id"] and len(trial["rows"]) == audit[key]["source_samples"],
                "Mismatched free-pallet audit")
        trial["simultaneous_ascent_s"] = audit[key]["longest_simultaneous_loaded_ascent_s"]
    folder = ROOT / "results/endurance-review/factory-square/twin-optics"
    camera = json.loads((folder / "camera.json").read_bytes())
    web = camera["web_view"]
    require(camera["run_id"] == trials["native"]["run_id"] and camera["seq"] == 525 and camera["time_s"] == 5.25 and
            web["file"] == "review.jpg" and (web["width"], web["height"]) == (1440, 810) and
            web["source_sha256"] == camera["view"]["sha256"] == digest(folder / "lift.jpg") and
            web["sha256"] == digest(folder / "review.jpg"), "Optical frame and two-bay capture differ")
    maximum = max(row[k]["bottom_m"] for t in trials.values() for row in t["rows"] for k in ("a", "b"))
    record = json.dumps(dict(axis_mm=100*math.ceil(maximum*10), trials=trials),
                        allow_nan=False, separators=(",", ":")).encode()
    token = b"@@TRACE@@"
    template = TEMPLATE.read_text(encoding="utf8").encode()
    require(template.count(token) == 1, "Expected one embedded trace")
    require(template.count(b"@@PHOTO@@") == 1, "Expected one optical still")
    template = template.replace(b"@@PHOTO@@", base64.b64encode((folder / "review.jpg").read_bytes()))
    return template.replace(token, base64.b64encode(gzip.compress(record, mtime=0)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    output = render()
    if args.check:
        require(unpack_page(PAGE.read_bytes()) == unpack_page(output), "Rebuild the twin lift chart")
    else:
        PAGE.write_bytes(output)
    print(PAGE.name, PAGE.stat().st_size, digest(PAGE))
