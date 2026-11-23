"""Independent 3-D locked-wheel rest, slip and tipping trials. Requires mujoco==3.10.0."""
import argparse
import csv
import hashlib
import json
import math
import platform
import subprocess
from pathlib import Path

import mujoco as mj
import numpy as np
from parameters import HERE, PROFILES, SPEC, parameters

G = SPEC["gravity_mps2"]


def model_for(name, dt, options):
    p = parameters(name)
    box = lambda tag, d, c, m: (f'<geom name="{tag}" type="box" mass="{m}" '
           f'size="{" ".join(str(x/2) for x in d)}" pos="{" ".join(map(str,c))}"/>')
    chassis = SPEC["base"]
    shapes = box("base", chassis["dimensions_m"], chassis["center_m"], chassis["mass_kg"])
    if name != "empty":
        shapes += box("cargo", SPEC["payload"]["dimensions_m"], SPEC["profiles"][name], SPEC["payload"]["mass_kg"])
    hx, hy = p["support_half_m"]
    rad = SPEC["wheel_radius_m"]
    for i, (x,y) in enumerate(((hx,hy),(hx,-hy),(-hx,hy),(-hx,-hy))):
        shapes += f'<geom name="foot{i}" type="sphere" mass="0" size="{rad}" pos="{x} {y} {rad}"/>'
    xml = (f'<mujoco><option gravity="0 0 -{G}" timestep="{dt}" cone="elliptic" iterations="60" noslip_iterations="{options.noslip_iterations}"/>'
           f'<default><geom friction="{options.mu} 0.001 0.0001" solref="{options.contact_time} 1"/></default>'
           f'<worldbody><geom type="plane" size="0 0 0.1"/><body name="rover" pos="0 0 0.005">'
           f'<freejoint/>{shapes}</body></worldbody></mujoco>')
    return mj.MjModel.from_xml_string(xml)


def attitude(data):
    R = data.xmat[1].reshape(3,3)
    return math.degrees(math.atan2(R[2,1],R[2,2])), math.degrees(math.asin(np.clip(-R[2,0],-1,1)))


def contact_readings(model, data, feet):
    forces = [0.]*4
    pos_error = penetration = 0.
    hx, hy = SPEC["contact_half_length_m"], SPEC["contact_half_width_m"]
    for i in range(data.ncon):
        c = data.contact[i]
        which = feet.get(c.geom2) if c.geom1 == 0 else None
        if which is None:
            continue
        wrench = np.zeros(6)
        mj.mj_contactForce(model, data, i, wrench)
        forces[which] += max(0., float(wrench[0]))
        expected = ((1 if which < 2 else -1)*hx, (1 if which % 2 == 0 else -1)*hy)
        pos_error = max(pos_error, float(np.linalg.norm(c.pos[:2]-expected)))
        penetration = max(penetration, float(-c.dist))
    return forces, pos_error, penetration


def rest(name, dt, options):
    p = parameters(name)
    model = model_for(name, dt, options)
    data = mj.MjData(model)
    for _ in range(round(1/dt)):
        mj.mj_step(model,data)
    mj.mj_forward(model,data)
    feet = {mj.mj_name2id(model, mj.mjtObj.mjOBJ_GEOM,"foot"+str(i)):i for i in range(4)}
    forces, xyerr, penetration = contact_readings(model,data,feet)
    rot = np.zeros(9)
    mj.mju_quat2Mat(rot,model.body_iquat[1])
    basis = rot.reshape((3,3))
    engine_inertia = basis @ np.diag(model.body_inertia[1]) @ basis.T
    roll,pitch = attitude(data)
    speed = float(np.linalg.norm(data.qvel[:3]))
    errors = dict(mass=float(abs(model.body_mass[1]-p["mass_kg"])),
                  com=float(max(abs(model.body_ipos[1]-p["com_m"]))),
                  inertia=float(np.max(np.abs(engine_inertia-p["inertia_kg_m2"]))))
    record = dict(profile=name, dt_s=dt, mass_kg=float(model.body_mass[1]), com_m=model.body_ipos[1].tolist(),
                  inertia_kg_m2=engine_inertia.tolist(), mass_property_error=errors, speed_mps=speed,
                  roll_deg=roll,pitch_deg=pitch, foot_normal_n=forces, contact_xy_error_m=xyerr,
                  penetration_m=penetration, normal_weight_relative_error=abs(sum(forces)/(p["mass_kg"]*G)-1))
    record["pass"] = bool(max(errors.values()) <= 1e-5 and min(forces)>0 and xyerr<0.002 and speed<0.01
                          and max(abs(roll),abs(pitch))<1 and penetration<0.002 and record["normal_weight_relative_error"]<0.02)
    return model, data, feet, record


