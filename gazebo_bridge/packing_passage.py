"""Run four loaded Endurance carriers in a shared Gazebo world at the east portal."""
import argparse
import copy
import csv
import gzip
import hashlib
import json
import math
import platform
import secrets
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from gazebo_bridge.endurance_traffic import Carrier, gz
from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import Service
from gazebo_bridge.network_mission import force_request
from gazebo_bridge.pose_capture import LINK_ORDER
from operator_ui.factory_plan import packing_layout
from route_net.client import EnduranceLink
from scripts.provenance import source_sha256
from sim.endurance import MODEL_ID, SPEC, model_sha256
from sim.gazebo_world import world_sdf
from sim.parameters import parameters

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "results/endurance-v2/portal-fleet/plan.json"
WHEELS = ["fl", "fr", "rl", "rr"]
THICKNESS = .012


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_file(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def zipped_json(path, obj):
    raw = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode("utf-8")
    path.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))


def static_model(world, name):
    model = ET.SubElement(world, "model", name=name)
    ET.SubElement(model, "static").text = "true"
    return ET.SubElement(model, "link", name="surface")


def box(link, name, center, size, pitch=0.):
    for role in ("collision", "visual"):
        shape = ET.SubElement(link, role, name=name)
        ET.SubElement(shape, "pose").text = " ".join(format(n, ".15g") for n in (*center, 0., pitch, 0.))
        geom = ET.SubElement(ET.SubElement(shape, "geometry"), "box")
        ET.SubElement(geom, "size").text = " ".join(format(n, ".15g") for n in size)


def world_xml(plan, layout):
    xml = ET.fromstring(world_sdf(plan["profile"], plan["step_s"], model_id=MODEL_ID))
    world = xml.find("world")
    template = world.find("model[@name='rover']")
    world.remove(template)
    for name, (x, y) in plan["spawn_xy_m"].items():
        car = copy.deepcopy(template)
        car.set("name", name)
        car.find("pose").text = f"{x} {y} 0 0 0 0"
        world.append(car)
    seam = layout["entry_xy_m"][0]
    _, _, low, high = layout["bounds_xy_m"]
    _, _, south, north = layout["transfer_aisle_bounds_xy_m"]
    height = layout["clear_height_m"]
    for name, lo, hi in (("wall_left", low, south), ("wall_right", north, high)):
        box(static_model(world, name), "jamb", (seam,(lo+hi)/2, (height+.24)/2), (.32,hi-lo,height+.24))
    box(static_model(world, "lintel"), "beam", (seam,(north+south)/2,height+.12), (.32,north-south,.24))
    fixture_heights = {"pallet":.64, "bench":.88, "outfeed":.59, "supply-rack":1.94}
    for item in layout["fixtures"]:
        h = fixture_heights[item["kind"]]
        box(static_model(world, item["id"]), "envelope", (*item["center_xy_m"],h/2), (*item["size_xy_m"],h))
    for feature in layout["floor_features"]:
        link = static_model(world, feature["id"])
        points = feature["profile_xz_m"]
        for i, ((x0,z0),(x1,z1)) in enumerate(zip(points, points[1:])):
            slope = math.atan2(z1-z0, x1-x0)
            center = ((x0+x1)/2 + math.sin(slope)*THICKNESS/2, feature["center_y_m"],
                      (z0+z1)/2 - math.cos(slope)*THICKNESS/2)
            box(link, f"section_{i}", center, (math.hypot(x1-x0,z1-z0),feature["width_y_m"],THICKNESS), -slope)
    return ET.tostring(xml, encoding="unicode")


def support(layout, x, y):
    for feature in layout["floor_features"]:
        if abs(y-feature["center_y_m"]) <= feature["width_y_m"]/2:
            points = feature["profile_xz_m"]
            for (x0,z0),(x1,z1) in zip(points, points[1:]):
                if x0 <= x <= x1:
                    return z0 + (z1-z0)*(x-x0)/(x1-x0)
    return 0.


