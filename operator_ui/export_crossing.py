"""Bundle the native aisle-crossing recordings, correlated decisions and measured link poses."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
sys.path[:0] = [str(ROOT), str(ROOT/"sim")]
from operator_ui.export_forklift import shape_list, read_json, check, ARTIFACTS
from operator_ui.target_records import proof_files, sha256, suite_facts
from sim.forklift_world import PICKUP_X
from sim.run_route import END, TURN_START, TURN_END, RADIUS

CASES = ("clear", "yield", "late")
FIELDS = ("phase","speed_mps","target_mps","issued_target_mps","issued_reason","reason",
          "pallet_bottom_m","front_gap_m","lateral_gap_m","gap_m","sensor_visible","occupied","hold","applied_tick")
TEXT = {"phase", "issued_reason", "reason"}
FLAGS = {"sensor_visible","occupied","hold"}


def sample_value(field, text):
    if field in TEXT:
        return text
    if field in FLAGS:
        check(text.lower() in ("0","1","true","false"), f"Invalid recorded flag {field}")
        return text.lower() in ("1","true")
    value = float(text)
    check(math.isfinite(value), f"Invalid recorded number {field}")
    return value


def cart_shapes(world_file, links):
    model = ET.parse(world_file).find("./world/model[@name='cross_cart']")
    body = model.find("link[@name='cart']")
    check(body is not None and "cart" in links, "Expected the recorded cart body")
    shapes = []
    for visual in body.findall("visual"):
        geom = visual.find("geometry")[0]
        item = dict(link="cart", name=visual.get("name"), shape=geom.tag,
                    pose=list(map(float,visual.findtext("pose","0 0 0 0 0 0").split())),
                    color=list(map(float,visual.findtext("material/diffuse").split()[:3])))
        if geom.tag == "box":
            item["size"] = list(map(float,geom.findtext("size").split()))
        elif geom.tag == "sphere":
            item["radius"] = float(geom.findtext("radius"))
        else:
            raise ValueError("Unsupported cart visual "+geom.tag)
        shapes.append(item)
    check(shapes, "Cart geometry is empty")
    return shapes


def trial(folder, case):
    mission = read_json(folder/"mission.json")
    receipt = read_json(folder/"native-session/native.json")
    native_file = folder/"native-session/interactions.jsonl.gz"
    hashes = {name:sha256(folder/name) for name in ARTIFACTS}
    check(mission["schema"]=="loadwise-crossing-mission/1" and mission["scenario"]==case and
          mission["artifact_sha256"] == {**hashes,"contacts.json":sha256(folder/"contacts.json")}
          and sha256(folder/"contact-packets.json.gz")==mission["contacts"]["packets_sha256"]
          and read_json(folder/"contacts.json")==mission["contacts"], f"Unbound physical artifact in {case}")
    hashes["mission.json"] = sha256(folder/"mission.json")
    check(receipt["physical_artifact_sha256"] == hashes and receipt["crossing_artifact_sha256"]==mission["artifact_sha256"]
          and receipt["schema"] == "loadwise-crossing-native/1" and receipt["scenario"]==case
          and receipt["run_id"] == mission["run_id"] and receipt["status"] == "passed"
          and receipt["ssh_remote_exit"] == 0 and mission["producer"] == "qnx-lockstep"
          and receipt["command_audit"]["matched_all"] and sha256(native_file) == receipt["interactions_sha256"],
          f"Native receipt differs from {case}")
    for _, digest, proof in proof_files(ROOT/"results"):
        if digest == receipt["proof_sha256"]:
            facts = suite_facts(proof,"route_governor")
            check(facts and facts["binary_sha256"] == receipt["route_governor_sha256"] == mission["controller_sha256"]
                  and facts["revision"] == receipt["build_revision"] and receipt["guest_identity"] == proof["guest_identity"],
                  "Deployed route binary differs")
            break
    else:
        raise ValueError("Missing native deployment proof")
    with gzip.open(folder/"poses.json.gz", "rt") as stream:
        poses = json.load(stream)
    with gzip.open(folder/"commands.json.gz", "rt") as stream:
        commands = json.load(stream)
    with (folder/"trace.csv").open(encoding="utf-8", newline="") as stream:
        trace = list(csv.DictReader(stream))
    check(poses["frame"] == "world" and poses["units"] == "m" and poses["pose_components"] == ["x","y","z","qx","qy","qz","qw"]
          and mission["run_id"] == poses["run_id"] == commands["run_id"] and
          len(trace) == len(poses["frames"]) == mission["samples"] and
          len(commands["records"]) == 2*len(trace) == receipt["response_count"] == receipt["command_audit"]["exact_matched_requests_and_replies"],
          f"Uncorrelated journals in {case}")
    order = poses["link_order"]
    cart, base = order.index("cart"), order.index("base")
    with gzip.open(native_file, "rt") as stream:
        for i,(decision,wire_line) in enumerate(zip(commands["records"],stream, strict=True)):
            wire = json.loads(wire_line)
            check(i == wire["index"] and decision["tick"] == i//2 and decision["request"] == wire["request"]
                  and decision["reply"] == wire["reply"], "Mismatched native decision")
    for i,(row,frame) in enumerate(zip(trace, poses["frames"])):
        check(frame["tick"] == int(row["tick"]) == i and frame["time_s"] == float(row["time_s"]) and
              len(frame["poses"]) == len(order) and all(len(p)==7 and all(math.isfinite(x) for x in p)
              and abs(sum(x*x for x in p[3:])-1)<1e-7 for p in frame["poses"])
              and frame["poses"][base][:2] == [float(row["x_m"]),float(row["y_m"])]
              and frame["poses"][cart][:2] == [float(row["cart_x_m"]),float(row["cart_y_m"])],
              f"Pose and trace mismatch in {case} at tick {i}")
        reply = commands["records"][2*i]["reply"].split()
        check(float(reply[0]) == float(row["issued_target_mps"]) and reply[3] == row["issued_reason"],
              f"Speed decision mismatch in {case} at tick {i}")
    shapes = shape_list(folder/"world.sdf", order) + cart_shapes(folder/"world.sdf", order)
    events = {k:v for k,v in mission["events"].items() if isinstance(v,(int,float)) and not isinstance(v,bool)}
    contacts = mission["contacts"]["contacts"]
    if contacts:
        first = min(contacts, key=lambda contact:contact["sim_s"])
        check({first[name]["name"] for name in ("collision1","collision2")} ==
              {"cross_cart::cart::cart_body","rover::fork::tine_right"},
              "Update the contact annotation for the new observed body pair")
        events["contact"] = first["sim_s"]
    for row in trace:
        if (sample_value("hold",row["hold"]) and row["issued_reason"] in ("DOCK","INFEASIBLE")
                and float(row["issued_target_mps"]) < float(row["nominal_mps"])-.005):
            events["reply"] = float(row["time_s"])
            break
    return dict(mission=mission, receipt=receipt, hashes=hashes, source_dir=folder.relative_to(ROOT).as_posix(),
                columns=FIELDS, samples=[[sample_value(f,row[f]) for f in FIELDS] for row in trace],
                poses=poses, shapes=shapes, events=events, route=dict(turn_start_m=PICKUP_X+TURN_START,
                    radius_m=RADIUS, turn_end_m=PICKUP_X+TURN_END, end_m=PICKUP_X+END))


def build(out, verify=False):
    records = {case:trial(ROOT/"results/crossing"/("qnx-"+case), case) for case in CASES}
    check(len({r["mission"]["run_id"] for r in records.values()})==len(CASES),"Duplicate native run")
    html = (STATIC/"crossing.html").read_text(encoding="utf-8")
    controls = (STATIC/"crossing.js").read_text(encoding="utf-8")
    write_page(out, verify, records, html, controls, paint_cart=True)


def write_page(out, verify, records, html, controls, paint_cart=False):
    payload = gzip.compress(json.dumps(records, allow_nan=False, separators=(",",":")).encode(), compresslevel=9, mtime=0)
    renderer = (STATIC/"robot_scene.js").read_text(encoding="utf-8").replace("export class RobotScene","class RobotScene")
    # Apply the crossing exhibit's paint treatment in the sorted visible-face pass. The source
    # renderer and previous, independently hashed offline exhibits keep their original bytes.
    face_hook = "if(f.side===1){"
    scale_label = 'c.fillText("0.25 m at focus",x,y-8);'
    check(renderer.count(face_hook)==1 and renderer.count(scale_label)==1, "Review the crossing renderer hooks")
    if paint_cart:
        renderer = renderer.replace(face_hook, "if(f.name==='cart_body') paintCartFace(f.side,uv,poly);\n      "+face_hook)
    renderer = renderer.replace(scale_label,
        'c.save();c.textAlign="right";c.fillText("0.25 m at focus",w-18,y-8);c.restore();')
    assets = {"DATA":base64.b64encode(payload).decode(),"STYLE":(STATIC/"crossing.css").read_text(encoding="utf-8"),
              "RENDERER":renderer,
              "CONTROLS":controls}
    for name, data in assets.items():
        key = "{{"+name+"}}"
        check(html.count(key)==1, "Missing template field "+key)
        html = html.replace(key,data)
    raw = html.encode("utf-8")
    if verify:
        # Different zlib builds may choose different encodings for identical recorded bytes.
        shipped = out.read_text(encoding="utf-8")
        before, after = html.split(assets["DATA"])
        check(shipped.startswith(before) and shipped.endswith(after), "Shipped crossing interface differs")
        compressed = base64.b64decode(shipped[len(before):-len(after)], validate=True)
        check(gzip.decompress(compressed) == gzip.decompress(payload), "Shipped crossing measurements differ")
        raw = out.read_bytes()
    else:
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(raw)
    print(out.name,len(raw),"bytes",hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"submission/Aisle-Crossing.html")
    p.add_argument("--check",action="store_true")
    args = p.parse_args()
    build(args.out,args.check)
