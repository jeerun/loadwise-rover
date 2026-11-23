"""Drive a free four-wheel physical suspension vehicle down a fixed 7% road."""
import argparse
from collections import deque
import csv
import json
import math
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.forklift_trial import clamp, compressed_json, digest, gz, pose_vector, write_json
from gazebo_bridge.leveling_trial import joint_handle
from scripts.provenance import source_sha256
from sim.leveling_drive import PLAN, BENCH_PLAN, WHEELS, mobile_sdf
from sim.leveling_suspension import AXLES
from sim.terrain_world import read_solids, tire_gap


APPROACH_PLAN=ROOT/"results/leveling-drive-approach/plan.json"


def nominal_request(t,left,route,drive,approach):
    if t<route["settle_s"]:
        return 0.
    if approach=="distance":
        terminal=max(0.,left)/(4*drive["speed_time_constant_s"])
    else:
        terminal=math.sqrt(max(0.,1.0*left))
    return min(route["nominal_mps"],terminal)


def run(out,mode,step,approach="original",axle_reference=None,reference_producer=None,*,
        world_factory=mobile_sdf,terrain_metadata=None,terrain_sources=()):
    if axle_reference is not None and (mode!="active" or not reference_producer):
        raise ValueError("The external axle reference requires active mode and a producer label")
    plan=json.loads(PLAN.read_bytes())
    cfg=json.loads(BENCH_PLAN.read_bytes())["inputs"]
    route=plan["route"]
    drive=plan["common_drive"]
    accept=plan["acceptance"]
    dt=route["control_period_s"]
    stride=round(dt/step)
    source=world_factory(mode,step)
    surfaces=read_solids(source)
    out.mkdir(parents=True,exist_ok=False)
    world=out/"world.sdf"
    world.write_bytes(source)
    fixture=gz.TestFixture(str(world.resolve()))
    springs,spins,links={},{},{}
    names=["deck","front_axle","rear_axle",*("wheel_"+k for k in WHEELS)]
    delay=deque([0.] * round(cfg["control_delay_s"]/dt))
    reference=applied=0.
    efforts={k:0. for k in WHEELS}
    rows,frames=[],[]
    error=None
    outcome=None
    count=0
    mass=cfg["deck_mass_kg"]+cfg["rigid_cargo_mass_kg"]+2*cfg["axle_mass_kg"]+4*drive["wheel_mass_kg"]
    sprung=(cfg["deck_mass_kg"]+cfg["rigid_cargo_mass_kg"])*cfg["gravity_mps2"]/2

    def update(info,ecm):
        nonlocal reference,applied,error,count,outcome
        if error or outcome:
            return
        try:
            n=int(info.iterations)-1
            t=n*step
            if not links:
                scene=gz.World(gz.world_entity(ecm))
                model=gz.Model(scene.model_by_name(ecm,"rover"))
                for name in names:
                    links[name]=gz.Link(model.link_by_name(ecm,name))
                links["deck"].enable_velocity_checks(ecm)
                for k in WHEELS:
                    spins[k]=joint_handle(model,"spin_"+k,ecm)
                if mode=="active":
                    for tag in AXLES:
                        springs[tag]=joint_handle(model,tag+"_strut",ecm)
            if not spins["fl"].velocity(ecm):
                if n>2:
                    raise RuntimeError("Gazebo wheel sensor initialization failed")
                return
            sample=n%stride==0
            if sample:
                poses=[pose_vector(links[name],ecm) for name in names]
                x,y,z=poses[0][:3]
                att=links["deck"].world_pose(ecm).rot()
                vel=links["deck"].world_linear_velocity(ecm)
                omega=links["deck"].world_angular_velocity(ecm)
                vx=vel.x()*math.cos(att.yaw())+vel.y()*math.sin(att.yaw())
                speed=math.sqrt(vel.x()**2+vel.y()**2+vel.z()**2)
                road_angle=math.atan2(poses[1][2]-poses[2][2],poses[1][0]-poses[2][0])
                if mode=="active":
                    slew=cfg["strut_reference_rate_mps"]*dt
                    if axle_reference is None:
                        target=clamp((poses[2][2]-poses[1][2])/2,-cfg["strut_limit_m"],cfg["strut_limit_m"])
                        reference+=clamp(target-reference,-slew,slew)
                    else:
                        value=axle_reference(len(rows)+1,poses[1][2],poses[2][2])
                        if not math.isfinite(value) or abs(value)>cfg["strut_limit_m"]+1e-12 or abs(value-reference)>slew+1e-12:
                            raise ValueError("External axle reference exceeded the declared finite bounds")
                        reference=value
                    delay.append(reference)
                    applied=delay.popleft()
                left=route["dock_target_x_m"]-x
                nominal=nominal_request(t,left,route,drive,approach)
                desired=clamp((nominal-vx)/drive["speed_time_constant_s"],-drive["brake_limit_mps2"],drive["positive_accel_limit_mps2"])
                torque=mass*(desired+cfg["gravity_mps2"]*math.sin(road_angle))*cfg["tire_radius_m"]/4
                yaw_correction=clamp(-.95*att.yaw()-.32*omega.z()-.35*y,-.25,.25)
                limit=drive["wheel_torque_limit_nm"]
                row=dict(time_s=t,deck_x_m=x,deck_y_m=y,deck_z_m=z,deck_pitch_deg=math.degrees(att.pitch()),
                         deck_roll_deg=math.degrees(att.roll()),deck_yaw_deg=math.degrees(att.yaw()),speed_mps=speed,
                         forward_mps=vx,target_mps=nominal,front_reference_m=reference,rear_reference_m=-reference)
                for i,k in enumerate(WHEELS):
                    efforts[k]=clamp(torque+yaw_correction*(1 if k.endswith("r") else -1),-limit,limit)
                    row[k+"_torque_nm"]=efforts[k]
                    row[k+"_omega_radps"]=spins[k].velocity(ecm)[0]
                    row[k+"_gap_m"]=tire_gap(poses[i+3][:3],surfaces,cfg["tire_radius_m"])
                dock=(abs(left)<=route["dock_tolerance_x_m"] and abs(y)<=route["dock_tolerance_y_m"] and
                      abs(row["deck_yaw_deg"])<=accept["dock_max_yaw_deg"] and speed<=accept["dock_max_speed_mps"])
                count=count+1 if dock else 0
                if count>=round(accept["dock_dwell_s"]/dt):
                    outcome="docked"
                elif abs(att.roll())>=math.pi/3 or abs(att.pitch())>=math.pi/3:
                    outcome="overturned"
                elif t>=route["horizon_s"]:
                    outcome="timeout"
            for k in WHEELS:
                spins[k].set_force(ecm,[efforts[k]])
            for i,tag in enumerate(AXLES):
                q=v=force=0.
                target=applied*(1 if i==0 else -1)
                if mode=="active":
                    j=springs[tag]
                    q,v=j.position(ecm)[0],j.velocity(ecm)[0]
                    force=clamp(sprung+cfg["strut_kp_npm"]*(target-q)-cfg["strut_kd_ns_per_m"]*v,
                                -cfg["strut_force_limit_n"],cfg["strut_force_limit_n"])
                    j.set_force(ecm,[force])
                if sample:
                    _,_,_,qx,qy,qz,qw=poses[0]
                    up=(2*(qx*qz+qw*qy),2*(qy*qz-qw*qx),1-2*(qx*qx+qy*qy))
                    separation=sum((a-b)*u for a,b,u in zip(poses[0][:3],poses[i+1][:3],up))
                    row[tag+"_q_m"]=separation-cfg["neutral_axle_to_deck_m"]
                    row[tag+"_joint_q_m"]=q
                    row[tag+"_target_m"]=target
                    row[tag+"_force_n"]=force
            if sample:
                rows.append(row)
                frames.append(dict(time_s=t,poses=poses))
        except Exception as exc:
            error=exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server=fixture.server()
    for _ in range(round(route["horizon_s"]/.1)+1):
        if not server.run(True,round(.1/step),False):
            raise RuntimeError("Gazebo server stopped")
        if error:
            raise error
        if outcome:
            break
    if not outcome:
        raise RuntimeError("Missing terminal record")
    run_id="rolling-"+secrets.token_hex(8)
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-leveling-drive-poses/1",run_id=run_id,frame="world",units="m",
                    link_order=names,pose_components=["x","y","z","qx","qy","qz","qw"],sample_step_s=dt,frames=frames))
    files=["sim/leveling_drive.py","sim/leveling_suspension.py","gazebo_bridge/leveling_drive.py","gazebo_bridge/leveling_trial.py",
           "sim/terrain_world.py","sim/gazebo_world.py","sim/forklift_world.py","gazebo_bridge/forklift_trial.py",*terrain_sources]
    write_json(out/"mission.json",dict(schema="loadwise-leveling-drive-mission/1",run_id=run_id,mode=mode,step_s=step,
               samples=len(rows),outcome=outcome,terminal=rows[-1],approach=approach,
               approach_plan_sha256=digest(APPROACH_PLAN) if approach=="distance" else None,
               engine="Gazebo Sim 8 / DART",producer="Windows host physics; "+reference_producer+" axle reference" if axle_reference is not None else "Windows host physics and control",
               clock="Gazebo simulation seconds",python=platform.python_version(),host=platform.platform(),plan_sha256=digest(PLAN),
               mechanism_plan_sha256=digest(BENCH_PLAN),source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
               source_sha256_lf={s:source_sha256(ROOT/s) for s in files},
               artifact_sha256={n:digest(out/n) for n in ("world.sdf","trace.csv","poses.json.gz")}, **(terrain_metadata or {})))
    last=rows[-1]
    print(f"{mode} {step:g} s: {outcome}, {last['time_s']:.2f}s, x={last['deck_x_m']:.5f}m, y={last['deck_y_m']:.5f}m",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("locked","active"),required=True)
    parser.add_argument("--approach",choices=("original","distance"),default="original")
    parser.add_argument("--step",type=float,choices=(.001,.002),required=True)
    parser.add_argument("--out",type=Path,required=True)
    opts=parser.parse_args()
    run(opts.out,opts.mode,opts.step,opts.approach)
