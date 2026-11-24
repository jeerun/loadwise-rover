"""Bake the photographed raised-offset rack into the orbitable recorded viewer."""
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pxr import UsdGeom
from isaac_bridge import rack_cassette
from operator_ui import export_studio_assets as bake

OUTPUT = bake.ASSET.with_name("rack-cassette.json.gz")


def main():
    original = bake.ASSET.read_bytes()
    library = json.loads(gzip.decompress(original))["vehicle"]
    profile = "raised_offset"
    with TemporaryDirectory() as folder:
        stage = bake.optical_stage(profile, Path(folder))
        materials, geometry = {}, {}
        before, _ = bake.collect_link(stage, "base", profile, materials, geometry, UsdGeom.XformCache())
        if before != library["profiles"][profile]["base"]:
            raise ValueError("The optical base differs from the published studio rig")
        installed = rack_cassette.install(stage)
        ids, parts = bake.collect_link(stage, "base", profile, materials, geometry, UsdGeom.XformCache())
    if not all(any(p.endswith("/" + name) for p in parts) for name in ("CheekL", "CheekR", "TopPan")):
        raise ValueError("Missing visible cassette geometry")
    if set(rack_cassette.OLD).intersection(parts) or installed["poses_before"] != installed["poses_after"]:
        raise ValueError("Legacy posts remain visible or a recorded transform moved")
    added = {i:geometry[i] for i in ids if i not in library["geometry"]}
    if not added:
        raise ValueError("The replacement must contribute new geometry to the base")
    material_ids = {part["material"] for part in added.values()}
    for key in material_ids.intersection(library["materials"]):
        if library["materials"][key] != materials[key]:
            raise ValueError(f"Changed shared optical material {key}")
    overlay = dict(schema="loadwise-rack-cassette-mesh/1", profile=profile, base=ids,
                   geometry=added, materials={k:materials[k] for k in sorted(material_ids-library["materials"].keys())},
                   base_asset_sha256=bake.digest(original),
                   design_sha256_lf=bake.digest(Path(rack_cassette.__file__).read_bytes().replace(b"\r\n", b"\n")))
    payload = gzip.compress(bake.packed(overlay), compresslevel=9, mtime=0)
    OUTPUT.write_bytes(payload)
    print(f"{len(added)} updated geometry batches, {len(ids)} total base batches, {len(payload)} bytes")


if __name__ == "__main__":
    main()
