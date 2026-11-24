"""Audit the frozen transfer-shuttle trials from archived files without Gazebo or QNX."""
import argparse
import base64
import csv
import gzip
import json
import math
from itertools import product
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from operator_ui.export_crossing import check, read_json, sha256, trial

BASE = ROOT/"results/shuttle-crossing"


def collision_corners(link):
    local = []
    for shape in link.findall("collision"):
        pose = list(map(float,shape.findtext("pose","0 0 0 0 0 0").split()))
        size = list(map(float,shape.findtext("geometry/box/size").split()))
        check(pose[3:]==[0,0,0],"Unexpected local orientation in the crossing fixture")
        local.extend(tuple(p+s*b/2 for p,s,b in zip(pose,size,signs)) for signs in product((-1,1),repeat=3))
    return local


def xy_extents(pose, corners):
    x,y,_,qx,qy,qz,qw = pose
    xs = [x+(1-2*qy*qy-2*qz*qz)*a+2*(qx*qy-qw*qz)*b+2*(qx*qz+qw*qy)*c for a,b,c in corners]
    ys = [y+2*(qx*qy+qw*qz)*a+(1-2*qx*qx-2*qz*qz)*b+2*(qy*qz-qw*qx)*c for a,b,c in corners]
    return min(xs),max(xs),min(ys),max(ys)


def verify_folder(folder, actor, plan):
    mission = read_json(folder/"mission.json")
    case = mission["scenario"]
    check(mission["schema"] == "loadwise-crossing-mission/1" and mission["crossing_actor"] == "shuttle"
          and mission["experiment_plan_sha256"] == sha256(BASE/"plan.json")
          and mission["reveal_gap_m"] == plan["frozen_cases"][case], "Run differs from the frozen shuttle plan")
    check(all(sha256(folder/name) == digest for name,digest in mission["artifact_sha256"].items()),
          "Physical artifact checksum mismatch")
    world = ET.parse(folder/"world.sdf")
    cart = world.find("./world/model[@name='cross_cart']/link[@name='cart']")
    hull = cart.find("collision[@name='cart_body']")
    dims = list(map(float,hull.findtext("geometry/box/size").split()))
    center = list(map(float,hull.findtext("pose").split()))[:3]
    mass = float(cart.findtext("inertial/mass"))
    check(len(cart.findall("collision")) == 1 and dims == actor["collision_dimensions_m"] == mission["actor_dimensions_m"]
          and center == actor["collision_center_m"] == mission["actor_com_m"] and mass == actor["mass_kg"] == mission["actor_mass_kg"],
          "Collision geometry and mass differ from the declared shuttle")
    check(list(map(float,cart.findtext("inertial/pose").split())) == [*center,0,0,0], "Wrong center of mass")
    for i,key in enumerate(("ixx","iyy","izz")):
        expected = mass * sum(n*n for j,n in enumerate(dims) if i != j) / 12
        check(math.isclose(float(cart.findtext("inertial/inertia/"+key)), expected, rel_tol=1e-9), "Wrong cuboid inertia")
    parts = cart.findall("visual")
    for part in parts:
        size = list(map(float,part.findtext("geometry/box/size").split()))
        location = list(map(float,part.findtext("pose").split()))
        check(location[3:] == [0,0,0] and all(abs(location[k]-center[k]) + size[k]/2 <= dims[k]/2 + 1e-9
                                            for k in range(3)), "Visible part exceeds the tested hull")
    journal = read_json(folder/"contacts.json")
    check(journal == mission["contacts"] and sha256(folder/"contact-packets.json.gz") == journal["packets_sha256"],
          "Contact sensor archive mismatch")
    with gzip.open(folder/"contact-packets.json.gz","rt") as stream:
        packets = json.load(stream)
    decoded = [event for packet in packets for event in decode(base64.b64decode(packet,validate=True))]
    check(decoded == journal["contacts"] and len(packets) == journal["message_count"], "Raw contact packet mismatch")
    first = min(decoded,key=lambda e:e["sim_s"]) if decoded else None
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as stream:
        samples = list(csv.DictReader(stream))
    check(all(int(row["tick"]) == i and math.isclose(float(row["time_s"]), (i+1)*mission["control_step_s"])
              for i,row in enumerate(samples)), "Discontinuous observation sequence")
    check(len(samples) == mission["samples"] and max(abs(float(s["rail_force_n"])) for s in samples) <= 120.000001,
          "Unbounded force or missing samples")
    ys = [float(s["cart_y_m"]) for s in samples]
    check(max(ys)-min(ys)>0.8 and max(abs(float(s["cart_x_m"])-3.8) for s in samples)<1.e-7,
          "Expected observed shuttle movement along the lateral guide")
    closest = min(float(s["gap_m"]) for s in samples if s["phase"]=="carry")
    check(closest == mission["min_projected_gap_m"], "Minimum gap differs from the trajectory")
    with gzip.open(folder/"poses.json.gz","rt") as stream:
        poses = json.load(stream)
    sources = [("fork",world.find("./world/model[@name='rover']/link[@name='fork']")),
               ("load",world.find("./world/model[@name='pallet']/link[@name='load']")),("cart",cart)]
    geometry = [(poses["link_order"].index(name),collision_corners(link)) for name,link in sources]
    first_intrusion = None
    for sample,observed in zip(samples,poses["frames"],strict=True):
        fork,load,carrier = [xy_extents(observed["poses"][index],corners) for index,corners in geometry]
        x0,x1,y0,y1 = min(fork[0],load[0]),max(fork[1],load[1]),min(fork[2],load[2]),max(fork[3],load[3])
        dx = carrier[0]-x1
        dy = max(carrier[2]-y1,y0-carrier[3])
        gap=math.hypot(max(dx,x0-carrier[1],0),max(dy,0))
        check(abs(gap-float(sample["gap_m"]))<1e-9, "Observed SDF hull gap differs from trace")
        if (first_intrusion is None and sample["phase"]=="carry" and float(sample["x_m"])<3.80 and dy<=0 and dx<.12):
            first_intrusion=observed["time_s"]
    check(first_intrusion==mission["events"]["overrun"], "The 120 mm reserve event differs from physical poses")
    if mission["producer"]=="qnx-lockstep":
        native = trial(folder, case)["receipt"]
        count = native["command_audit"]["exact_matched_requests_and_replies"]
    else:
        count = None
    return dict(run_id=mission["run_id"],scenario=case,step_s=mission["step_s"],outcome=mission["outcome"],
                mission_pass=mission["passed"],source_dirty=mission["source_dirty"],ticks=len(samples),native_replies=count,
                first_contact_sim_s=first["sim_s"] if first else None,
                first_contact_pair=[first[k]["name"] for k in ("collision1","collision2")] if first else None,
                contact_packets=len(packets),shuttle_y_range_m=[min(ys),max(ys)],min_gap_m=closest,
                sensor_sim_s=mission["events"]["detect"],reserve_crossed_sim_s=mission["events"]["overrun"],
                stopped_sim_s=mission["events"]["stop"],dock_sim_s=mission["events"]["dock"],
                visual_parts=len(parts),trace_sha256=sha256(folder/"trace.csv"))


