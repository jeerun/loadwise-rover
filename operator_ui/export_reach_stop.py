"""Paired, stop-aligned replay of six separate archived loaded turns.

Read only matched pose, command and retained tire signals from the recorded
solver instants. Never infer a force from an absent wrench or from a pose.
"""
import argparse
import csv
import gzip
import io
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from gazebo_bridge.check_shipping_loaded_turn import BASE, CASES, floor_geometry, wheel_packets
from operator_ui.export_reach_forces import (
    ASSETS, ORDER, REVIEW, ROOT, THREE, compact, encode, force_sets, get, need, sha,
)

VERSION = "loadwise-brake-window/1"
TICK = 20_000_000
KEYS = ["direct-high", "direct-low", "direct-high-fine", "direct-low-fine", "native-high", "native-low"]
JOINTS = ["base", "mast_assembly", "fork", *("knuckle_"+k for k in ORDER), *("wheel_"+k for k in ORDER)]
METRICS = ("mast_m", "requested_speed_mps", "approved_speed_mps", "speed_mps", "roll_rad", "pitch_rad",
           "drive_force_n", "mast_force_n")


def clock(seconds):
    tick = round(seconds*1e9)
    need(abs(tick*1e-9-seconds) < 1e-10 and tick % TICK == 0, "Not a control instant")
    return tick//TICK


def aligned_window(authorization):
    """Align only the comparison slider. Retain the actual clock on each truck."""
    stop = clock(authorization["stop_request_s"])
    first = clock(authorization["first_curve_approval_s"])
    need(stop-first == 200, "Different turn length")
    return first, stop, stop+75


def wire_row(packet, trial, row):
    seq = int(row["seq"])
    incoming, outgoing = packet["request"].split(), packet["command"].split()
    need(packet["seq"] == seq and incoming[:4] == [
        "LWLT1", trial["run_id"], trial["world_sha256"], str(seq)] and
        outgoing[:5] == ["LWLT1", "C", trial["run_id"], str(seq), row["reason"]] and
        list(map(float, incoming[4:])) == [float(row[k]) for k in (
            "time_s", "requested_speed_mps", "requested_curvature_inv_m", "speed_mps", "mast_m", "mast_mps")] and
        list(map(float, outgoing[5:])) == [float(row[k]) for k in (
            "approved_speed_mps", "approved_curvature_inv_m", "mast_goal_m")],
        "Unpaired request or native reply")
    return [packet["request"], packet["command"]]


def model_parts(world):
    """Use actual source collisions for inspection, including the spherical tires."""
    out = {}
    for name in ("rover", "pallet", "selected_carton"):
        for node in world.findall(f"model[@name='{name}']/link"):
            key = name+"/"+node.get("name")
            parts = out[key] = []
            for shape in node.findall("collision"):
                size = shape.find("geometry")[0]
                need(size.tag in ("box", "sphere"), "Unknown silhouette")
                parts.append([shape.get("name"), size.tag, list(map(float, size[0].text.split())),
                              list(map(float, shape.findtext("pose", "0 0 0 0 0 0").split()))])
    return out


