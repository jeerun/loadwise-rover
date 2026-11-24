"""A loaded fork rover approaches a measured crossing cart, yields and rearms after clearance."""
import argparse
import csv
from collections import deque
import json
import math
from pathlib import Path
import secrets
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.forklift_trial import (CommandLog, Rover, clamp, compressed_json, digest, gz,
                                         lowest_runner, nearest, point, pose_vector, speed_command, write_json)
from scripts.provenance import source_sha256
from sim.crossing_world import ACTORS, BODY, CART_X, START_Y, crossing_world
from sim.forklift_world import FORK, HEIGHTS, LOAD, PALLET_X, PICKUP_X, loaded_parameters
from sim.run_route import BINARY, DELAY, DT, END, TURN_START, govern_curvature

PLAN = ROOT / "results/crossing/plan.json"
BLIND_PLAN = ROOT / "results/blind-corner/plan.json"
TIMING_PLAN = ROOT / "results/timing-sweep/plan.json"
CASES = ("clear", "yield", "late")
LINKS = ["base","fork","load","wheel_fl","wheel_fr","wheel_rl","wheel_rr","cart"]


def projected_bounds(pose, parts, axis):
    x,y,z,w = pose[3:]
    row = ((1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)) if axis == 0 else
           (2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)))
    low, high = math.inf, -math.inf
    for _, _, size, center, _ in parts:
        origin = pose[axis] + sum(a*b for a,b in zip(row,center))
        half = sum(abs(a)*extent for a,extent in zip(row,size)) / 2
        low, high = min(low,origin-half), max(high,origin+half)
    return low, high


def crossing_gaps(poses, body=BODY):
    boxes = []
    for axis in (0,1):
        fork = projected_bounds(poses[1], FORK, axis)
        load = projected_bounds(poses[2], LOAD, axis)
        cart = projected_bounds(poses[-1], (body,), axis)
        boxes.append((min(fork[0],load[0]),max(fork[1],load[1]),*cart))
    rx0,rx1,cx0,cx1 = boxes[0]
    ry0,ry1,cy0,cy1 = boxes[1]
    lateral = max(cy0-ry1,ry0-cy1)
    separation = math.hypot(max(0., cx0-rx1, rx0-cx1), max(0., lateral))
    return cx0-rx1, lateral, separation


def collision_names(ecm, world, world_file):
    names={}
    for model_xml in ET.parse(world_file).findall("world/model"):
        model_name=model_xml.get("name")
        model=gz.Model(world.model_by_name(ecm,model_name))
        for link_xml in model_xml.findall("link"):
            link_name=link_xml.get("name")
            link=gz.Link(model.link_by_name(ecm,link_name))
            for collision_xml in link_xml.findall("collision"):
                name=collision_xml.get("name")
                entity=link.collision_by_name(ecm,name)
                if entity:
                    names[str(entity)]=f"{model_name}::{link_name}::{name}"
    return names


class Pickup:
    """Same insertion, stop check and free-pallet lift conditions as the retained forklift mission."""
    def __init__(self):
        self.phase = "settle"
        self.stable = 0

    def update(self, t, x, speed, q, dq, clearance, longitudinal, lateral):
        if self.phase == "settle" and t >= .5:
            self.phase = "insert"
        if self.phase == "insert":
            ok = abs(x-PICKUP_X) <= .015 and speed <= .018
            self.stable = self.stable+1 if ok else 0
            if self.stable < 10:
                return clamp(1.5*(PICKUP_X-x), 0., .22)
            self.phase, self.stable = "lift", 0
        if self.phase == "lift":
            ok = (abs(q-HEIGHTS["high"]) <= .012 and abs(dq) <= .025 and speed <= .018 and
                  clearance >= HEIGHTS["high"]-.045 and abs(longitudinal-(PALLET_X-PICKUP_X)) < .04 and abs(lateral)<.03)
            self.stable = self.stable+1 if ok else 0
            if self.stable >= 15:
                self.phase = "carry"
        return 0.


