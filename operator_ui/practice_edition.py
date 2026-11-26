"""Update the interactive driver while retaining the photographed factory and route records."""
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
MODEL = STATIC.parents[1] / "sim/endurance-v2.json"
OPTICS = STATIC.parents[1] / "results/endurance-review/factory-square/onboard-optics/optics.json"
RECORDED_PILOT = "square_pilot.34fd60e.js.gz"
RECORDED_SHA256 = "da3e02aa58d8ff0eeea63c1477adeff0397421b34f71b98806f1bec2fa4f9d0a"
PILOT_CALL = b'installSquarePilot({T,world,gl,canvas,site,shipping,dispatch:data.dispatch,reg,renderMap:render,home:()=>$("whole").click()});'
RECORDED_CALL = b'if(gl)' + PILOT_CALL + b'\n  else $("takeControl").disabled=true;'


@lru_cache(maxsize=1)
def recorded_pilot():
    script = gzip.decompress((STATIC / RECORDED_PILOT).read_bytes())
    if hashlib.sha256(script).hexdigest() != RECORDED_SHA256:
        raise ValueError("The archived driver differs from the edition used to film the aisle")
    return script


def current_practice(page):
    original = recorded_pilot()
    if page.count(original) != 1 or page.count(RECORDED_CALL) != 1:
        raise ValueError("Expected the registered driver and its startup call exactly once in the map")
    scripts = ("square_drive_follow.js", "square_onboard_optics.js", "square_pilot.js")
    current = "\n".join((STATIC / name).read_text(encoding="utf-8") for name in scripts)
    model = json.loads(MODEL.read_bytes())
    parts = {name: {"center_m": center, "dimensions_m": size}
             for name, _, size, center in model["fixed_parts"]
             if name in ("crash_nose", "front_scanner", "rear_crush")}
    token = "/*@ONBOARD_PARTS@*/ null"
    if model["model_id"] != "endurance-v2" or len(parts) != 3 or current.count(token) != 1:
        raise ValueError("Missing the registered chassis geometry for the onboard cameras")
    current = current.replace(token, json.dumps(parts, separators=(",", ":"), allow_nan=False))
    capture = json.loads(OPTICS.read_bytes())
    fields = ("id", "eye_m", "aim_m", "up", "hfov_deg", "width", "height", "color", "depth",
              "depth_width", "depth_height")
    stations = [{key: view[key] for key in fields} for view in capture["views"]]
    optics_token = "/*@ONBOARD_OPTICS@*/ []"
    if not stations or current.count(optics_token) != 1:
        raise ValueError("Missing the registered onboard optical stations")
    current = current.replace(optics_token, json.dumps(stations, separators=(",", ":"), allow_nan=False))
    ground_token = "/*@ONBOARD_GROUND@*/ null"
    if not capture.get("floor") or current.count(ground_token) != 1:
        raise ValueError("Missing the registered onboard floor survey")
    ground = {key: capture["floor"][key] for key in ("color", "width", "height", "bounds_xy_m")}
    current = current.replace(ground_token, json.dumps(ground, separators=(",", ":"), allow_nan=False))
    return page.replace(original, current.encode("utf-8")).replace(RECORDED_CALL, PILOT_CALL)
