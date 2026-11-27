"""Build the offline paired-transfer replay from two complete native QNX trials."""
import argparse
import base64
import csv
import gzip
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_freight_loading import digest, require, unpack_page
from gazebo_bridge.check_twin_mobile_pick import BAYS, WHEELS, document

ARCHIVE = ROOT / "results/endurance-v2/twin-mobile-pick"
OPTICS = ROOT / "results/endurance-review/twin-mobile-pick"
PAGE = ROOT / "submission/Twin-Mobile-Pick.html"
TEMPLATE = ROOT / "operator_ui/static/twin_mobile_pick.html"
FIELDS = ["x_m", "y_m", "yaw_rad", "pallet_x_m", "pallet_y_m", "bottom_m", "drive_n", "mast_n", "phase"]
CONTACTS = ("left", "right", "ground")


def read_json(path):
    return json.loads(path.read_bytes())


def build_case(name, expected_case, audit):
    folder, cameras = ARCHIVE/name, OPTICS/name
    trial, session, camera = [read_json(p) for p in (folder/"trial.json", folder/"native.json", cameras/"camera.json")]
    run_id = trial["run_id"]
    require(trial["mode"] == "QNX" and trial["case"] == expected_case and run_id ==
            session["run_id"] == audit["run_id"] == camera["run_id"] and
            session["guest_identity"]["release"] == "8.0.0" and session["guest_identity"]["processor"] == "x86_64" and
            session["guest_elf_sha256"] == audit["controller_sha256"] and
            session["world_sha256"] == audit["world_sha256"], "Crossed native run, audit or camera")
    for key in ("native.json", "trace.csv", "world.sdf", "poses.json.gz", "wire.json.gz"):
        require(digest(folder/key) == trial["files"][key] == camera["source_files"][key],
                "Changed native source " + key)
    require(camera["source_files"]["../report.json"] == digest(ARCHIVE/"report.json") and
            camera["source_files"]["trial.json"] == digest(folder/"trial.json"),
            "Camera and decision audit refer to different sources")
    view, web = camera["view"], camera["web_view"]
    require(view["sha256"] == digest(cameras/view["file"]) == web["source_sha256"] and
            web["sha256"] == digest(cameras/web["file"]) and [web["width"],web["height"]] == [1440,810],
            "Unregistered optical preview")
    for file in ("actuation.json.gz", "contact-packets.json.gz"):
        require(digest(folder/file) == trial["files"][file], "Changed physical source " + file)
    wire = document(folder/"wire.json.gz")
    applied = document(folder/"actuation.json.gz")
    stride = round(trial["control_s"] / trial["step_s"])
    require(math.isclose(stride * trial["step_s"], trial["control_s"]) and
            len(applied["rows"]) == trial["physics_steps"] == trial["samples"] * stride and
            applied["columns"][:2] == ["iteration", "source_seq"], "Invalid actuation timebase")
    wheel_columns = {bay: [applied["columns"].index(f"{bay}_wheel_{wheel}_nm") for wheel in WHEELS] for bay in BAYS}
    mast_columns = {bay: applied["columns"].index(f"{bay}_mast_n") for bay in BAYS}
    rows, starts = [], {}
    with (folder/"trace.csv").open(encoding="utf8", newline="") as stream:
        for i, (trace, packet) in enumerate(zip(csv.DictReader(stream), wire, strict=True)):
            seq, t = int(trace["seq"]), float(trace["time_s"])
            cmd = packet["command"].split()
            request = packet["request"].split()
            require(seq == packet["seq"] == i+1 and math.isclose(t, seq*trial["control_s"]) and
                    cmd[:4] == ["LWTM1","C",run_id,str(seq)] and len(cmd) == 14, "Mismatched paired command")
            require(len(request) == 29 and request[:4] == ["LWTM1",run_id,trial["world_sha256"],str(seq)] and
                    math.isclose(float(request[4]), t), "Mismatched paired observation")
            # The bridge applies the new command in the same pre-update callback that receives it.
            iteration = seq * stride
            effort = applied["rows"][iteration - 1]
            require(effort[:2] == [iteration, seq], "Applied effort belongs to a different decision")
            sample = {"seq":seq, "t":t, "iteration":iteration, "command":packet["command"]}
            for j, bay in enumerate(BAYS):
                state = {k:float(trace[bay+"_"+k]) for k in FIELDS if k != "phase"}
                state["phase"] = trace[bay+"_phase"]
                require(state["phase"] == cmd[4+j*5] and [state["drive_n"],state["mast_n"]] ==
                        list(map(float,cmd[7+j*5:9+j*5])), "Published actuation diverges from native reply")
                flags = [trace[f"{bay}_{kind}"] for kind in CONTACTS]
                require(flags == request[14+12*j:17+12*j] and all(bit in ("0","1") for bit in flags),
                        "Recorded pallet contact differs from the native observation")
                state["contact"] = {kind: bit == "1" for kind, bit in zip(CONTACTS, flags)}
                torques = [effort[column] for column in wheel_columns[bay]]
                require(len(set(torques)) == 1 and math.isfinite(torques[0]) and
                        effort[mast_columns[bay]] == state["mast_n"], "Invalid applied wheel or mast effort")
                state["wheel_nm"] = torques[0]
                state["applied_mast_n"] = effort[mast_columns[bay]]
                sample[bay] = state
            starts.setdefault(sample["a"]["phase"], i)
            rows.append(sample)
    shutter = camera["seq"]-1
    require(len(rows) == trial["samples"] == audit["source_samples"] and 0 <= shutter < len(rows) and
            rows[shutter]["t"] == camera["time_s"] and rows[shutter]["command"] == camera["command"],
            "Photograph and time cursor require the same native sample")
    bounds = {bay: camera["actors"]["forklift_" + bay]["image_bounds_uv"] for bay in ("a", "b")}
    for (left, top), (right, bottom) in bounds.values():
        require(0 <= left < right <= 1 and 0 <= top < bottom <= 1, "Truck label lies outside the recorded image")
    return dict(run_id=run_id, guest=session["guest_identity"], world=trial["files"]["world.sdf"], poses=trial["files"]["poses.json.gz"],
                contacts_sha256=trial["files"]["contact-packets.json.gz"], actuation_sha256=trial["files"]["actuation.json.gz"],
                wire=trial["files"]["wire.json.gz"], trace=trial["files"]["trace.csv"], elf=session["guest_elf_sha256"],
                starts=starts, rows=rows, lanes=audit["lanes"], overlap=audit["simultaneous_loaded_reverse_s"],
                shutter=shutter, bounds=bounds, picture=web["sha256"], camera_sha256=digest(cameras/"camera.json"),
                photo=base64.b64encode((cameras/web["file"]).read_bytes()).decode("ascii"))


