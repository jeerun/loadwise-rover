"""Measure neutral inertials, passive rest, signed steering and finite braking on the v2 plant."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import statistics
import subprocess
import sys

os.environ.setdefault("GZ_IP","127.0.0.1")
os.environ.setdefault("GZ_PARTITION","endurance-gate-"+secrets.token_hex(6))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
from gz import sim8 as gz
from gazebo_bridge.endurance_plant import EnduranceRover
from gazebo_bridge.pose_capture import LINK_ORDER
from sim.endurance import MODEL_ID, SPEC, model_sha256, parameters
from sim.gazebo_world import world_sdf


def xyz(v):
    return np.array([v.x(),v.y(),v.z()])


def inertials(ecm, profile):
    world = gz.World(gz.world_entity(ecm))
    model = gz.Model(world.model_by_name(ecm,"rover"))
    data = []
    datum = xyz(gz.Link(model.link_by_name(ecm,"base")).world_pose(ecm).pos())
    for name in LINK_ORDER:
        link = gz.Link(model.link_by_name(ecm,name))
        inertia = link.world_inertial(ecm)
        matrix = link.world_inertia_matrix(ecm)
        data.append((float(inertia.mass_matrix().mass()),xyz(link.world_inertial_pose(ecm).pos())-datum,
                     np.array([[matrix(i,j) for j in range(3)] for i in range(3)])))
    mass = sum(m for m,_,_ in data)
    com = sum(m*c for m,c,_ in data) / mass
    tensor = sum(t + m*(np.eye(3)*np.dot(c-com,c-com)-np.outer(c-com,c-com)) for m,c,t in data)
    p = parameters(profile)
    error = max(abs(mass-p["mass_kg"]), float(np.max(abs(com-p["com_m"]))),
                float(np.max(abs(tensor-p["inertia_kg_m2"]))))
    if error > 1e-6:
        raise ValueError(f"Instantiated Gazebo inertials differ from declared profile by {error}")
    return dict(mass_kg=mass,com_m=com.tolist(),inertia_kg_m2=tensor.tolist(),max_abs_error=error,
                body_count=len(data))


def trial(out, profile, sign, dt):
    stem = f"{profile}-{'left' if sign>0 else 'right'}-{round(dt*1e6)}us"
    sdf = out/(stem+".sdf")
    sdf.write_text(world_sdf(profile,dt,model_id=MODEL_ID),encoding="utf8",newline="\n")
    fixture = gz.TestFixture(str(sdf.resolve()))
    rover = None
    rows = []
    observed = error = None
    force = curvature = 0.
    stride = round(.02/dt)

    def update(info,ecm):
        nonlocal rover, observed, force, curvature, error
        if error:
            return
        try:
            if rover is None:
                rover = EnduranceRover(ecm)
                observed = inertials(ecm,profile)
            t = (info.iterations-1)*dt
            if (info.iterations-1)%stride == 0 and t > 0:
                pose = rover.base.world_pose(ecm)
                q,v = pose.rot(),rover.base.world_linear_velocity(ecm)
                forward = q.rotate_vector_reverse(v).x()
                if t < .70:
                    phase,force,curvature = "REST",0.,0.
                elif t < 1.70:
                    phase,force,curvature = "ACCEL",max(-80.,min(80.,(1.10-forward)*220)),0.
                elif t < 3.40:
                    phase,force,curvature = "TURN",max(-80.,min(80.,(1.10-forward)*220)),sign*.68
                else:
                    phase,force,curvature = "BRAKE",max(-105.,min(105.,-forward*300)),0.
                wheel = rover.wheel_observations(ecm)
                rows.append(dict(t_s=t,phase=phase,forward_mps=forward,x_m=pose.pos().x(),y_m=pose.pos().y(),
                    yaw_rad=q.yaw(),roll_rad=q.roll(),pitch_rad=q.pitch(),force_n=force,curvature_1pm=curvature,
                    vz_mps=v.z(),**{"gap_"+s["wheel"]+"_m":s["gap_m"] for s in wheel},
                    **{"steer_"+s["wheel"]+"_rad":s["steer_rad"] for s in wheel}))
            rover.apply(ecm,curvature,force)
        except Exception as ex:
            error=ex

    fixture.on_pre_update(update)
    fixture.finalize()
    if not fixture.server().run(True,round(5./dt),False):
        raise RuntimeError("Gazebo stopped")
    if error:
        raise error
    with (out/(stem+".csv")).open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    rest=[r for r in rows if .5<=r["t_s"]<.7]
    accel=[r for r in rows if 1.55<=r["t_s"]<1.7]
    turn=[r for r in rows if 2.8<=r["t_s"]<3.4]
    brake=[r for r in rows if r["phase"]=="BRAKE"]
    oriented=[sign*statistics.mean(r["steer_"+tag+"_rad"] for r in turn) for tag in ("fl","fr","rl","rr")]
    gap=max(abs(r["gap_"+tag+"_m"]) for r in rest for tag in ("fl","fr","rl","rr"))
    brisk=[r for r in brake if r["force_n"]<-.1 and r["forward_mps"]>.05]
    stopping = sum(math.hypot(a["x_m"]-b["x_m"],a["y_m"]-b["y_m"]) for a,b in zip(brake,brake[1:]))
    measures=dict(rest_peak_speed_mps=max(math.hypot(r["forward_mps"],r["vz_mps"]) for r in rest),
                  rest_peak_tilt_rad=max(max(abs(r["roll_rad"]),abs(r["pitch_rad"])) for r in rest),
                  rest_abs_gap_m=gap,accel_forward_mps=statistics.mean(r["forward_mps"] for r in accel),
                  brake_entry_mps=brake[0]["forward_mps"],brake_distance_m=stopping,
                  moving_negative_force_samples=len(brisk),final_mps=brake[-1]["forward_mps"],
                  signed_yaw_rad=sign*(brake[0]["yaw_rad"]-accel[-1]["yaw_rad"]),
                  signed_lateral_m=sign*(brake[0]["y_m"]-accel[-1]["y_m"]),
                  front_steer_times_direction_rad=oriented[:2],rear_steer_times_direction_rad=oriented[2:])
    passed=(measures["rest_peak_speed_mps"]<.015 and measures["rest_peak_tilt_rad"]<.015 and gap<.002
            and measures["accel_forward_mps"]>.70 and measures["brake_entry_mps"]>.70 and .10<stopping<1.20
            and abs(measures["final_mps"])<.03 and len(brisk)>=4 and measures["signed_yaw_rad"]>.35
            and measures["signed_lateral_m"]>.15 and min(oriented[:2])>.10 and max(oriented[2:])<-.10)
    return dict(profile=profile,direction=sign,dt_s=dt,frames=len(rows),sdf=sdf.name,
                sdf_sha256=hashlib.sha256(sdf.read_bytes()).hexdigest(),csv=stem+".csv",
                trace_sha256=hashlib.sha256((out/(stem+".csv")).read_bytes()).hexdigest(),instantiated=observed,
                measures=measures,passed=passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--single",nargs=3,metavar=("PROFILE","DIRECTION","DT"))
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if args.single:
        profile,direction,dt=args.single
        direction,dt=int(direction),float(dt)
        if profile not in SPEC["profiles"] or direction not in (-1,1) or dt not in (.0005,.001,.002):
            parser.error("Unsupported gate configuration")
        result=trial(args.out,profile,direction,dt)
        (args.out/(result["csv"]+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
        print(json.dumps(result["measures"]),flush=True)
        sys.exit(0 if result["passed"] else 1)
    if any(args.out.iterdir()):
        parser.error("Choose a new empty output directory")
    tests=[(p,s,dt) for p in SPEC["profiles"] if p!="empty" for s in (-1,1) for dt in (.001,.0005)]
    results=[]
    for profile,sign,dt in tests:
        rc=subprocess.run([sys.executable,__file__,"--out",str(args.out),"--single",profile,str(sign),str(dt)]).returncode
        record=args.out/f"{profile}-{'left' if sign>0 else 'right'}-{round(dt*1e6)}us.csv.json"
        if not record.is_file():
            raise RuntimeError(f"Gate failed without physical evidence ({rc})")
        results.append(json.loads(record.read_bytes()))
    repeats=[]
    for a,b in zip(results[::2],results[1::2]):
        delta={key:abs(a["measures"][key]-b["measures"][key]) for key in ("accel_forward_mps","signed_yaw_rad","brake_distance_m")}
        repeats.append(dict(profile=a["profile"],direction=a["direction"],delta=delta,
                            passed=delta["accel_forward_mps"]<.15 and delta["signed_yaw_rad"]<.15 and delta["brake_distance_m"]<.08))
    summary=dict(schema="loadwise-endurance-dynamics/1",model_id=MODEL_ID,model_sha256=model_sha256(),
                 engine="Gazebo Harmonic Sim8/DART",mode="HOST REFERENCE",trials=results,timestep_comparisons=repeats,
                 passed=all(r["passed"] for r in [*results,*repeats]))
    (args.out/"report.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf8")
    sys.exit(0 if summary["passed"] else 1)
