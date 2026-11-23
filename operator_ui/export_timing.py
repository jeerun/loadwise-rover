"""Package the held-out cart schedule experiment as a standalone comparison bench."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_crossing import cart_shapes, check, read_json, sha256, shape_list
from sim.forklift_world import PICKUP_X
from sim.run_route import END, RADIUS, TURN_END, TURN_START

SOURCE = ROOT / "results/timing-sweep"
STATIC = ROOT / "operator_ui/static"
FIELDS = ["speed_mps", "issued_target_mps", "target_mps", "front_gap_m", "lateral_gap_m",
          "s_m", "pallet_bottom_m"]


def panel(side):
    return f"""<article class="pane" data-side="{side}"><div class="panel-head"><div class="panel-name"><span class="letter">{side}</span><h3 id="title-{side}">Loading</h3></div><div class="panel-meta" id="meta-{side}"></div></div>
    <canvas class="stage" id="stage-{side}" aria-label="Replay {side}, measured Gazebo link poses"></canvas>
    <dl class="panel-stats"><div><dt>Speed</dt><dd id="speed-{side}">—</dd></div><div><dt>Wheel target</dt><dd id="target-{side}">—</dd></div><div><dt>Gap in overlap</dt><dd id="gap-{side}">—</dd></div></dl>
    <p class="status-line"><strong id="result-{side}"></strong><small id="stamp-{side}"></small></p></article>"""


def load_case(folder, stats):
    mission = read_json(folder / "mission.json")
    check(stats["run_id"] == mission["run_id"] and stats["policy"] == mission["blind_strategy"]
          and stats["offset_s"] == mission["timing_offset_s"] and stats["step_s"] == mission["step_s"],
          f"Timing report does not identify {folder.name}")
    hashes = mission["artifact_sha256"]
    for name in ("trace.csv", "poses.json.gz", "world.sdf", "contacts.json", "commands.json.gz"):
        check(hashes[name] == sha256(folder / name), f"Changed timing artifact {folder.name}/{name}")
    check(mission["contacts"]["packets_sha256"] == sha256(folder / "contact-packets.json.gz"),
          "Solver packets differ from the mission record")
    with gzip.open(folder / "poses.json.gz", "rt", encoding="utf-8") as fin:
        poses = json.load(fin)
    check(poses["run_id"]==mission["run_id"] and poses["frame"]=="world" and poses["units"]=="m"
          and poses["pose_components"]==["x","y","z","qx","qy","qz","qw"]
          and stats["mission_sha256"]==sha256(folder/"mission.json") and stats["poses_sha256"]==hashes["poses.json.gz"],
          "Pose journal is missing its exact mission identity or units")
    links = poses["link_order"]
    geometry = shape_list(folder/"world.sdf", links) + cart_shapes(folder/"world.sdf", links)
    with (folder / "trace.csv").open(newline="", encoding="utf-8") as fin:
        frames = []
        for i, (row, frame) in enumerate(zip(csv.DictReader(fin), poses["frames"], strict=True)):
            check(int(row["tick"]) == i and abs(float(row["time_s"])-frame["time_s"]) < 1e-8,
                  "Pose and trace clocks differ")
            values = [float(row[k]) for k in FIELDS]
            check(all(math.isfinite(v) for v in values) and len(frame["poses"]) == len(links),
                  "Invalid timing frame")
            frames.append([round(frame["time_s"], 6),
                           [[round(v, 6) for v in pose] for pose in frame["poses"]],
                           [round(v, 6) for v in values]])
    result = {k:stats[k] for k in ("run_id","policy","offset_s","backend","step_s","classification",
                                   "terminal_s","docked","retained_load","min_approach_gap_m",
                                   "stop_during_occupancy","events","native_reply_count")}
    result.update(folder=folder.relative_to(ROOT).as_posix(), frames=frames,
                  cart_start_s=mission["cart_start_s"], artifact_sha256=hashes, mission_sha256=stats["mission_sha256"],
                  contacts=stats["contacts"], cart_lane_interval_s=stats["cart_lane_interval_s"],
                  rover_lane_interval_s=stats["rover_lane_interval_s"],
                  controller_sha256=mission["controller_sha256"])
    check(len(frames)==mission["samples"] and abs(frames[-1][0]-result["terminal_s"])<1e-6,
          "Missing timing frames")
    if result["backend"]=="qnx":
        path=folder/"native-session/native.json"
        receipt=read_json(path)
        check(receipt["run_id"]==mission["run_id"] and receipt["route_governor_sha256"]==result["controller_sha256"]
              and receipt["status"]=="passed" and receipt["command_audit"]["matched_all"]
              and sha256(folder/"native-session/interactions.jsonl.gz")==receipt["interactions_sha256"]
              and result["native_reply_count"]==receipt["response_count"]==2*len(frames),
              "Native recording does not match guest evidence")
        result["native_receipt_sha256"]=sha256(path)
    return result, links, geometry


def dataset():
    report, plan = read_json(SOURCE/"report.json"), read_json(SOURCE/"plan.json")
    raw = {"schema":"loadwise-cart-timing-exhibit/1","columns":FIELDS,
           "offsets":plan["offsets_s"],"selected":report["selected_offsets_s"],
           "plan_sha256":sha256(SOURCE/"plan.json"),"report_sha256":sha256(SOURCE/"report.json"),
           "route":[PICKUP_X+TURN_START,RADIUS,END-TURN_END+RADIUS], "runs":[]}
    geometry = links = None
    for key, stats in sorted(report["runs"].items()):
        folder=SOURCE/key
        check(folder.resolve().is_relative_to(SOURCE.resolve()), "Source directory outside the grid")
        run, ordered_links, shapes = load_case(folder,stats)
        if geometry is not None:
            check(geometry==shapes and links==ordered_links, "Unmatched geometry in the held-out grid")
        geometry, links = shapes, ordered_links
        raw["runs"].append(run)
    raw.update(shapes=geometry, links=links)
    check(len(raw["runs"])==22 and len({r["run_id"] for r in raw["runs"]})==22, "Incomplete grid or repeated trial")
    return raw


def build(out, verify):
    raw=json.dumps(dataset(),separators=(",",":"),allow_nan=False).encode()
    compressed=base64.b64encode(gzip.compress(raw,compresslevel=6,mtime=0)).decode()
    template=(STATIC/"timing.html").read_text(encoding="utf-8")
    for key,value in {"STYLE":(STATIC/"timing.css").read_text(encoding="utf-8"),
                      "JS":(STATIC/"timing.js").read_text(encoding="utf-8"),
                      "PANELS":panel("A")+panel("B")}.items():
        check(template.count("{{"+key+"}}")==1, "Missing timing template field")
        template=template.replace("{{"+key+"}}",value)
    before,after=template.split("{{DATA}}")
    if verify:
        shipped=out.read_text(encoding="utf-8")
        check(shipped.startswith(before) and shipped.endswith(after)
              and gzip.decompress(base64.b64decode(shipped[len(before):-len(after)],validate=True))==raw,
              "Released timing workbench differs from its measurements or interface")
    else:
        out.parent.mkdir(exist_ok=True,parents=True)
        out.write_bytes((before+compressed+after).encode("utf-8"))
    print(out.name,out.stat().st_size,"bytes",hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=ROOT/"submission/Crossing-Timing.html")
    args=parser.parse_args()
    build(args.out,args.check)
