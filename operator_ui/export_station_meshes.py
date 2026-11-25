"""Split the factory carrier's optical surfaces at the physical cargo release boundary."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pxr import Usd, UsdGeom
from isaac_bridge.endurance_vehicle import BASE, stage_for_profile
from operator_ui.export_studio_assets import collect_link, packed
from sim.endurance import model_sha256

STATIC = ROOT / "operator_ui/static"
CASE = BASE + "/CargoFixture/TransitCase"


def station_stage(profile, category):
    stage = stage_for_profile(profile)
    base = stage.GetPrimAtPath(BASE)
    assert stage.GetPrimAtPath(CASE)
    # The workcell fixture retracts the four retainers by 25 mm before releasing the case.
    for child in stage.GetPrimAtPath(BASE+"/CargoFixture").GetChildren():
        if child.GetName().startswith(("Shoe","SpringPin")):
            xform=UsdGeom.Xformable(child)
            existing=xform.GetOrderedXformOps()
            offset=xform.AddTranslateOp(opSuffix="DockRelease")
            offset.Set((0,0,-.025))
            xform.SetXformOpOrder([offset,*existing])
    for prim in Usd.PrimRange(base):
        if not prim.IsA(UsdGeom.Gprim):
            continue
        path = str(prim.GetPath())
        on_case = path.startswith(CASE + "/")
        if on_case != (category == "case"):
            UsdGeom.Imageable(prim).MakeInvisible()
    return stage


def split(profile, category):
    stage = station_stage(profile, category)
    geometry = {}
    ids, parts = collect_link(stage, "base", profile, {}, geometry, UsdGeom.XformCache())
    if not parts or any(p.startswith("CargoFixture/TransitCase/") != (category == "case") for p in parts):
        raise ValueError("The detached case must have disjoint optical surfaces")
    return geometry, ids, len(parts)


def main():
    original = (STATIC / "endurance-v2.json.gz").read_bytes()
    asset = json.loads(gzip.decompress(original))
    result = dict(schema="loadwise-released-case-mesh/1", model_sha256=model_sha256(),
                  optical_asset_sha256=hashlib.sha256(original).hexdigest(), profiles={}, geometry={})
    for profile in ("low_centered","raised_centered"):
        result["profiles"][profile] = {}
        count = 0
        for category in ("carrier","case"):
            geometry, ids, parts = split(profile, category)
            result["geometry"].update({k:v for k,v in geometry.items() if k not in asset["geometry"]})
            result["profiles"][profile][category] = ids
            count += parts
        if count != len(asset["parts"][profile]["base"]):
            raise ValueError("Optical surfaces lost at release")
    output = STATIC / "factory-station-mesh.json.gz"
    output.write_bytes(gzip.compress(packed(result),compresslevel=9,mtime=0))
    print(f"{len(result['profiles'])} release configurations | {len(result['geometry'])} additional mesh batches | {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
