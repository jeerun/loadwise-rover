"""Export and independently round-trip two nominal carried-pallet poses from the experiment geometry."""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cad.rover_step import Part, components, export_step, verify_step
from sim.forklift_world import FORK, HEIGHTS, LOAD, PALLET_X, PICKUP_X, forklift_world, loaded_parameters, translated


def carry_parts(height):
    q = HEIGHTS[height]
    moving = {p[0] for p in FORK}
    assembly = components(forklift_world(height))
    for i, part in enumerate(assembly):
        if part.name in moving:
            x, y, z = part.center_mm
            assembly[i] = replace(part, center_mm=(x, y, z + 1000*q))
    for name, _, dims, center, color in translated(LOAD, PALLET_X-PICKUP_X, q+.060-.082):
        assembly.append(Part(name, "box", tuple(1000*d for d in dims),
                             tuple(1000*c for c in center), tuple(map(float, color.split()))))
    return assembly


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT/"cad/step")
    parser.add_argument("--export", action="store_true", help="Create missing STEP assemblies.")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)
    reports = {}
    for height in HEIGHTS:
        name = "forklift_"+height
        path = args.dir/(name+".step")
        parts = carry_parts(height)
        if args.export:
            if path.exists():
                raise FileExistsError(f"Choose a fresh output directory for {path.name}")
            export_step(path, parts, name)
        reports[height] = verify_step(path, parts, name)
        sdf_hash = hashlib.sha256(forklift_world(height).encode()).hexdigest()
        native_world = ROOT / "results/forklift" / ("qnx-"+height) / "world.sdf"
        if hashlib.sha256(native_world.read_bytes()).hexdigest() != sdf_hash:
            raise ValueError("CAD geometry input differs from the native experiment world.")
        reports[height].update(world_sha256=sdf_hash, declared_loaded_properties=loaded_parameters(height))
        print(f"{height}: verified {len(parts)} named analytic solids in millimetres")
    if args.report:
        with args.report.open("x", encoding="utf-8") as out:
            json.dump({"schema":"loadwise-forklift-cad/1","profiles":reports}, out, indent=2, allow_nan=False)
            out.write("\n")


if __name__ == "__main__":
    main()
