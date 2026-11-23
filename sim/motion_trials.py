"""Gazebo DART force-driven tests. Run inside the Gazebo Pixi environment."""
import argparse
import csv
import hashlib
import json
import math
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

import gz.math7  # Registers pose/vector return types from the installed Gazebo bindings.
import gz.sim8 as gz
from gazebo_world import world_sdf
from parameters import HERE, PROFILES, SPEC

TAGS = ("fl","fr","rl","rr")
CASES = {"gentle": (0.9,1/1.6), "fast": (2.8,1/1.6), "brake": (2.0,0.)}
COLS = ("time_s","x_m","y_m","yaw_rad","speed_mps","yaw_rate_radps","curvature_inv_m",
        "roll_deg","pitch_deg","max_wheel_gap_m","max_contact_slip_mps","airborne_wheels",
        "course_curvature_inv_m","tangent_accel_mps2","normal_accel_mps2","steer_error_rad")


def trial(name, dt, case, output, damping):
    # Each fixture gets an independent physics process through the outer runner.
    speed, k = CASES[case]
    r, hx, hy = (SPEC[s] for s in ("wheel_radius_m","contact_half_length_m","contact_half_width_m"))
    joints, wheels, chassis, rows = {}, {}, [], []
    velocity_samples = []
    with tempfile.TemporaryDirectory() as folder:
        sdf = Path(folder)/"world.sdf"
        sdf.write_text(world_sdf(name, dt))
        fixture = gz.TestFixture(str(sdf))
        def pre(info, ecm):
            t = info.iterations*dt
            if not chassis:
                world = gz.World(gz.world_entity(ecm))
                model = gz.Model(world.model_by_name(ecm,"rover"))
                chassis.append(gz.Link(model.link_by_name(ecm,"base")))
                chassis[0].enable_velocity_checks(ecm)
                for tag in TAGS:
                    steer = gz.Joint(model.joint_by_name(ecm,"steer_"+tag))
                    spin = gz.Joint(model.joint_by_name(ecm,"spin_"+tag))
                    steer.enable_position_check(ecm)
                    steer.enable_velocity_check(ecm)
                    spin.enable_velocity_check(ecm)
                    joints[tag] = steer, spin
                    wheels[tag] = gz.Link(model.link_by_name(ecm,"wheel_"+tag))
                    wheels[tag].enable_velocity_checks(ecm)
            velocity = speed if 0.7<=t<3.8 else 0.
            for tag, (steer,spin) in joints.items():
                x = hx if tag[0]=="f" else -hx
                y = hy if tag[1]=="l" else -hy
                angle = math.atan2(k*x,1-k*y)
                ratio = math.hypot(1-k*y,k*x)
                q = steer.position(ecm) or [0.]
                dq = steer.velocity(ecm) or [0.]
                omega = spin.velocity(ecm) or [0.]
                steer.set_force(ecm,[max(-2.,min(2.,10.*(angle-q[0])-damping*dq[0]))])
                drive_cap = SPEC["drive_force_n"]*r/4
                brake_cap = SPEC["brake_force_n"]*r/4
                desired = velocity*ratio/r
                spin.set_force(ecm,[max(-brake_cap,min(drive_cap,0.8*(desired-omega[0])))])
        def post(info, ecm):
            if info.iterations % round(0.02/dt):
                return
            base=chassis[0]
            pose=base.world_pose(ecm)
            vel=base.world_linear_velocity(ecm)
            omega=base.world_angular_velocity(ecm)
            if vel is None:
                return
            gaps, slip=[],[]
            for wheel in wheels.values():
                gap=wheel.world_pose(ecm).pos().z()-r
                gaps.append(gap)
                if gap<0.002:
                    v=wheel.world_linear_velocity(ecm)
                    w=wheel.world_angular_velocity(ecm)
                    slip.append(math.hypot(v.x()-r*w.y(), v.y()+r*w.x()))
            u=math.hypot(vel.x(),vel.y())
            rot=pose.rot()
            course_k = tangential = normal = None
            if velocity_samples and u>0.2:
                last_x,last_y = velocity_samples[-1]
                ax,ay=(vel.x()-last_x)/0.02,(vel.y()-last_y)/0.02
                normal=(vel.x()*ay-vel.y()*ax)/u
                tangential=(vel.x()*ax+vel.y()*ay)/u
                course_k=normal/(u*u)
            velocity_samples.append((vel.x(),vel.y()))
            angle_error = max(abs(joints[tag][0].position(ecm)[0]-math.atan2(k*(hx if tag[0]=="f" else -hx),
                                  1-k*(hy if tag[1]=="l" else -hy))) for tag in TAGS)
            rows.append((round(info.iterations*dt,6),pose.pos().x(),pose.pos().y(),rot.yaw(),u,omega.z(),
                         omega.z()/u if u>0.2 else None,math.degrees(rot.roll()),math.degrees(rot.pitch()),
                         max(gaps),max(slip,default=None),sum(gap>0.002 for gap in gaps),course_k,tangential,normal,angle_error))
        fixture.on_pre_update(pre)
        fixture.on_post_update(post)
        fixture.finalize()
        if not fixture.server().run(True,round(5.6/dt),False) or len(rows)<100:
            raise RuntimeError("Missing Gazebo dynamics samples")
    stem = f"{name}_{case}_{dt:g}"
    with (output/(stem+".csv")).open("w",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(COLS)
        writer.writerows(rows)
    moving = [row for row in rows if 2.8<=row[0]<=3.6 and row[12] is not None]
    at_brake = next(row for row in rows if row[0]>=3.8)
    # Record center travel along the sampled XY trajectory from brake onset to end.
    braking = [row for row in rows if row[0]>=3.8]
    stopping_distance=sum(math.hypot(a[1]-b[1],a[2]-b[2]) for a,b in zip(braking,braking[1:]))
    roll=max(abs(row[7]) for row in rows)
    pitch=max(abs(row[8]) for row in rows)
    result=dict(profile=name,scenario=case,dt_s=dt,trace=stem+".csv",post_settle_sample_s=0.02,
                target_speed_mps=speed,target_curvature_inv_m=k,peak_speed_mps=max(row[4] for row in rows),
                steer_damping_nm_s_per_rad=damping,
                actual_mean_curvature_inv_m=statistics.fmean(row[12] for row in moving) if moving else None,
                mean_steer_error_rad=statistics.fmean(row[15] for row in moving) if moving else None,
                actual_mean_speed_mps=statistics.fmean(row[4] for row in moving) if moving else None,
                max_roll_deg=roll,max_pitch_deg=pitch,rollover=bool(max(roll,pitch)>=60),
                post_settle_wheel_gap_m=max(row[9] for row in rows if row[0]>=0.7),
                max_contact_slip_mps=max(row[10] for row in rows if row[0]>=0.7 and row[10] is not None),
                contact_loss=any(row[11]>0 for row in rows if row[0]>=0.7),
                brake_entry_mps=at_brake[4],final_speed_mps=rows[-1][4],brake_path_length_m=stopping_distance)
    (output/(stem+".json")).write_text(json.dumps(result,indent=2)+"\n")
    print(name,case,dt,"peak speed",round(result["peak_speed_mps"],2),"roll",round(roll,2),
          "gap",round(result["post_settle_wheel_gap_m"],3),"final speed",round(rows[-1][4],3),flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--single",nargs=3,metavar=("PROFILE","DT","CASE"))
    ap.add_argument("--steer-damping",type=float,default=0.09)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if args.single:
        name,dt,case=args.single
        trial(name,float(dt),case,args.out,args.steer_damping)
        return
    if any(args.out.iterdir()):
        ap.error("Choose a new output directory to preserve previous runs")
    trials=[]
    for name in PROFILES:
        for case in CASES:
            for dt in (0.002,0.001):
                subprocess.run([sys.executable,__file__,"--out",str(args.out),"--single",name,str(dt),case,
                                "--steer-damping",str(args.steer_damping)],check=True)
                trials.append(json.loads((args.out/f"{name}_{case}_{dt:g}.json").read_text()))
    sources={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in
             (Path(__file__),HERE/"gazebo_world.py",HERE/"profiles.json",HERE/"parameters.py")}
    (args.out/"motion.json").write_text(json.dumps(dict(trials=trials,clock="Gazebo simulation seconds",
        gazebo_module=gz.__name__,
        source_sha256=sources),indent=2)+"\n")


if __name__=="__main__":
    main()

