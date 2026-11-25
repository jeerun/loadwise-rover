"""Pack the full joint transforms and the separate articulated transfer finish into the offline desk."""
import base64
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
STUDY = ROOT / "results/shoulder-transfer"


def workcell_scout_view():
    source = STUDY/"host-1ms"
    mesh = (STUDY/"service-finish/mechanism.json.gz").read_bytes()
    art = json.loads(gzip.decompress(mesh))
    receipt = json.loads((source/"receipt.json").read_bytes())
    review = json.loads((STUDY/"review.json").read_bytes())
    if not (art["run_id"] == receipt["run_id"] == review["run_id"] and receipt["mode"]=="HOST REFERENCE"):
        raise ValueError("The transfer pose stream must match the bodywork and control source.")
    for key, filename in (("world","world.sdf"),("geometry","geometry.json"),("poses","frames.ndjson.gz"),("receipt","receipt.json")):
        digest=hashlib.sha256((source/filename).read_bytes()).hexdigest()
        if art["source_"+key+"_sha256"]!=digest or (key!="receipt" and receipt["files_sha256"][filename]!=digest):
            raise ValueError("Changed workcell source "+filename)
    geometry=json.loads((source/"geometry.json").read_bytes())
    raw=[json.loads(b) for b in gzip.decompress((source/"frames.ndjson.gz").read_bytes()).splitlines()]
    links=raw[0]["links"]
    rows=[]
    for frame, sample in zip(raw,review["frames"],strict=True):
        if (frame["links"]!=links or frame["session_id"]!=art["run_id"] or frame["seq"]!=sample["seq"] or
            abs(frame["time_s"]-sample["time_s"])>1e-8 or frame["poses"][links.index("specimen")][:3]!=sample["case_xyz_m"]):
            raise ValueError("Unmatched rigid case or wheel pose at transfer frame "+str(frame["seq"]))
        rows.append([frame["seq"],frame["time_s"],frame["poses"]])
    fixtures=[p for p in geometry["links"] if p["name"] in ("floor","receiver")]
    if set(links)!={i["link"] for i in art["instances"]}|{p["name"] for p in fixtures}:
        raise ValueError("Incomplete registered workcell assembly")
    body=dict(run_id=art["run_id"],links=links,fixtures=fixtures,frames=rows,model=art["model_id"])
    stream=gzip.compress(json.dumps(body,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    return ((STATIC/"workcell_scout_view.html").read_text("utf8")
            .replace("<!-- MOTION -->",base64.b64encode(stream).decode())
            .replace("<!-- MODEL -->",base64.b64encode(mesh).decode()))