def ramp(name, dt, sign, writer, options):
    p = parameters(name)
    model, data, feet, _ = rest(name,dt,options)
    mass = p["mass_kg"]
    expected = mass*G*(p["support_half_m"][1]-sign*p["com_m"][1])/p["com_m"][2]
    expected_mode = "unload" if expected < options.mu*mass*G else "slide"
    unloaded_time = 0.
    for tick in range(round(45/dt)):
        t = tick*dt
        force = t*18
        # Body external wrench is world-frame at body COM.
        data.xfrc_applied[1,1] = sign*force
        mj.mj_step(model,data)
        normals,_,_ = contact_readings(model,data,feet)
        roll,pitch = attitude(data)
        drift = float(np.linalg.norm(data.xpos[1,:2]))
        low_side = sum(normals[1::2] if sign>0 else normals[::2])
        unloaded_time = (unloaded_time+dt if low_side < 0.01*mass*G else 0.)
        if tick % round(0.2/dt) == 0:
            writer.writerow([name, dt, sign, round(t,5), round(force,5),
                             *(round(n,5) for n in normals),roll,pitch,drift])
        if unloaded_time >= 0.05:
            outcome = "unload"
            break
        if drift >= 0.02 or abs(roll) >= 5.0:
            outcome = "slide" if drift>=0.02 else "rotate"
            break
    else:
        outcome = "timeout"
    error = abs(force/expected - 1)
    return dict(profile=name, dt_s=dt, force_axis_y=sign, expected=expected_mode, observed=outcome,
                predicted_tip_force_n=expected, measured_force_n=force, relative_error_vs_tip=error,
                drift_m=drift, roll_deg=roll, pitch_deg=pitch, unloaded_side_normal_n=low_side,
                rollover=abs(roll)>=60 or abs(pitch)>=60,
                passed=bool(outcome==expected_mode and (expected_mode!="unload" or error <= 0.2)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--contact-time", type=float, default=0.012,
                        help="Positive MuJoCo contact time constant in seconds (damping ratio 1).")
    parser.add_argument("--noslip-iterations", type=int, default=0)
    parser.add_argument("--mu", type=float, default=SPEC["friction_mu"], help="Locked-wheel floor coefficient")
    args=parser.parse_args()
    if not (0 < args.contact_time < 1 and 0 < args.mu <= 2 and 0 <= args.noslip_iterations <= 100):
        parser.error("Unsupported solver or floor parameter")
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("Choose an empty output directory to preserve prior evidence.")
    rests, ramps, sensitivity = [], [], []
    with (args.out/"ramp.csv").open("w",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(("profile","dt_s","force_axis_y","ramp_s","force_n","fl_n","fr_n","rl_n","rr_n","roll_deg","pitch_deg","drift_m"))
        for name in ("empty",)+PROFILES:
            for dt in (0.002,0.001):
                _,_,_,rec=rest(name,dt,args)
                rests.append(rec)
                if name!="empty":
                    ramps.extend(ramp(name,dt,sign,writer,args) for sign in (-1,1))
    for name in PROFILES:
        for sign in (-1,1):
            a,b = [r for r in ramps if (r["profile"],r["force_axis_y"])==(name,sign)]
            change = abs(b["measured_force_n"]/a["measured_force_n"]-1)
            sensitivity.append(dict(profile=name,force_axis_y=sign,relative_change=change,
                                    passed=bool(a["observed"]==b["observed"] and change<0.1)))
    sources = {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (Path(__file__),HERE/"profiles.json",HERE/"parameters.py")}
    revision = subprocess.run(["git","rev-parse","HEAD"],cwd=HERE,capture_output=True,text=True).stdout.strip() or None
    result = dict(engine="MuJoCo", version=mj.__version__, python=platform.python_version(), host=platform.system()+" "+platform.machine(),
                  reference_revision=revision, source_sha256=sources, clock="simulation seconds",rest=rests,
                  ramps=ramps,timestep_sensitivity=sensitivity,solver=f"Newton elliptic, 60 iterations, solref {args.contact_time} 1",
                  noslip_iterations=args.noslip_iterations,friction_mu=args.mu)
    (args.out/"contact.json").write_text(json.dumps(result,indent=2)+"\n")
    print("Stable rest", sum(r["pass"] for r in rests), "/",len(rests))
    for r in ramps:
        print(r["profile"],r["dt_s"],r["force_axis_y"],r["observed"],round(r["measured_force_n"],2),
              "N",round(100*r["relative_error_vs_tip"],1),"% versus tip; pass",r["passed"])
    print("Timestep checks",sum(r["passed"] for r in sensitivity),"/",len(sensitivity))
    if not all(r["pass"] for r in rests) or not all(r["passed"] for r in ramps+sensitivity):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

