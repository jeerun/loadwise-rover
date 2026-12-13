"""Pack the 30 fixed-load trials into a single offline force inspector.

Reuse the pallet-rack renderer and physical model. Keep solver wrenches on
their own clock. A native command, 13-body pose and host effort share a 20 ms
tick. No interpolation or additional simulation is performed here.
"""

import argparse
import array
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys

from operator_ui.pallet_rack_record import ROOT, REVIEW, compressed, geometry
from scripts import check_reach_reactions as axle
from scripts.check_reach_projection import BANK, DONOR, OUTPUT as PROJECTION, PHASES, get, need

ASSETS = ROOT / "operator_ui/static"
THREE = ROOT / "operator_ui/vendor/three-r160"
FORMAT = "loadwise-axle-playback/1"
ORDER = ("fl", "fr", "rl", "rr")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(data):
    return base64.b64encode(data).decode("ascii")


def compact(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def force_sets(series, first, last):
    """Keep all real tire observations, even between the displayed frames."""
    start, end = first * 20_000_000, last * 20_000_000
    timeline = []
    same_time = {}
    for t, values in series:
        ns = round(t*1e9)
        if start <= ns <= end:
            need(ns not in same_time and (not timeline or timeline[-1][0] < ns), "Repeated tire sample")
            same_time[ns] = len(timeline)
            timeline.append([ns, *(values.get(w) for w in ORDER)])
    indices = [same_time.get(seq*20_000_000) for seq in range(first, last+1)]
    need(len(timeline) > 0, "Missing force signal")
    return timeline, indices


def phase_markers(forces, case, receipt, kg, g):
    marks = {}
    need(receipt["run"] == case["run"] and receipt["trial_sha256"] == case["trial_sha256"],
         "Mismatched reaction or pose receipt")
    for name in PHASES:
        span = case["phases"][name]
        lo, hi = span["first_seq"], span["last_seq"]
        actual = axle.axle(forces, lo*.02, hi*.02, kg*g)
        need(actual == receipt["phases"][name], "Rear axle receipt disagrees with contact packets")
        marks[name] = dict(first=lo, last=hi, n=actual["min_rear_n"], ns=actual["min_rear_time_ns"],
                           count=actual["complete"])
    return marks


def pack(case, receipt, plan, stats):
    slot = case["slot"]
    path = BANK / slot
    trial, rows, forces = axle.sources(case, plan)

    def data(name):
        return get(path/name, trial["files"][name])

    def unpack(name):
        return json.loads(gzip.decompress(data(name+".json.gz")))

    native = json.loads(data("native.json"))
    run, world = trial["run_id"], trial["world_sha256"]
    need(case["mode"] == "QNX" and run == native["run_id"] == stats["run_id"] and
         plan["control_s"] == .02 and native["status"] == "complete" and native["mode"] == "QNX" and
         native["guest_identity"]["system"] == "QNX" and native["guest_identity"]["release"] == "8.0.0" and
         native["guest_elf_sha256"] == stats["control_elf_sha256"] and
         trial["files"]["world.sdf"] == world == stats["world_sha256"] == native["world_sha256"] and
         receipt["contacts_sha256"] == trial["files"]["contact-packets.json.gz"], "Unregistered pickup")
    kg = plan["truck_mass_kg"] + plan["carton_mass_kg"] + plan["pallet_mass_kg"]
    marks = phase_markers(forces, case, receipt, kg, plan["gravity_mps2"])
    wire, poses, act = unpack("wire"), unpack("poses"), unpack("actuation")["rows"]
    order = [(model, name, i) for model, names in poses["link_order"].items() for i, name in enumerate(names)]
    need(len(order) == 13 and len(rows) == len(poses["frames"]) == len(wire) == trial["samples"] and
         len(act) == trial["physics_steps"] and poses["run_id"] == run and
         poses["frame"] == "world XYZ metres, quaternion xyzw", "Different pose clock")
    # Start with the tines already inserted. Finish once the pallet has been
    # seated and the tines have cleared the fixed receiver.
    shown = [int(row["seq"]) for row in rows if row["phase"] in ("LIFT", *PHASES, "LOWER", "WITHDRAW")]
    first, last = shown[0], shown[-1]
    need(shown == list(range(first, last+1)), "Noncontiguous inspection")
    wrenches, indices = force_sets(forces, first, last)
    packed = array.array("d")
    frames = []
    events = {}
    for seq, ix in zip(shown, indices):
        row, frame, packet = rows[seq-1], poses["frames"][seq-1], wire[seq-1]
        obs = packet["request"].split()
        cmd = packet["command"].split()
        phase, t = row["phase"], frame["time_s"]
        events.setdefault(phase, seq)
        need(seq == frame["seq"] == packet["seq"] == int(row["seq"]) and
             t == float(row["time_s"]) == float(obs[4]) and abs(t-.02*seq) < 1e-9 and
             obs[:4] == ["LWPM1", run, world, str(seq)] and obs[5] == slot and
             cmd[:5] == ["LWPM1", "C", run, str(seq), phase], "Wrong native command for frame")
        drive, mast = float(row["drive_force_n"]), float(row["mast_force_n"])
        speed, stroke = float(row["forward_mps"]), float(row["mast_m"])
        effort = act[round(t/trial["step_s"])-1]
        need(effort[:2] == [round(t/trial["step_s"]), seq] and
             effort[2:6] == [drive*plan["wheel_radius_m"]/4]*4 and effort[-1] == mast and
             [drive, mast] == list(map(float, cmd[-2:])) and [speed, stroke] == [float(obs[9]), float(obs[11])],
             "Wrong application or motion sample")
        points = frame["poses"]
        need(points["rover"][0][:2] == list(map(float, obs[7:9])) and
             points["selected_carton"][0][:2] == list(map(float, obs[13:15])) and
             points["pallet"][0][:2] == list(map(float, obs[22:24])), "Wrong recorded bodies")
        for model, _, i in order:
            transform = points[model][i]
            need(len(transform) == 7 and all(abs(v) < 100 for v in transform), "Invalid rigid transform")
            packed.extend(transform)
        frames.append([seq, t, phase, speed, stroke, drive, mast, effort[2], ix, packet["command"]])
    need(all(events[name] == marks[name]["first"] for name in PHASES), "Incorrect time markers")
    if sys.byteorder != "little":
        packed.byteswap()
    metadata = dict(slot=slot, run=run, tier=case["tier"], board=trial["registration"]["board_top_m"],
                    first=first, last=last, events=events, marks=marks, observations=len(wrenches),
                    matched=sum(i is not None for i in indices),
                    source={**trial["files"], "trial.json": case["trial_sha256"]},
                    elf=native["guest_elf_sha256"], guest=native["guest_identity"])
    encoded = compressed(dict(slot=slot, run=run, order=[m+"/"+n for m, n, _ in order],
                              models=geometry(data("world.sdf")), poses=encode(packed.tobytes()),
                              frames=frames, forces=wrenches))
    return dict(**metadata, sha=sha(encoded)), encoded


def build(cache):
    """Make a transient cache so HTML design iterations do not decode all 31 archives."""
    overview = json.loads(get(BANK/"report.json"))
    plan = json.loads(get(BANK/"plan.json", overview["plan_sha256"]))
    projection = json.loads(get(PROJECTION))
    reactions = json.loads(get(axle.OUTPUT))
    get(PROJECTION, reactions["placement_sha256"])
    need(plan["model_id"] == reactions["model"] == projection["model"], "Different vehicles")
    need((plan["truck_mass_kg"], plan["carton_mass_kg"], plan["pallet_mass_kg"]) == (84, 12, 4),
         "Unexpected fixed load")
    cases = {p["slot"]: p for p in projection["trials"]}
    loads = {p["slot"]: p for p in reactions["trials"]}
    need(len(cases) == 30 and cases.keys() == loads.keys() == overview["cases"].keys() == set(plan["conditions"]),
         "Missing shelf")
    cache.mkdir(parents=True, exist_ok=False)
    manifest = dict(schema=FORMAT, model=plan["model_id"], case=DONOR, plan=overview["plan_sha256"],
                    projection=sha(get(PROJECTION)), reactions=sha(get(axle.OUTPUT)), slots={})
    for slot, case in sorted(cases.items()):
        need(case["trial_sha256"] == overview["cases"][slot]["trial_sha256"], "Wrong pickup")
        meta, payload = pack(case, loads[slot], plan, overview["cases"][slot])
        (cache/(slot+".gz")).write_bytes(payload)
        manifest["slots"][slot] = meta
        print(slot, len(payload), "bytes", meta["matched"], "/", meta["last"]+1-meta["first"], flush=True)
    (cache/"index.json").write_bytes(compact(manifest).encode())


def inspection_orbit(source):
    """Decorate the existing orbit only in this export, preserving the earlier byte-checked desk."""
    changes = {
        "  function label(id){": """  const bay = dressForceBay({T, renderer, scene, camera, sun, floor, mats, wood});
  let closeWheels = false;
  function label(id){""",
        "  function stage(r){": """  function stage(r){
    closeWheels=false;""",
        "  function draw(){": """  function draw(){
    if (!run || !actor[body]) return;""",
        "          setLocal(m,shape);": """          bay.finishPart(m, part, type);
          setLocal(m,shape);""",
        "    angle=-2.25;elevation=.28;distance=6.3;orbitX=orbitY=0;": """    angle=-.45;elevation=.12;distance=6.3;orbitX=orbitY=0;
    bay.address(r, actor);""",
        "    const d=distance*Math.cos(elevation);": """    const span=bay.frame(focus, closeWheels, w, h, distance, elevation, actor[body].position);
    const d=span*Math.cos(elevation);""",
        "focus.z+distance*Math.sin(elevation)": "focus.z+span*Math.sin(elevation)",
        "renderer.render(scene,camera);": "renderer.render(scene,camera);bay.locate(w,h,closeWheels);",
        "return {stage,setFrame,zoom,inspect,rotate": """return {stage,setFrame,zoom,inspect,
    wheels(on){closeWheels=on;angle=-.54;elevation=on?.24:.16;distance=6.3;draw()},
    rotate""",
        "source(on){sourceShapes=on;": "source(on){bay.showRoom(!on);sourceShapes=on;",
    }
    for key, value in changes.items():
        need(source.count(key) == 1, "Update inspection camera hook "+key)
        source = source.replace(key, value)
    return source


def render(cache):
    index = json.loads(get(cache/"index.json"))
    plan = json.loads(get(BANK/"plan.json", index["plan"]))
    get(PROJECTION, index["projection"])
    get(axle.OUTPUT, index["reactions"])
    need(index["schema"] == FORMAT and set(index["slots"]) == set(plan["conditions"]), "Stale archive index")
    bundles = []
    for slot, meta in index["slots"].items():
        payload = get(cache/(slot+".gz"), meta["sha"])
        trial = json.loads(get(BANK/slot/"trial.json", meta["source"]["trial.json"]))
        need(trial["run_id"] == meta["run"] and trial["slot"] == slot, "Wrong archived trial")
        bundles.append(f'<script type="application/octet-stream" id="case-{slot}">{encode(payload)}</script>')
    skin = json.loads(get(REVIEW/"truck.json"))
    index["truck"] = skin["payload_sha256"]
    truck = get(REVIEW/"truck.js", skin["file_sha256"]).decode()
    html = (ASSETS/"reach_forces.html").read_text(encoding="utf-8")
    parts = {
        "STYLES": ASSETS/"reach_forces.css", "LICENSE": THREE/"LICENSE", "THREE": THREE/"three.min.js",
        "ORBIT": ASSETS/"pallet_rack_orbit.js", "PLAYER": ASSETS/"reach_forces.js",
    }
    content = {name: path.read_text(encoding="utf-8") for name, path in parts.items()}
    room = (ASSETS/"reach_force_room.js").read_text(encoding="utf-8")
    content["ORBIT"] = room + "\n" + inspection_orbit(content["ORBIT"])
    content.update(INDEX=compact(index).replace("<", "\\u003c"), BUNDLES="\n".join(bundles), TRUCK=truck)
    for name, value in content.items():
        tag = "@@"+name+"@@"
        need(html.count(tag) == 1, "Missing template field "+tag)
        html = html.replace(tag, value)
    return html.encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="Local work directory outside the published site")
    parser.add_argument("--build", action="store_true", help="Verify archives and write a new cache")
    parser.add_argument("--out", type=Path, help="Write a new offline HTML file")
    parser.add_argument("--check", type=Path, help="Compare an existing HTML file")
    args = parser.parse_args()
    if not args.build and not args.out and not args.check:
        parser.error("Choose --build, --out or --check")
    if args.build:
        build(args.cache)
    if args.out or args.check:
        finished = render(args.cache)
        if args.out:
            with args.out.open("xb") as f:
                f.write(finished)
        if args.check:
            need(get(args.check) == finished, "Different offline inspection")
        print("PASS", len(finished), "bytes", sha(finished))