def render():
    report, plan = read_json(ARCHIVE/"report.json"), read_json(ARCHIVE/"plan.json")
    require(report["plan_sha256"] == digest(ARCHIVE/"plan.json") and report["acceptance_sha256"] ==
            digest(ARCHIVE/"acceptance.json"), "Invalid physical registration")
    cases = {key:build_case(folder, case, report["cases"][folder]) for key,folder,case in (
        ("aligned","native","aligned"), ("offset","native-offset","offset-b"))}
    require(cases["aligned"]["shutter"] == cases["offset"]["shutter"] and cases["aligned"]["elf"] == cases["offset"]["elf"]
            and cases["aligned"]["run_id"] != cases["offset"]["run_id"], "Cases require common shutter, law and distinct runs")
    record = dict(cases=cases, period=plan["control_s"], seconds=plan["duration_s"], lanes=plan["lanes_y_m"],
                  load_kg=plan["palletized_mass_kg"], offset_m=plan["second_pallet_offset_m"], contact_memory_s=plan["contact_memory_s"],
                  place_x=plan["pallet_x_m"]-plan["pick_x_m"]+plan["setdown_x_m"],
                  pickup_x=plan["pallet_x_m"], acceptance_sha256=report["acceptance_sha256"])
    compressed = gzip.compress(json.dumps(record, separators=(",",":"), allow_nan=False).encode(), mtime=0)
    template = TEMPLATE.read_text(encoding="utf8").encode()
    require(template.count(b"@@TRACE@@") == 1, "Missing trace insertion point")
    return template.replace(b"@@TRACE@@", base64.b64encode(compressed))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    html = render()
    if args.check:
        require(unpack_page(html) == unpack_page(PAGE.read_bytes()), "Rebuild the mobile transfer replay")
    else:
        PAGE.write_bytes(html)
    print(PAGE.name, PAGE.stat().st_size, digest(PAGE))