def audit():
    plan = read_json(BASE/"plan.json")
    directories = sorted(p.parent for p in BASE.glob("*/mission.json"))
    runs = {d.name:verify_folder(d,plan["actor"],plan) for d in directories}
    sensitivity = {}
    for case in plan["frozen_cases"]:
        native = runs[f"qnx-{case}-2ms"]
        host = runs[f"host-{case}-2ms"]
        fine = runs[f"host-{case}-1ms"]
        gap_delta = abs(host["min_gap_m"]-fine["min_gap_m"])
        witnesses = {}
        for identifier in ("host", "qnx"):
            with (BASE/f"{identifier}-{case}-2ms"/"trace.csv").open(encoding="utf-8",newline="") as stream:
                witnesses[identifier] = list(csv.DictReader(stream))
        pairs = list(zip(witnesses["host"],witnesses["qnx"],strict=True))
        check(all(a["time_s"]==b["time_s"] for a,b in pairs), "Mismatched simulation times")
        sensitivity[case] = dict(host_native_trace_bytes_equal=native["trace_sha256"]==host["trace_sha256"],
                                 max_host_native_rover_xy_difference_m=max(math.hypot(
                                     float(a["x_m"])-float(b["x_m"]),float(a["y_m"])-float(b["y_m"])) for a,b in pairs),
                                 timestep_gap_delta_m=gap_delta,
                                 timestep_consistent=host["mission_pass"]==fine["mission_pass"] and gap_delta<=0.05)
    return dict(schema="loadwise-shuttle-crossing-audit/1",runs=runs,comparisons=sensitivity)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = audit()
    destination = BASE/"audit.json"
    if args.check:
        check(report == read_json(destination), "Shuttle audit differs from published evidence")
    else:
        destination.write_bytes((json.dumps(report,indent=2)+"\n").encode())
    print(f"Audited {len(report['runs'])} Gazebo trials against physical traces, contact packets and native replies.")
