"""Check the photographed source revision independently of the current HTML shell."""
import ast
import gzip
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PLATES=ROOT/"results/endurance-review/factory-square/drive-plates"
ADMITTED={"isaac_bridge/capture_square_factory.py","isaac_bridge/capture_square_drive_plates.py"}
FIELDS=["equipment","portal_rays","registration","site_sha256","inventory_sha256","shipping_poses"]
GEOMETRY="ab8190636c34a9aee35ee0c6b5bbf33f026bae76b76e1e18ad7ae1f86a5f1ec8"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def generation_ast(data):
    # Both snapshots contain the actual complete executable producer. Only the
    # portable verify() implementation is allowed to evolve after its shutter.
    tree=ast.parse(data)
    tree.body=[n for n in tree.body if not(isinstance(n,ast.FunctionDef) and n.name=="verify")]
    return ast.dump(tree,include_attributes=False)


def source_matches(relative,recorded):
    current=(ROOT/relative).read_bytes().replace(b"\r\n",b"\n")
    if digest(current)==recorded:
        return True
    if relative not in ADMITTED:
        return False
    original=gzip.decompress((PLATES/"sources"/(Path(relative).name+".gz")).read_bytes())
    return digest(original)==recorded and generation_ast(original)==generation_ast(current)


def registered_page(receipt_file,displayed):
    source=json.loads(receipt_file.read_bytes())["source_page_sha256"]
    if displayed==source:
        return True
    proof=json.loads((PLATES/"integration.json").read_bytes())
    plates_bytes=(PLATES/"plates.json").read_bytes()
    plates=json.loads(plates_bytes)
    return (proof["schema"]=="loadwise-square-optical-registration/1" and
            proof["original_camera_sha256"]==digest(receipt_file.read_bytes()) and
            proof["calibrated_plates_sha256"]==digest(plates_bytes) and
            source==plates["source_page_at_capture"]==proof["source_page_at_capture"] and
            displayed==proof["displayed_page_sha256"] and
            GEOMETRY==plates["geometry_sha256"]==plates["removal"]["geometry_sha256"]==proof["geometry_sha256"] and
            proof["matching_metadata"]==FIELDS)
