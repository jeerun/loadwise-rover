
"""Bake the workcell nose and wheel-arch lips from the same USD used by the RTX camera."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pxr import Sdf, Usd, UsdGeom
from isaac_bridge.carrier_bodywork import fit_front_module
from isaac_bridge.endurance_vehicle import BASE, LINKS, stage_for_profile
from isaac_bridge.working_hall_vehicles import finish_carrier
from operator_ui.export_station_meshes import station_stage
from operator_ui.export_studio_assets import collect_link, packed
from sim.endurance import model_sha256

STATIC = ROOT / "operator_ui/static"
TARGET = STATIC / "carrier-front.json.gz"


def bake():
    original = json.loads(gzip.decompress((STATIC / "endurance-v2.json.gz").read_bytes()))
    released = json.loads(gzip.decompress((STATIC / "factory-station-mesh.json.gz").read_bytes()))
    if original["canonical_sha256"] != model_sha256() or released["model_sha256"] != model_sha256():
        raise ValueError("Unrelated carrier model")
    stage = stage_for_profile("raised_offset")
    reference = stage_for_profile("raised_offset")
    carrier = UsdGeom.Xform.Define(stage, "/Carrier_a").GetPrim()
    carrier.GetReferences().AddReference(reference.GetRootLayer().identifier, "/World")
    finish_carrier(stage, "/Carrier_a", "raised_offset", "a", ROOT / "assets")
    module = fit_front_module(stage, "/Carrier_a")
    geometry, materials, trim, parts = {}, {}, {}, {}
    for name in module["trim_links"]:
        link = stage.GetPrimAtPath("/World/Rover/" + name)
        subtree = "WorkcellBody" if name == "base" else "WorkcellArch"
        addon = "/Carrier_a/Rover/"+name+"/"+subtree
        Sdf.CopySpec(stage.GetRootLayer(),addon,stage.GetRootLayer(),str(link.GetPath())+"/"+subtree)
        if not link.GetChild(subtree):
            raise ValueError("No optical attachment on " + name)
        trim_path = link.GetChild(subtree).GetPath()
        for prim in Usd.PrimRange(link):
            if prim.IsA(UsdGeom.Gprim) and not prim.GetPath().HasPrefix(trim_path):
                UsdGeom.Imageable(prim).MakeInvisible()
        trim[name], parts[name] = collect_link(stage, name, "raised_offset", materials, geometry, UsdGeom.XformCache())
        if not parts[name] or not all(p.startswith(subtree+"/") for p in parts[name]):
            raise ValueError(f"Invalid trim on {name}: {parts[name][:4]}")
    originals = [p for p in module["hidden_archival_surfaces"] if p.startswith("Carrier/")]
    def recut(base_stage, profile):
        for relative in originals:
            prim = base_stage.GetPrimAtPath(BASE+"/"+relative)
            if not prim:
                raise ValueError("Missing former panel "+relative)
            UsdGeom.Imageable(prim).MakeInvisible()
        ids, kept = collect_link(base_stage, "base", profile, materials, geometry, UsdGeom.XformCache())
        if any(p==q or p.startswith(q+"/") for p in kept for q in originals):
            raise ValueError("A replaced panel remains in the browser model")
        return ids
    bases = {p:recut(stage_for_profile(p),p) for p in original["profiles"]}
    station_bases = {p:recut(station_stage(p,"carrier"),p) for p in released["profiles"]}
    shared = {**original["geometry"], **released["geometry"]}
    for key in geometry.keys() & shared.keys():
        if geometry[key] != shared[key]:
            raise ValueError("Geometry identifier collision")
    data = dict(schema="loadwise-carrier-front/1", model_sha256=model_sha256(), links=list(LINKS),
                source_lf_sha256=hashlib.sha256((ROOT/"isaac_bridge/carrier_bodywork.py").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                hidden=originals, parts=parts, trim=trim, bases=bases, released_bases=station_bases,
                geometry={k:v for k,v in geometry.items() if k not in shared},
                materials={k:v for k,v in materials.items() if k not in original["materials"]})
    return packed(data)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--out", type=Path, default=TARGET)
    args=cli.parse_args()
    raw=bake()
    if args.check:
        if gzip.decompress(args.out.read_bytes()) != raw:
            raise SystemExit("Carrier nose requires a fresh browser bake")
    else:
        args.out.write_bytes(gzip.compress(raw,compresslevel=9,mtime=0))
    print(f"{args.out.name} | 3 load profiles, 2 workcell releases | {args.out.stat().st_size:,} bytes")