def simulate(out, plan, layout, link, rid, vehicles):
    dt, period = plan["step_s"], plan["control_period_s"]
    stride, settle = round(period/dt), round(plan["settle_s"]/dt)
    params = parameters(plan["profile"], model_id=MODEL_ID)
    fixture = gz.TestFixture(str((out/"world.sdf").resolve()))
    cars, rows, frames, messages = {}, [], [], []
    start = time.monotonic()
    link.packet_observer = lambda direction, packet, stamp: messages.append((direction,packet,stamp-start))
    command = None
    finished = False
    failure = None
    settled = 0
    previous_ax = 0.
    # Keep the independent 100 ms host lease advancing on its own clock at every physics step.
    def update(info, ecm):
        nonlocal command, finished, failure, settled, previous_ax
        if finished or failure:
            return
        try:
            if not cars:
                cars.update((name, Carrier(ecm,name)) for name in vehicles)
            it = info.iterations-1
            active = it-settle
            sample = active >= 0 and active % stride == 0
            rover = cars["transfer"]
            if active < 0:
                for car in cars.values():
                    car.apply(ecm, 0., 0.)
                return
            if sample:
                target_stamp = start + plan["settle_s"] + active*dt
                time.sleep(max(0.,target_stamp-time.monotonic()))
            sensed = time.monotonic()
            state = rover.sample(ecm)
            left = plan["target_x_m"]-state["x_m"]
            if sample:
                tick = len(rows)+1
                nominal = min(plan["cruise_mps"],math.sqrt(max(0.,2.6*(left-.12))))
                lat = plan["spawn_xy_m"]["transfer"][1]-state["y_m"]
                yaw = state["yaw_rad"]
                curvature = max(-.7,min(.7,2*(lat*math.cos(yaw)-.8*math.sin(yaw))/(.8**2+lat**2)))
                command = link.exchange(tick=tick,sim_ms=round(it*dt*1000),measured_ms=round(it*dt*1000),
                    sample_wall=sensed,planner_wall=time.monotonic(),speed=abs(state["speed_mps"]),clearance=left,
                    nominal=nominal,generation=1,forward=state["speed_mps"],to_turn=0.,route_curvature=0.,
                    requested_curvature=curvature,previous_ax=previous_ax)
            now = time.monotonic()
            command.expire(now)
            force = force_request(command, state["speed_mps"], params["mass_kg"])
            rover.apply(ecm, command.curvature, force)
            previous_ax = force/params["mass_kg"]
            for name in vehicles:
                if name != "transfer":
                    cars[name].apply(ecm, 0., 0.)
            if not sample:
                return
            poses = {name:car.pose_array(ecm) for name,car in cars.items()}
            drive = {name:[car.last_actuation[wheel]["drive_torque_nm"] for wheel in WHEELS]
                     for name,car in cars.items()}
            gaps = {}
            for name,car in cars.items():
                gaps[name] = [reading["gap_m"]-support(layout,*poses[name][2+i*2][:2])
                              for i,reading in enumerate(car.wheel_observations(ecm))]
            sim_s = round(active*dt,6)
            frames.append(dict(tick=tick,time_s=sim_s,poses=poses,wheel_torque_nm=drive))
            rows.append(dict(tick=tick,time_s=sim_s,state_seq=link.seq,source_seq=command.source_seq,
                command_seq=command.command_seq,reason=command.reason,speed_mps=state["speed_mps"],
                nominal_mps=nominal,approved_mps=command.target,force_n=force,torque_nm=drive["transfer"][0],
                curvature_1pm=command.curvature,apply_elapsed_s=now-start,lease_remaining_ms=max(0.,command.deadline-now)*1000,
                max_wheel_gap_m=max(gaps["transfer"]),parked_max_wheel_gap_m=max(max(v) for k,v in gaps.items() if k!="transfer")))
            parked = abs(left)<=plan["goal_error_m"] and abs(state["speed_mps"])<=plan["goal_speed_mps"]
            settled = settled+1 if parked else 0
            finished = settled>=plan["required_settled_samples"] or sim_s>=plan["timeout_s"]
        except Exception as exc:
            failure = exc

    fixture.on_pre_update(update)
    fixture.finalize()
    start = time.monotonic()
    server = fixture.server()
    while not finished and failure is None:
        if not server.run(True,50,False):
            raise RuntimeError("Shared Gazebo world stopped before the trial ended")
    if failure:
        raise failure
    with (out/"trace.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    zipped_json(out/"poses.json.gz", dict(schema="loadwise-packing-poses/1",run_id=rid,model_id=MODEL_ID,
        model_sha256=model_sha256(),link_order=LINK_ORDER,wheel_order=WHEELS,vehicles=vehicles,frames=frames))
    zipped_json(out/"wire.json.gz",messages)
    return settled>=plan["required_settled_samples"]


