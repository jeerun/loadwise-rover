"""Export the measured body, axle and contact-pad motions from the heave bench."""
import argparse
import base64
import csv
import gzip
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evidence_compare import check_record
from gazebo_bridge.check_forklift import body
from operator_ui.export_forklift import check, read_json
from operator_ui.export_terrain import digest

STUDY = ROOT / "results/leveling-study"
STATIC = ROOT / "operator_ui/static"
LINKS = ("deck", "front_axle", "rear_axle", "front_pad", "rear_pad")
METRICS = ("q_m", "target_m", "force_n", "pad_target_z_m")


def geometry(path, policy, links=LINKS):
    """Express each collision primitive in its recorded link frame."""
    world = ET.parse(path).find("world")
    shapes = []
    for name in links:
        link = world.find(f".//link[@name='{name}']")
        check(link is not None, f"Missing collision link {name}")
        for collision in link.findall("collision"):
            pos = list(map(float, collision.findtext("pose", "0 0 0 0 0 0").split()))
            check(pos[3:] == [0., 0., 0.], "Unexpected local collision rotation")
            part = dict(link=name, name=collision.get("name"), pos=pos[:3])
            solid = collision.find("geometry")[0]
            if solid.tag == "box":
                part["size"] = list(map(float, solid.findtext("size").split()))
            elif solid.tag == "sphere":
                part["radius"] = float(solid.findtext("radius"))
            else:
                raise ValueError("Unsupported contact primitive " + solid.tag)
            shapes.append(part)
    for side in ("front", "rear"):
        joint = world.find(f".//joint[@name='{side}_strut']")
        check(joint.get("type") == ("prismatic" if policy == "active" else "fixed")
              and joint.findtext("parent") == "deck" and joint.findtext("child") == side+"_axle",
              "Unexpected suspension joint")
        if policy == "active":
            check(joint.findtext("axis/xyz").split() == ["0", "0", "-1"], "Positive extension must move axle down")
    return shapes


def extract(folder, plan, plan_hash):
    policy, step = folder.name.split("-")
    mission = read_json(folder / "mission.json")
    hashes = {name:digest(folder/name) for name in ("mission.json", "trace.csv", "world.sdf", "poses.json.gz")}
    check(mission["plan_sha256"] == plan_hash and all(mission["artifact_sha256"][name] == hashes[name]
          for name in ("trace.csv", "world.sdf", "poses.json.gz")), "Receipt and run files differ")
    with gzip.open(folder/"poses.json.gz", "rt", encoding="utf-8") as source:
        poses = json.load(source)
    with (folder/"trace.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    links = poses["link_order"]
    check(set(links) == set(LINKS) and len(links) == len(LINKS) and
          poses["run_id"] == mission["run_id"] and mission["mode"] == policy and
          mission["step_s"] == int(step[:-2])*.001 and mission["samples"] == len(rows), "Unexpected pose journal")
    params = plan["inputs"]
    parts = geometry(folder/"world.sdf", policy)
    frames = []
    for n, (row, frame) in enumerate(zip(rows, poses["frames"], strict=True)):
        t = float(row["time_s"])
        check(t == frame["time_s"] and math.isclose(t, (n+1)*params["control_period_s"]),
              "Unsynchronized physical journal")
        bodies = [frame["poses"][links.index(name)] for name in LINKS]
        check(all(len(p) == 7 and all(map(math.isfinite, p)) and abs(sum(v*v for v in p[3:])-1) < 1e-7
                  for p in bodies), "Invalid recorded pose")
        deck = bodies[0]
        qx,qy,qz,qw = deck[3:]
        pitch = math.degrees(math.asin(max(-1., min(1., 2*(qw*qy-qz*qx)))))
        check(abs(pitch-float(row["deck_pitch_deg"])) < 1e-7, "Pitch and measured deck quaternion differ")
        axles = []
        for i, side in enumerate(("front", "rear")):
            q, target, force, pad_command = [float(row[f"{side}_{metric}"]) for metric in METRICS]
            local = body(deck, [bodies[1+i][:3]])[0]
            check(abs(local[0] - (1-2*i)*params["wheelbase_m"]/2) < .0001
                  and abs(-local[2]-params["neutral_axle_to_deck_m"]-q) < .0001,
                  "Axle journal and independent deck-relative stroke differ")
            check(abs(force) <= params["strut_force_limit_n"]+1e-6 and
                  (policy != "locked" or abs(force) < 1e-9), "Unexpected effort")
            pad = bodies[3+i]
            plate, = [p for p in parts if p["link"] == side+"_pad"]
            check(max(map(abs, pad[3:6])) < 1e-7, "Pad has rotated outside the vertical guide")
            top = pad[2]+plate["pos"][2]+plate["size"][2]/2
            check(abs(top-float(row[f"{side}_pad_top_z_m"])) < 1e-7, "Pad top and collision geometry differ")
            axles.append([q, target, force, top, pad_command])
        frames.append([t, float(row["equivalent_distance_m"]), pitch, bodies, *axles])
    lo, hi = plan["acceptance"]["window_s"]
    window = [f for f in frames if lo <= f[0] <= hi]
    check(window, "No samples in the declared comparison window")
    rms = math.sqrt(sum(f[2]**2 for f in window)/len(window))
    check(abs(rms-mission["grade_rms_pitch_deg"]) < 1e-7, "Independently calculated pitch RMS differs")
    return dict(run_id=mission["run_id"], policy=policy, step=step, digests=hashes, parts=parts,
                grade_rms_deg=rms, peak_abs_deg=max(abs(f[2]) for f in frames), frames=frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT/"submission/Suspension-Lab.html")
    args = parser.parse_args()
    plan = read_json(STUDY/"plan.json")
    plan_hash = digest(STUDY/"plan.json")
    runs = {name:extract(STUDY/name, plan, plan_hash) for name in plan["runs"]}
    for step in ("2ms", "1ms"):
        locked, active = [runs[policy+"-"+step] for policy in ("locked", "active")]
        check(locked["parts"] == active["parts"] and all(l[:2] == a[:2] for l,a in
              zip(locked["frames"], active["frames"], strict=True)), "Paired road input timeline differs")
    data = dict(schema="loadwise-suspension-viewer/1", plan_sha256=plan_hash, plan=plan, runs=runs,
                links=LINKS, axle_columns=["stroke_m", "setpoint_m", "issued_force_n", "pad_top_m", "pad_target_top_m"])
    template = (STATIC/"leveling.html").read_text(encoding="utf-8")
    for marker, ext in (("CSS","css"), ("JS","js")):
        template = template.replace("{{"+marker+"}}", (STATIC/("leveling."+ext)).read_text(encoding="utf-8"))
    before, after = template.split("{{DATA}}")
    if args.check:
        text = args.out.read_text(encoding="utf-8")
        check(text.startswith(before) and text.endswith(after), "Suspension playback templates differ")
        packed = base64.b64decode(text[len(before):-len(after)], validate=True)
        check_record(json.loads(gzip.decompress(packed)), json.loads(json.dumps(data, allow_nan=False)))
    else:
        raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        packed = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
        args.out.write_text(before+packed+after, encoding="utf-8", newline="\n")
    print(f"{args.out.name}: {len(runs)} measured suspension trials; {digest(args.out)}")


if __name__ == "__main__":
    main()
