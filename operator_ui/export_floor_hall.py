"""Bake the recorded warehouse's racking for the interactive operations floor."""
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pxr import Usd, UsdGeom
from isaac_bridge.industrial_racks import ROOT as HALL, apply_environment
from scripts.provenance import source_sha256


def bake():
    stage = Usd.Stage.CreateInMemory()
    apply_environment(stage)
    groups = {}
    for group in ("NorthRow","SouthRow","DockDoors"):
        inst = UsdGeom.PointInstancer(stage.GetPrimAtPath(f"{HALL}/{group}/Components"))
        names = [path.name.removeprefix("Part") for path in inst.GetPrototypesRel().GetTargets()]
        pieces = {}
        for material, position, size, rotation in zip(inst.GetProtoIndicesAttr().Get(), inst.GetPositionsAttr().Get(),
                                                      inst.GetScalesAttr().Get(), inst.GetOrientationsAttr().Get()):
            transform = [round(float(v)*1000) for v in (*position,*size)]
            if abs(rotation.GetReal()-1) > .0001:
                transform.extend(round(float(v),5) for v in (*rotation.GetImaginary(),rotation.GetReal()))
            pieces.setdefault(names[material],[]).append(transform)
        groups[group] = pieces
    data = dict(schema="loadwise-floor-hall/1", unit="mm", groups=groups,
                source_sha256_lf=source_sha256(ROOT/"isaac_bridge/industrial_racks.py"))
    output = ROOT/"operator_ui/static/floor-hall.json.gz"
    output.write_bytes(gzip.compress(json.dumps(data,separators=(",",":")).encode(), mtime=0))
    print(output.name, sum(len(batch) for group in groups.values() for batch in group.values()), "instances")


if __name__ == "__main__":
    bake()