def run(args):
    out = args.out.resolve()
    registered = args.plan.read_bytes()
    plan = json.loads(registered)
    dt = plan["step_s"]
    period = plan["control_period_s"]
    if not (math.isfinite(dt) and math.isfinite(period) and 0 < dt <= period
            and math.isclose(round(period/dt)*dt, period, abs_tol=1e-12, rel_tol=0)
            and math.isclose(round(plan["settle_s"]/dt)*dt, plan["settle_s"], abs_tol=1e-12, rel_tol=0)):
        raise ValueError("Control and settling intervals must be whole numbers of positive physical steps")
    out.mkdir(exist_ok=False,parents=True)
    (out/"plan.json").write_bytes(registered)
    layout = packing_layout()
    (out/"world.sdf").write_text(world_xml(plan,layout),encoding="utf-8",newline="\n")
    vehicles = {name:dict(profile=plan["profile"],role="moving" if name=="transfer" else "parked") for name in plan["spawn_xy_m"]}
    target, _ = native_target(args)
    target.verify()
    rid = "portal-"+secrets.token_hex(8)
    service = Service(target, rid, "adaptive")
    try:
        service.ready_state()
        native = dict(run_id=rid,guest_identity=target.proof["guest_identity"],governor_pid=service.pid,
            receiver_pid=service.receiver,ready_line=service.ready,elf_sha256=target.expected,
            proof_sha256=digest(args.proof),deployment_sha256=digest(args.deployment),status="in_progress")
        json_file(out/"native.json",native)
        with EnduranceLink((target.guest,service.port),rid,plan["profile"],"adaptive",parameters(plan["profile"],model_id=MODEL_ID)) as link:
            reached = simulate(out,plan,layout,link,rid,vehicles)
        service.confirm()
        native.update(exit_line=service.exit_line,status="passed")
        json_file(out/"native.json",native)
    finally:
        service.close()
    inputs = ("plan.json","world.sdf","poses.json.gz","wire.json.gz","trace.csv","native.json")
    sources = ("gazebo_bridge/packing_passage.py","gazebo_bridge/endurance_traffic.py","gazebo_bridge/endurance_plant.py","operator_ui/factory_plan.py")
    git = lambda *args:subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
    record = dict(schema="loadwise-packing-passage/1",run_id=rid,model_id=MODEL_ID,model_sha256=model_sha256(),
        layout_sha256=layout["layout_sha256"],control="QNX 8.0",policy="adaptive",plant="Gazebo Harmonic Sim8/DART",
        host_os=platform.platform(),source_revision=git("rev-parse","HEAD"),dirty=bool(git("status","--porcelain")),
        sources={f:source_sha256(ROOT/f) for f in sources},files={f:digest(out/f) for f in inputs},vehicles=vehicles,
        reached_pose_goal=reached,step_s=plan["step_s"],control_period_s=plan["control_period_s"])
    json_file(out/"trial.json",record)
    print(rid, "Reached final pose:", reached)
    return 0 if reached else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--plan",type=Path,default=PLAN,help="Pre-registered physical trial plan")
    parser.add_argument("--owner-config",type=Path,required=True)
    parser.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    parser.add_argument("--deployment",type=Path,default=ROOT/"results/endurance-v2/native-build.json")
    raise SystemExit(run(parser.parse_args()))
