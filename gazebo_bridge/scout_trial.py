"""Run the caster-supported factory scout beneath a loaded, parked mother rover."""
import argparse
from collections import deque
import csv
import json
import math
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.crossing_trial import collision_names
from gazebo_bridge.forklift_trial import clamp, compressed_json, digest, gz, pose_vector, write_json
from gazebo_bridge.leveling_trial import joint_handle
from scripts.provenance import source_sha256
from sim.scout_world import LINKS, PLAN, make_world


def run(case, step, out):
    plan = json.loads(PLAN.read_bytes())
    g, cfg, a, chosen = plan["geometry"], plan["control"], plan["acceptance"], plan["cases"][case]
    dt = cfg["control_period_s"]
    stride = round(dt/step)
    out.mkdir(parents=True, exist_ok=False)
    world = out/"world.sdf"
    world.write_bytes(make_world(case, step))
    run_id = "scout-"+secrets.token_hex(8)
    # Keep the local, published Gazebo contact topic private to this particular fixture.
    os.environ["GZ_PARTITION"] = run_id
    contact = ContactRecorder()
    fixture = gz.TestFixture(str(world.resolve()))
    links, motors, effort = {}, {}, {"left": 0., "right": 0.}
    rows, frames = [], []
    events = dict.fromkeys(("release_s","exit_cradle_s","enter_station_s","leave_station_s",
                            "return_cradle_s","docked_s","refused_s","first_wall_contact_s"))
    origin = None
    min_gap = None
    max_mother = max_tilt = 0.
    phase = "settle"
    outcome = error = None
    hold = 0
    stall = deque(maxlen=round(cfg["stall_watch_s"]/dt)+1)

    def update(info, ecm):
        nonlocal phase,outcome,error,hold,origin,min_gap,max_mother,max_tilt
        if outcome or error:
            return
        try:
            n = int(info.iterations)-1
            t = n*step
            if not links:
                scene = gz.World(gz.world_entity(ecm))
                scout = gz.Model(scene.model_by_name(ecm,"scout"))
                mother = gz.Model(scene.model_by_name(ecm,"rover"))
                links["mother"] = gz.Link(mother.link_by_name(ecm,"base"))
                for key,name in zip(LINKS[1:], ("body","wheel_l","wheel_r","caster")):
                    links[key] = gz.Link(scout.link_by_name(ecm,name))
                links["scout"].enable_velocity_checks(ecm)
                for key,side in (("left","l"),("right","r")):
                    motors[key] = joint_handle(scout,"spin_wheel_"+side,ecm)
                contact.entities = collision_names(ecm,scene,world)
            if not motors["left"].velocity(ecm):
                if n>2:
                    raise RuntimeError("Missing scout wheel velocity")
                return
            bp = links["scout"].world_pose(ecm)
            mp = links["mother"].world_pose(ecm)
            x,y,z = bp.pos().x(),bp.pos().y(),bp.pos().z()
            mx,my = mp.pos().x(),mp.pos().y()
            if origin is None:
                origin = (mx,my)
            max_mother = max(max_mother,math.hypot(mx-origin[0],my-origin[1]))
            yaw,roll,pitch = bp.rot().yaw(),math.degrees(bp.rot().roll()),math.degrees(bp.rot().pitch())
            max_tilt = max(max_tilt,abs(roll),abs(pitch))
            c,s = abs(math.cos(yaw)),abs(math.sin(yaw))
            hx,hy = g["scout_body_size_m"][0]/2,g["scout_width_m"]/2
            if x+hx*c+hy*s>=g["wall_from_x_m"] and x-hx*c-hy*s<=g["wall_to_x_m"]:
                gap = chosen["opening_m"]/2-abs(y)-hx*s-hy*c
                min_gap = gap if min_gap is None else min(min_gap,gap)
            if n%stride==0:
                v = links["scout"].world_linear_velocity(ecm)
                speed = math.hypot(v.x(),v.y())
                if phase=="settle" and t>=cfg["release_s"]:
                    if chosen["fit_check"] and chosen["opening_m"]<g["scout_width_m"]+2*cfg["fit_reserve_per_side_m"]:
                        phase="refused";events["refused_s"]=t
                    else:
                        phase="outbound";events["release_s"]=t
                if phase=="outbound" and x-hx>0.32 and events["exit_cradle_s"] is None:
                    events["exit_cradle_s"]=t
                if phase=="return" and abs(x)+hx<=.32 and abs(y)+hy<=.20 and events["return_cradle_s"] is None:
                    events["return_cradle_s"]=t
                target = cfg["inspection_x_m"] if phase=="outbound" else cfg["dock_x_m"]
                desired = clamp(cfg["position_gain_per_s"]*(target-x),-cfg["max_speed_mps"],cfg["max_speed_mps"]) if phase in ("outbound","return") else 0.
                omega = {key:motor.velocity(ecm)[0] for key,motor in motors.items()}
                if phase in ("outbound","return"):
                    sign = 1 if phase=="outbound" else -1
                    heading = clamp(-sign*cfg["lateral_gain_rad_per_m"]*y,-.30,.30)
                    turn = clamp(cfg["heading_gain_per_s"]*math.remainder(heading-yaw,2*math.pi),
                                 -cfg["yaw_rate_limit_radps"],cfg["yaw_rate_limit_radps"])
                    for key,side in (("left",-1),("right",1)):
                        request = (desired+side*g["wheel_half_track_m"]*turn)/g["wheel_radius_m"]
                        limit=cfg["wheel_torque_limit_nm"]
                        effort[key] = clamp(cfg["wheel_speed_gain_nms"]*(request-omega[key]),-limit,limit)
                else:
                    effort.update(left=0.,right=0.)
                alignment=(abs(y)<=a["station_or_dock_y_tol_m"] and abs(math.degrees(yaw))<=a["station_or_dock_yaw_tol_deg"]
                           and speed<=a["station_or_dock_speed_mps"])
                origin_phase=phase
                if phase=="outbound":
                    inside=alignment and abs(target-x)<=a["station_x_tol_m"]
                    hold=hold+1 if inside else 0
                    if hold>=math.ceil(a["station_dwell_s"]/dt)+1:
                        events["enter_station_s"]=t-(hold-1)*dt
                        events["leave_station_s"]=t
                        phase="return";hold=0;stall.clear()
                elif phase=="return":
                    inside=alignment and abs(target-x)<=a["dock_x_tol_m"]
                    hold=hold+1 if inside else 0
                    if hold>=math.ceil(a["dock_dwell_s"]/dt)+1:
                        outcome="docked";events["docked_s"]=t
                elif phase=="refused" and t>=events["refused_s"]+cfg["refusal_watch_s"]:
                    outcome="fit_refused"
                if phase=="outbound" and abs(desired)>.12:
                    stall.append(x)
                    if len(stall)==stall.maxlen and max(stall)-min(stall)<.008 and speed<.015:
                        outcome="stalled"
                if t>=cfg["horizon_s"] and not outcome:
                    outcome="timeout"
                rows.append(dict(time_s=t,phase=origin_phase,scout_x_m=x,scout_y_m=y,scout_z_m=z,scout_yaw_rad=yaw,
                    scout_roll_deg=roll,scout_pitch_deg=pitch,speed_mps=speed,mother_x_m=mx,mother_y_m=my,
                    mother_yaw_rad=mp.rot().yaw(),desired_mps=desired,left_torque_nm=effort["left"],
                    right_torque_nm=effort["right"],left_omega_radps=omega["left"],right_omega_radps=omega["right"]))
                frames.append(dict(time_s=t,poses=[pose_vector(links[k],ecm) for k in LINKS]))
            for key,motor in motors.items():
                motor.set_force(ecm,[effort[key]])
        except Exception as exc:
            error=exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server=fixture.server()
    for _ in range(round(cfg["horizon_s"]/.1)+2):
        if not server.run(True,round(.1/step),False):
            raise RuntimeError("Gazebo fixture failed")
        if error:raise error
        if outcome:break
    if not outcome or not frames:raise RuntimeError("No terminal record")
    contacts=contact.finish(out)
    named=[]
    for packet in contacts["contacts"]:
        pair=sorted(contacts["entities"].get(str(packet[k]["id"]),packet[k]["name"]) for k in ("collision1","collision2"))
        if any(k.startswith("scout::") for k in pair) and any(k.startswith(("north_wall::","south_wall::","rover::")) for k in pair):
            named.append(dict(time_s=packet["sim_s"],pair=pair))
    wall=[row for row in named if any(n.startswith(("north_wall::","south_wall::")) for n in row["pair"])]
    if wall:events["first_wall_contact_s"]=min(q["time_s"] for q in wall)
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");writer.writeheader();writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-scout-poses/1",run_id=run_id,frame="world",
        pose_components=["x","y","z","qx","qy","qz","qw"],link_order=LINKS,frames=frames))
    passed=(not named and max_mother<=a["max_mother_translation_m"] and max_tilt<=a["max_scout_roll_pitch_deg"]
            and (outcome=="docked" and min_gap is not None and min_gap>=a["min_clear_corridor_gap_m"] or
                 outcome=="fit_refused" and max(math.hypot(r["scout_x_m"],r["scout_y_m"]) for r in rows)<=a["max_refusal_travel_m"]))
    artifacts=("trace.csv","world.sdf","poses.json.gz","contacts.json","contact-packets.json.gz")
    sources=("sim/scout_world.py","sim/gazebo_world.py","sim/parameters.py","sim/profiles.json","gazebo_bridge/scout_trial.py",
             "gazebo_bridge/crossing_contacts.py","gazebo_bridge/crossing_trial.py","gazebo_bridge/leveling_trial.py",
             "gazebo_bridge/forklift_trial.py","gazebo_bridge/mission.py","gazebo_bridge/takeover_trial.py")
    rec=dict(schema="loadwise-scout-mission/1",run_id=run_id,engine="Gazebo Sim 8 / DART",producer="Windows host Python",
        python=platform.python_version(),case=case,step_s=step,outcome=outcome,passed=passed,events=events,samples=len(rows),
        min_corridor_gap_m=min_gap,peak_mother_translation_m=max_mother,peak_scout_tilt_deg=max_tilt,
        named_contacts=len(named),contact_pairs=sorted(set(" | ".join(e["pair"]) for e in named)),terminal=rows[-1],
        plan_sha256=digest(PLAN),artifact_sha256={f:digest(out/f) for f in artifacts},
        source_sha256_lf={f:source_sha256(ROOT/f) for f in sources},
        source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip())
    write_json(out/"mission.json",rec)
    return rec


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("clear","refusal","forced"),required=True)
    cli.add_argument("--step",choices=(.002,.001),type=float,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    report=run(args.case,args.step,args.out)
    print(json.dumps({k:report[k] for k in ("case","step_s","outcome","passed","events","min_corridor_gap_m","contact_pairs")}))