def pack(key, plan, ref):
    folder = BASE/key
    trial = json.loads(get(folder/"trial.json", ref["trial_sha256"]))
    mode, height, step = CASES[key]
    need((trial["mode"], trial["height"], trial["step_s"]) == (mode, height, step)
         and trial["run_id"] == ref["run_id"] and trial["world_sha256"] == ref["world_sha256"]
         and trial["control_s"] == plan["controller_step_s"] == .02 and trial["samples"] == 1650
         and trial["donor_run"] == plan["donor_run"] and
         trial["stop_request_s"] == ref["authorization"]["stop_request_s"], "Different experiment")
    get(BASE/"plan.json", trial["plan_sha256"])
    sources = {"trial.json": ref["trial_sha256"]}

    def read(name):
        sources[name] = trial["files"][name]
        return get(folder/name, sources[name])

    world = ET.fromstring(read("world.sdf")).find("world")
    z, radii, kg, _ = floor_geometry(world)
    need(kg == ref["sdf_mass_kg"] and z == 0 and len(set(radii.values())) == 1 and
         float(world.findtext("physics/max_step_size")) == step and
         sources["world.sdf"] == ref["world_sha256"], "Different support surface or timing")
    history = json.loads(gzip.decompress(read("poses.json.gz")))
    rows = list(csv.DictReader(io.StringIO(read("trace.csv").decode("utf8"))))
    need(history["run_id"] == trial["run_id"] and len(history["frames"]) == len(rows) == trial["samples"] and
         history["link_order"] == {"rover": JOINTS, "pallet": ["load"], "selected_carton": ["parcel"]},
         "Different poses or link order")
    wire = None
    if mode == "QNX":
        native = json.loads(read("native.json"))
        wire = json.loads(gzip.decompress(read("wire.json.gz")))
        need(native["run_id"] == trial["run_id"] and native["world_sha256"] == trial["world_sha256"]
             and native["status"] == "complete" and len(wire) == len(rows), "Wrong QNX run")
    read("contact-packets.json.gz")
    forces, _ = wheel_packets(folder)
    first, stop, last = aligned_window(ref["authorization"])
    request = clock(ref["authorization"]["first_turn_request_s"])
    need(request == 75 and request <= first and last < len(rows), "Wrong sample window")
    # Preserve all recorded poses during pre-admission for the raised native case.
    # Forces in between control samples are never carried ahead to the next row.
    packets, indices = force_sets(forces, request, last)
    wheel_indices = [JOINTS.index("wheel_"+w) for w in ORDER]
    frames = []
    for seq, ix in enumerate(indices, request):
        f, row = history["frames"][seq-1], rows[seq-1]
        need(seq == f["seq"] == int(row["seq"]) == clock(f["time_s"]) and
             f["time_s"] == float(row["time_s"]), "Mixed simulation clocks")
        links = f["poses"]["rover"]+f["poses"]["pallet"]+f["poses"]["selected_carton"]
        need(len(links) == 13 and all(len(p) == 7 and abs(math.hypot(*p[3:])-1) < 1e-6 for p in links),
             "Non-rigid frame")
        gaps = [1000*(links[i][2]-z-radii[w]) for i, w in zip(wheel_indices, ORDER)]
        sampled = packets[ix] if ix is not None else [TICK*seq, None, None, None, None]
        need(sampled[0] == TICK*seq, "Wrench and pose at different instants")
        reply = wire_row(wire[seq-1], trial, row) if wire else None
        frames.append(dict(seq=seq, t=f["time_s"], phase=row["reason"], pose=links, gap=gaps,
                           forces=sampled[1:], wire=reply, **{k: float(row[k]) for k in METRICS}))
    for i, w in enumerate(ORDER):
        peak = max(f["gap"][i] for f in frames)
        need(abs(peak-1000*ref["motion"]["maximum_wheel_floor_gap_m"][w]) < 1e-8 or
             ref["motion"]["maximum_gap_time_s"][w] > last*.02, "Unexpected wheel peak")
    need(all((f["phase"] == "SET_TRAVEL_HEIGHT" and f["approved_speed_mps"] == 0) for f in frames[:first-request])
         and frames[first-request]["approved_speed_mps"] > 0 and
         frames[stop-request]["approved_speed_mps"] == 0, "Unexpected admission or stop")
    order = ["rover/"+k for k in JOINTS] + ["pallet/load", "selected_carton/parcel"]
    shapes = model_parts(world)
    need(set(order) == set(shapes), "Incomplete body geometry")
    meta = dict(key=key, run=trial["run_id"], sources=sources, step=step, mode=mode, first=first,
                stop=stop, last=last, request=request, radii=radii, floor=z, order=order, shapes=shapes,
                verdict=ref["outcome"], guest=ref["guest"], initial=height, mass=kg)
    return meta, frames


def brief(meta, frames):
    """Small audit trail. A row missing a corner cannot provide a four-wheel sum."""
    window = frames[meta["first"]-meta["request"]:]
    peak = max(window, key=lambda f: f["gap"][2])
    hits = [r for r in window if r["gap"][2] > 2]
    marker = frames[meta["stop"]+14-meta["request"]]
    return dict(key=meta["key"], run=meta["run"], trial=meta["sources"]["trial.json"],
                first=meta["first"], stop=meta["stop"], last=meta["last"], displayed=len(frames),
                max_rl_mm=peak["gap"][2], peak_seq=peak["seq"], above_2mm=[r["seq"] for r in hits],
                max_abs_roll_deg=math.degrees(max(abs(f["roll_rad"]) for f in window)),
                marker_s=marker["t"], marker_seq=marker["seq"], marker_gaps_mm=marker["gap"],
                marker_forces_n=marker["forces"], marker_speed_mps=marker["speed_mps"],
                matched_by_wheel=[sum(r["forces"][i] is not None for r in window) for i in range(4)],
                all_four=sum(None not in r["forces"] for r in window), outcome=meta["verdict"])