def run_trial(out, scenario, step, exchange, producer, run_id, controller_sha256, reveal_gap=None,
              blind_strategy=None, timing_offset=None, actor="cart"):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    plan = json.loads(PLAN.read_bytes())
    case = plan["scenarios"][scenario]
    zone = None
    if blind_strategy is not None:
        if blind_strategy not in ("ordinary", "zoned") or scenario not in ("late", "clear") or reveal_gap is not None:
            raise ValueError("Use a declared blind-corner strategy with scenario late or clear and its fixed visibility")
        experiment = json.loads(BLIND_PLAN.read_bytes())
        reveal_gap = experiment["reveal_gap_m"]
        if blind_strategy == "zoned":
            zone = experiment["approach_zone"]
            if not (0 <= zone["start_s_m"] < zone["end_s_m"] < END and 0 < zone["cap_mps"] < .85):
                raise ValueError("Invalid mapped approach zone")
    limit = case["reveal_gap_m"] if reveal_gap is None else reveal_gap
    cart_start = plan["cart"]["start_s"]
    if timing_offset is not None:
        timing = json.loads(TIMING_PLAN.read_bytes())
        if (scenario != "late" or blind_strategy not in timing["strategies"]
                or timing_offset not in timing["offsets_s"] or cart_start != timing["original_start_s"]):
            raise ValueError("Choose a frozen cart timing and approach policy for the moving blind crossing")
        cart_start += timing_offset
    if step not in (.001,.002) or not math.isfinite(limit) or not .01 <= limit <= 3:
        raise ValueError("Unadmitted crossing input")
    out = Path(out)
    if not out.is_dir() or any((out/f).exists() for f in ("trace.csv","world.sdf","mission.json","contacts.json")):
        raise ValueError("Choose a new trial directory")
    body = ACTORS[actor]
    (out/"world.sdf").write_bytes(crossing_world(step, actor).encode())
    contact = ContactRecorder()
    fixture = gz.TestFixture(str((out/"world.sdf").resolve()))
    p = loaded_parameters("high")
    mass, target_q = p["mass_kg"], HEIGHTS["high"]
    log, pickup = CommandLog(exchange), Pickup()
    pending, rows, frames = deque(), [], []
    events = dict.fromkeys(("detect","brake","stop","closest","clear","resume","dock","overrun"))
    min_gap = math.inf
    clear_count = 0
    held = False
    rover = mast = rail = links = error = outcome = None
    applied = (0.,0.,2.,"SETTLE")
    applied_tick = -1
    curvature = force = q_ref = 0.
    stride = round(DT/step)
    cart_spec = plan["cart"]

    def update(info,ecm):
        nonlocal rover, mast, rail, links, error, outcome, min_gap, held, clear_count
        nonlocal applied, applied_tick, curvature, force, q_ref
        if error or outcome:
            return
        try:
            n = int(info.iterations)-1
            t = n*step
            if rover is None:
                rover = Rover(ecm)
                world = gz.World(gz.world_entity(ecm))
                contact.entities=collision_names(ecm,world,out/"world.sdf")
                chassis = gz.Model(world.model_by_name(ecm,"rover"))
                pallet = gz.Model(world.model_by_name(ecm,"pallet"))
                cart = gz.Model(world.model_by_name(ecm,"cross_cart"))
                mast = gz.Joint(chassis.joint_by_name(ecm,"lift"))
                rail = gz.Joint(cart.joint_by_name(ecm,"rail"))
                for joint in (mast,rail):
                    joint.enable_position_check(ecm)
                    joint.enable_velocity_check(ecm)
                links = [rover.base, gz.Link(chassis.link_by_name(ecm,"fork")), gz.Link(pallet.link_by_name(ecm,"load")),
                         *(w for _,_,_,w in rover.wheels), gz.Link(cart.link_by_name(ecm,"cart"))]
            if n == 0 or not mast.position(ecm) or not rail.velocity(ecm):
                if n>2:
                    raise RuntimeError("No lift joint or rail observations")
                return
            q,dq = mast.position(ecm)[0],mast.velocity(ecm)[0]
            rail_ref = min(cart_spec["final_y_m"]-START_Y, cart_spec["reference_velocity_mps"]*max(0,t-cart_start)) if case["move_cart"] else 0.
            rail_force = clamp(650*(rail_ref-rail.position(ecm)[0])-100*rail.velocity(ecm)[0],
                               -cart_spec["force_limit_n"],cart_spec["force_limit_n"])
            rail.set_force(ecm,[rail_force])
            if n % stride == 0:
                tick=len(rows)
                poses=[pose_vector(link,ecm) for link in links]
                frames.append(dict(tick=tick,time_s=t,poses=poses))
                x,y=poses[0][:2]
                px,py=poses[2][:2]
                cart_x,cart_y=poses[-1][:2]
                rot=rover.base.world_pose(ecm).rot()
                yaw=rot.yaw()
                co,si=math.cos(yaw),math.sin(yaw)
                vel=rover.base.world_linear_velocity(ecm)
                speed,forward=math.hypot(vel.x(),vel.y()),co*vel.x()+si*vel.y()
                longitudinal,lateral=co*(px-x)+si*(py-y),-si*(px-x)+co*(py-y)
                clearance=lowest_runner(poses[2])
                s,cross=nearest(x-PICKUP_X,y)
                front,side,gap=crossing_gaps(poses, body)
                nominal=pickup.update(t,x,speed,q,dq,clearance,longitudinal,lateral)
                requested=0.
                carry=pickup.phase=="carry"
                visible=carry and front<=limit and x<=CART_X+1.
                occupied=visible and abs(cart_y)<=cart_spec["approach_band_center_abs_y_m"]
                if occupied:
                    if events["detect"] is None:
                        events["detect"]=t
                    held,clear_count=True,0
                elif held and visible:
                    clear_count+=1
                    if clear_count>=plan["declared_criteria"]["resume_clear_samples"]:
                        held=False
                        events["clear"]=t
                if carry:
                    nominal=min(.85,math.sqrt(max(0.,1.4*(END-s-.14))))
                    tx,ty=point(s+.42)
                    dx,dy=tx+PICKUP_X-x,ty-y
                    requested=clamp(2*(-si*dx+co*dy)/max(.01,dx*dx+dy*dy),-1.6,1.6)
                    if gap<min_gap:
                        min_gap=gap
                        events["closest"]=t
                    if side<=0 and front<plan["declared_criteria"]["protected_front_gap_m"] and x<CART_X and events["overrun"] is None:
                        events["overrun"]=t
                    if held and speed<=.03 and events["stop"] is None:
                        events["stop"]=t
                    if events["clear"] is not None and speed>.05 and events["resume"] is None:
                        events["resume"]=t
                    if clearance < .045 or abs(longitudinal-(PALLET_X-PICKUP_X))>.10 or abs(lateral)>.08:
                        outcome="pallet_displaced"
                    elif timing_offset is None and events["overrun"] is not None and t-events["overrun"]>=.50:
                        outcome="protected_boundary_overrun"
                    elif s>=END:
                        outcome="crossed_dock_line"
                    elif 0<END-s<=.25 and cross<=.25 and speed<=.03 and abs(math.degrees(yaw)-90)<=8:
                        events["dock"],outcome=t,"docked"
                if max(abs(rot.roll()),abs(rot.pitch()))>=math.pi/3:
                    outcome="rollover"
                if t>=35 and not outcome:
                    outcome="timeout"
                upstream_nominal = nominal
                in_zone = bool(zone and carry and zone["start_s_m"] <= s < zone["end_s_m"])
                if in_zone:
                    nominal = min(nominal, zone["cap_mps"])
                # A temporary stopping boundary is supplied as a remaining-distance observation.
                # QNX keeps the nominal request and derives the speed ceiling and finite deceleration.
                left=min(END-s,front-.10) if held else END-s
                log.tick=tick
                issued=speed_command(log,p,speed,nominal,left,s)
                pending.append((n+round(DELAY/step),tick,issued))
                while pending and pending[0][0]<=n:
                    _,applied_tick,applied=pending.popleft()
                target,drive,brake,reason=applied
                prior=force/mass
                accel=clamp((target-forward)/.12,-brake,drive)
                force=mass*accel
                curvature,steer_reason=govern_curvature(log,"adaptive",p,speed,requested,accel,prior)
                if held and events["brake"] is None and reason in ("DOCK","INFEASIBLE") and target<nominal-.005:
                    events["brake"]=t
                rows.append(dict(tick=tick,time_s=t,phase=pickup.phase,x_m=x,y_m=y,s_m=s,yaw_deg=math.degrees(yaw),
                                 roll_deg=math.degrees(rot.roll()),pitch_deg=math.degrees(rot.pitch()),speed_mps=speed,
                                 fork_q_m=q,pallet_bottom_m=clearance,pallet_forward_m=longitudinal,pallet_left_m=lateral,
                                 cart_x_m=cart_x,cart_y_m=cart_y,front_gap_m=front,lateral_gap_m=side,gap_m=gap,
                                 sensor_visible=visible,occupied=occupied,hold=held,clear_samples=clear_count,
                                 stop_distance_input_m=left,nominal_mps=nominal,issued_target_mps=issued[0],issued_reason=issued[3],
                                 applied_tick=applied_tick,target_mps=target,reason=reason,force_n=force,
                                 steer_reason=steer_reason,curvature_1pm=curvature,rail_force_n=rail_force))
                if blind_strategy:
                    rows[-1].update(map_zone_active=in_zone, upstream_nominal_mps=upstream_nominal)
            if pickup.phase in ("lift","carry"):
                q_ref=min(target_q,q_ref+step*.15)
            fraction=clamp((q_ref-.019)/.026,0.,1.)
            mast.set_force(ecm,[clamp((6+33*fraction)*9.80665+8500*(q_ref-q)-550*dq,-750.,750.)])
            rover.apply(ecm,curvature,force,*p["support_half_m"])
        except Exception as exc:
            error=exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server=fixture.server()
    for _ in range(355):
        if not server.run(True,round(.1/step),False):
            raise RuntimeError("Gazebo stopped")
        if error:
            raise error
        if outcome:
            break
    if not rows or not outcome:
        raise RuntimeError("Incomplete physical observation stream")
    contacts=contact.finish(out)
    with (out/"trace.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-crossing-poses/1",run_id=run_id,frame="world",units="m",
                                            link_order=LINKS,pose_components=["x","y","z","qx","qy","qz","qw"],
                                            sample_step_s=DT,frames=frames))
    compressed_json(out/"commands.json.gz",dict(schema="loadwise-takeover-commands/1",run_id=run_id,records=log.records))
    carrying=[r for r in rows if r["phase"]=="carry"]
    source_files=("sim/crossing_world.py","gazebo_bridge/crossing_trial.py","sim/forklift_world.py",
                  "gazebo_bridge/forklift_trial.py","gazebo_bridge/crossing_contacts.py","sim/run_route.py","gazebo_bridge/mission.py",
                  "results/crossing/plan.json","include/guardianlab/route_control.hpp","src/route_governor.cpp")
    checks=dict(docked=outcome=="docked", load_retained=bool(carrying) and min(r["pallet_bottom_m"] for r in carrying)>=.405 and
                all(abs(r["pallet_left_m"])<=.08 and abs(r["pallet_forward_m"]-(PALLET_X-PICKUP_X))<=.10 for r in carrying),
                protected_margin_respected=events["overrun"] is None)
    if timing_offset is not None:
        contact_names = contacts["entities"]
        def is_vehicle_contact(event):
            names = [contact_names.get(str(event[k]["id"]), event[k]["name"]) for k in ("collision1","collision2")]
            return any(name.startswith("cross_cart::") for name in names) and any(
                name.startswith(("rover::","pallet::")) for name in names)
        checks["no_cart_contact"] = not any(is_vehicle_contact(event) for event in contacts["contacts"])
    elif case["move_cart"]:
        checks["stopped_and_rearmed"]=all(events[k] is not None for k in ("detect","brake","stop","clear","resume"))
    result=dict(schema="loadwise-crossing-mission/1",scenario=scenario,profile="high",run_id=run_id,producer=producer,
                step_s=step,control_step_s=DT,clock="Gazebo simulation seconds since initial release",
                drive_command_delay_s=DELAY,reveal_gap_m=limit,engine="Gazebo Sim 8 / DART",policy="adaptive",events=events,
                phase_transitions=[{"phase":r["phase"],"time_s":r["time_s"]} for i,r in enumerate(rows) if not i or r["phase"]!=rows[i-1]["phase"]],
                outcome=outcome,terminal=rows[-1],samples=len(rows),commands=len(log.records),checks=checks,
                passed=all(checks.values()),contacts=contacts,min_projected_gap_m=min_gap,
                min_carry_pallet_clearance_m=min((r["pallet_bottom_m"] for r in carrying),default=None),
                loaded_parameters=p,controller_sha256=controller_sha256,source_revision=subprocess.check_output(
                    ["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),source_sha256_lf={name:source_sha256(ROOT/name) for name in source_files},
                artifact_sha256={name:digest(out/name) for name in ("world.sdf","trace.csv","commands.json.gz","poses.json.gz","contacts.json")})
    if blind_strategy:
        result.update(blind_strategy=blind_strategy, approach_zone=zone, blind_plan_sha256=digest(BLIND_PLAN))
    if actor == "shuttle":
        plan_path = ROOT/"results/shuttle-crossing/plan.json"
        result.update(crossing_actor=actor, actor_mass_kg=body[1], actor_dimensions_m=body[2], actor_com_m=body[3],
                      experiment_plan_sha256=digest(plan_path),
                      source_dirty=bool(subprocess.check_output(["git","status","--porcelain","--untracked-files=normal"],cwd=ROOT)))
    if timing_offset is not None:
        result.update(timing_offset_s=timing_offset, cart_start_s=cart_start, timing_plan_sha256=digest(TIMING_PLAN))
    write_json(out/"mission.json",result)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario",choices=CASES,required=True)
    parser.add_argument("--actor",choices=ACTORS,default="cart")
    parser.add_argument("--step",type=float,choices=(.001,.002),default=.002)
    parser.add_argument("--reveal-gap",type=float)
    parser.add_argument("--blind-corner",choices=("ordinary","zoned"))
    parser.add_argument("--cart-offset", type=float, help="Use a predeclared cart start offset in simulated seconds")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--binary",type=Path,default=BINARY)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with subprocess.Popen([str(args.binary.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1) as proc:
        def exchange(line):
            proc.stdin.write(line+"\n")
            proc.stdin.flush()
            return proc.stdout.readline()
        result=run_trial(args.out,args.scenario,args.step,exchange,"host-cpp-lockstep","cross-"+secrets.token_hex(8),
                         digest(args.binary),args.reveal_gap,args.blind_corner,args.cart_offset,args.actor)
        proc.stdin.close()
    if proc.returncode:
        sys.exit(proc.returncode)
    print(json.dumps(dict(outcome=result["outcome"], events=result["events"], checks=result["checks"],
                          contact_packets=result["contacts"]["message_count"]),indent=2))
