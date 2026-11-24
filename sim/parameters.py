"""SI mass properties in the wheel-contact frame. The base includes all running gear."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "profiles.json").read_text())
PROFILES = tuple(k for k in SPEC["profiles"] if k != "empty")


def parameters(profile, model_id=None):
    if model_id is not None:
        if model_id != "endurance-v2":
            raise ValueError(f"Unknown vehicle model {model_id!r}")
        from sim.endurance import parameters as endurance_parameters
        return endurance_parameters(profile)
    base, cargo = SPEC["base"], SPEC["payload"]
    cargo_center = SPEC["profiles"][profile]
    parts = [(base["mass_kg"], base["dimensions_m"], base["center_m"])]
    if cargo_center is not None:
        parts.append((cargo["mass_kg"], cargo["dimensions_m"], cargo_center))
    mass = sum(p[0] for p in parts)
    center = [sum(m * c[i] for m, _, c in parts) / mass for i in range(3)]
    tensor = [[0.0] * 3 for _ in range(3)]
    for m, dimensions, c in parts:
        r = [a - b for a, b in zip(c, center)]
        for i in range(3):
            tensor[i][i] += m * sum(d*d for j, d in enumerate(dimensions) if i != j) / 12
            for j in range(3):
                tensor[i][j] += m * ((sum(x*x for x in r) if i == j else 0) - r[i]*r[j])
    return {"profile": profile, "version": SPEC["version"], "mass_kg": mass,
            "payload_mass_kg": mass - base["mass_kg"], "com_m": center,
            "inertia_kg_m2": tensor, "support_half_m": [SPEC["contact_half_length_m"], SPEC["contact_half_width_m"]],
            "friction_mu": SPEC["friction_mu"], "drive_force_n": SPEC["drive_force_n"],
            "brake_force_n": SPEC["brake_force_n"]}