def build(target):
    plan = json.loads(get(BASE/"plan.json"))
    result = json.loads(get(BASE/"report.json"))
    get(BASE/"plan.json", result["plan_sha256"])
    need(plan["measured_outcomes"]["wheel_lift_gap_m"] == .002 and plan["warmup_s"] == 1.5 and
         plan["measured_outcomes"]["sustained_lift_s"] == .1, "Different event criteria")
    target.mkdir(parents=True)
    index = dict(schema=VERSION, plan=result["plan_sha256"], report=sha(get(BASE/"report.json")),
                 slot=plan["donor_slot"], runs={})
    for key in KEYS:
        mode, height, dt = CASES[key]
        ref, = (r for r in result["runs"] if (r["mode"], r["initial_height"], r["step_s"]) == (mode, height, dt))
        meta, frames = pack(key, plan, ref)
        raw = compact({"meta": meta, "frames": frames}).encode("utf8")
        payload = gzip.compress(raw, compresslevel=8, mtime=0)
        (target/(key+".gz")).write_bytes(payload)
        index["runs"][key] = dict(sha=sha(payload), **brief(meta, frames))
        print(key, len(frames), "poses,", len(payload), "bytes", flush=True)
    (target/"index.json").write_bytes((json.dumps(index, indent=2, allow_nan=False)+"\n").encode("utf8"))


def render(target):
    info = json.loads(get(target/"index.json"))
    get(BASE/"report.json", info["report"])
    get(BASE/"plan.json", info["plan"])
    need(info["schema"] == VERSION and list(info["runs"]) == KEYS, "Different cases")
    parts = []
    for key, note in info["runs"].items():
        data = get(target/(key+".gz"), note["sha"])
        trial = json.loads(get(BASE/key/"trial.json", note["trial"]))
        need(trial["run_id"] == note["run"], "Changed case")
        parts.append(f'<script id="trial-{key}" type="application/octet-stream">{encode(data)}</script>')
    skin = json.loads(get(REVIEW/"truck.json"))
    info["truck"] = skin["payload_sha256"]
    truck = get(REVIEW/"truck.js", skin["file_sha256"]).decode("utf8")
    html = (ASSETS/"reach_stop.html").read_text(encoding="utf8")
    files = dict(CSS=ASSETS/"reach_stop.css", STAGE=ASSETS/"reach_stop_stage.js", APP=ASSETS/"reach_stop.js",
                 LICENSE=THREE/"LICENSE", THREE=THREE/"three.min.js")
    embeds = {k: f.read_text(encoding="utf8") for k, f in files.items()}
    srt = get(ROOT / "results/web-sweep/reach-balance/film/captions.srt").decode("utf8")
    vtt = "WEBVTT\n\n" + re.sub(r"(\d\d:\d\d:\d\d),(\d{3})", r"\1.\2", srt)
    embeds.update(INDEX=compact(info).replace("<", "\\u003c"), DATA="\n".join(parts), TRUCK=truck,
                  CAPTIONS=encode(vtt.encode("utf8")))
    for key, value in embeds.items():
        tag = "@@"+key+"@@"
        need(html.count(tag) == 1, "Bad template field "+key)
        html = html.replace(tag, value)
    return html.encode("utf8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    cli.add_argument("--build", action="store_true")
    cli.add_argument("--out", type=Path)
    cli.add_argument("--check", type=Path)
    args = cli.parse_args()
    if not (args.build or args.out or args.check):
        cli.error("Select --build, --out or --check")
    if args.build:
        build(args.cache)
    if args.out or args.check:
        doc = render(args.cache)
        if args.check:
            need(get(args.check) == doc, "Brake replay changed")
        if args.out:
            with args.out.open("xb") as out:
                out.write(doc)
        print("PASS", len(doc), sha(doc))


if __name__ == "__main__":
    main()
