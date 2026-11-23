"""Expose measured Gazebo link motion and the corresponding SDF visual geometry."""
import csv
import json
import re
import xml.etree.ElementTree as ET

from operator_ui.target_records import inside, route_proof, sha256


def metadata(results, key):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,90}", key):
        raise ValueError("Unknown motion record.")
    folder = results / "robot_motion" / key
    path = folder / "mission.json"
    if not inside(results, path):
        raise ValueError("Motion capture unavailable.")
    mission = json.loads(path.read_bytes())
    native = route_proof(results, folder, mission)
    if not native:
        raise ValueError("A matching native route receipt is required.")
    motion = folder / "poses.json.gz"
    capture = mission["pose_capture"]
    receipt = json.loads((folder/"native.json").read_bytes())
    if (not inside(results, motion) or capture["file"] != motion.name or
            sha256(motion) != capture["sha256"] or receipt.get("poses_sha256") != capture["sha256"]):
        raise ValueError("The captured pose bytes do not match the mission receipt.")
    return folder, mission, native


def catalog(results):
    entries = []
    for folder in sorted((results/"robot_motion").glob("*")):
        try:
            _, m, _ = metadata(results,folder.name)
            entries.append(dict(id=folder.name,profile=m["profile"],policy=m["policy"],seconds=m["terminal"]["time_s"]))
        except (ValueError, KeyError, OSError, TypeError):
            continue
    return entries


def visual_shapes(world):
    model = ET.parse(world).find(".//model[@name='rover']")
    shapes = []
    for link in model.findall("link"):
        for visual in link.findall("visual"):
            geometry = visual.find("geometry")[0]
            item = dict(link=link.attrib["name"],name=visual.attrib["name"],shape=geometry.tag,
                        pose=[float(v) for v in visual.findtext("pose","0 0 0 0 0 0").split()],
                        color=[float(v) for v in visual.findtext("material/diffuse").split()[:3]])
            if geometry.tag == "box":
                item["size"] = [float(v) for v in geometry.findtext("size").split()]
            elif geometry.tag == "sphere":
                item["radius"] = float(geometry.findtext("radius"))
            else:
                raise ValueError("Unsupported SDF visual geometry.")
            shapes.append(item)
    return shapes


def scene(results, key):
    folder, m, native = metadata(results,key)
    shapes = visual_shapes(folder/"world.sdf")
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        trace = [dict(tick=int(r["tick"]),speed=float(r["speed_mps"]),reason=r["reason"],roll=float(r["roll_deg"]),
                      command_seq=int(r["command_seq"]),source_seq=int(r["source_seq"])) for r in csv.DictReader(f)]
    reference = json.loads((results/"route_v1"/m["profile"]/"route.json").read_bytes())["route"]
    return dict(id=key,run_id=m["run_id"],profile=m["profile"],policy=m["policy"],physics=m["physics"],
                release=native["release"],trace=trace,shapes=shapes,world_sha256=m["world_sha256"],
                route=reference,seconds=m["terminal"]["time_s"],step_s=m["step_s"],terminal=m["terminal"],
                total_mass_kg=m["profile_parameters"]["mass_kg"],payload_kg=m["profile_parameters"]["payload_mass_kg"])
