"""Build a team-owned SDFormat 1.9 test world from the canonical mass properties."""
import argparse
from pathlib import Path

try:
    from .parameters import PROFILES, SPEC, parameters
except ImportError:
    from parameters import PROFILES, SPEC, parameters


def values(vec):
    return " ".join(f"{x:.12g}" for x in vec)


def shape(name, geom, pos, color):
    pose = f"<pose>{values(pos)} 0 0 0</pose>"
    surface = f"<surface><friction><ode><mu>{SPEC['friction_mu']}</mu><mu2>{SPEC['friction_mu']}</mu2></ode></friction></surface>"
    return (f'<collision name="{name}">{pose}<geometry>{geom}</geometry>{surface}</collision>'
            f'<visual name="{name}">{pose}<geometry>{geom}</geometry><material><diffuse>{color} 1</diffuse></material></visual>')


def inertial(mass, center, inertia):
    entries = "".join(f"<{name}>{inertia[i][j]:.12g}</{name}>" for i,j,name in
                      ((0,0,"ixx"),(1,1,"iyy"),(2,2,"izz"),(0,1,"ixy"),(0,2,"ixz"),(1,2,"iyz")))
    return f"<inertial><pose>{values(center)} 0 0 0</pose><mass>{mass:.12g}</mass><inertia>{entries}</inertia></inertial>"


def shift_term(r, i, j):
    return (sum(x*x for x in r) if i == j else 0.) - r[i]*r[j]


def world_sdf(profile, dt=0.002, locked=False, model_id=None):
    if model_id is not None:
        if model_id != "endurance-v2":
            raise ValueError(f"Unknown vehicle model {model_id!r}")
        from sim.endurance_world import world
        return world(profile, dt, locked)
    p = parameters(profile)
    mass, center, tensor = p["mass_kg"], p["com_m"], p["inertia_kg_m2"]
    hx, hy = p["support_half_m"]
    r = SPEC["wheel_radius_m"]
    supports = dict(fl=(hx,hy,r), fr=(hx,-hy,r), rl=(-hx,hy,r), rr=(-hx,-hy,r))
    box = lambda dims: f"<box><size>{values(dims)}</size></box>"
    parts = shape("deck", box(SPEC["base"]["dimensions_m"]), SPEC["base"]["center_m"], "0.12 0.35 0.42")
    if profile != "empty":
        parts += shape("cargo", box(SPEC["payload"]["dimensions_m"]), SPEC["profiles"][profile], "0.9 0.52 0.08")
    sphere = f"<sphere><radius>{r}</radius></sphere>"
    steer_mass, wheel_mass = 0.05, 0.12
    steer_i, wheel_i = 1e-5, 0.4*wheel_mass*r*r
    links = ""
    if locked:
        for tag, pos in supports.items():
            parts += shape("wheel_"+tag, sphere, pos, "0.16 0.16 0.16")
    else:
        # Articulating supports are carved out of the declared rigid-body aggregate.
        pair_mass = steer_mass + wheel_mass
        base_mass = mass - 4*pair_mass
        base_com = [(mass*c - pair_mass*sum(pos[i] for pos in supports.values()))/base_mass for i,c in enumerate(center)]
        rbase = [a-b for a,b in zip(base_com, center)]
        base_tensor = [[tensor[i][j] - base_mass*shift_term(rbase,i,j) for j in range(3)] for i in range(3)]
        for tag, pos in supports.items():
            offset = [a-b for a,b in zip(pos, center)]
            for i in range(3):
                for j in range(3):
                    base_tensor[i][j] -= pair_mass*shift_term(offset,i,j) + ((steer_i+wheel_i) if i==j else 0)
            for part, m, I in (("knuckle",steer_mass,steer_i),("wheel",wheel_mass,wheel_i)):
                isotropic = [[I if i==j else 0. for j in range(3)] for i in range(3)]
                geom = shape("tire", sphere, (0,0,0), "0.16 0.16 0.16") if part=="wheel" else ""
                links += f'<link name="{part}_{tag}"><pose>{values(pos)} 0 0 0</pose>{inertial(m,(0,0,0),isotropic)}{geom}</link>'
            for joint, parent, child, xyz, lo, hi in (
                    ("steer", "base", "knuckle_"+tag, "0 0 1", -1.4, 1.4),
                    ("spin", "knuckle_"+tag, "wheel_"+tag, "0 1 0", -1e16, 1e16)):
                links += (f'<joint name="{joint}_{tag}" type="revolute"><parent>{parent}</parent><child>{child}</child>'
                          f'<axis><xyz>{xyz}</xyz><limit><lower>{lo}</lower><upper>{hi}</upper></limit></axis></joint>')
        mass, center, tensor = base_mass, base_com, base_tensor

    return f"""<?xml version="1.0"?>
<sdf version="1.9"><world name="loadwise">
<gravity>0 0 -{SPEC['gravity_mps2']}</gravity>
<physics name="flat" type="ignored"><max_step_size>{dt}</max_step_size><real_time_factor>0</real_time_factor></physics>
<plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
<model name="ground"><static>true</static><link name="floor">{shape("ground",box((120,120,0.2)),(0,0,-0.1),"0.38 0.42 0.43")}</link></model>
<model name="rover"><pose>0 0 0.005 0 0 0</pose><link name="base">{inertial(mass,center,tensor)}{parts}</link>{links}</model>
</world></sdf>"""


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("empty",)+PROFILES, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--locked", action="store_true")
    parser.add_argument("--model", choices=("endurance-v2",))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(world_sdf(args.profile, locked=args.locked, model_id=args.model), encoding="utf-8")

