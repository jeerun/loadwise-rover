"""Make an offline, orbitable factory viewer from the measured Gazebo journals."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.scout_factory import COURSES, factory_scene

from scripts.evidence_compare import check_record

from scripts.evidence_compare import check_record

STATIC = ROOT / "operator_ui/static"
RESULTS = ROOT / "results/scout-live"
OUTPUT = ROOT / "submission/Scout-Factory.html"


def render():
    index = json.loads((RESULTS / "factory-recordings.json").read_bytes())
    catalog = {}
    for key, record in index.items():
        mode = record.get("mode",key)
        mass_g = record.get("mass_g",2)
        archive = (RESULTS / record["journal"]).read_bytes()
        raw = gzip.decompress(archive)
        if hashlib.sha256(raw).hexdigest() != record["journal_sha256"]:
            raise ValueError(f"Changed {mode} journal")
        scene = factory_scene(mode,mass_g=mass_g)
        rows = [json.loads(line) for line in raw.splitlines()]
        receipt = json.loads((RESULTS / record["receipt"]).read_bytes())
        if (scene["world_sha256"] != record["world_sha256"] or len(rows) != receipt["physical_samples"]
            or rows[0]["time_s"] != .01 or rows[-1]["time_s"] != receipt["horizon_s"]
            or any(row["case"] != mode or row["session_id"] != record["run_id"] for row in rows)):
            raise ValueError(f"Geometry, identity or timeline differs for {mode}")
        catalog[key] = {"scene": scene, "frames_gzip": base64.b64encode(archive).decode("ascii")}
    if set(catalog) != (set(COURSES) - {"handling"}) | {f"handling-{g}g" for g in (2,4,8)}:
        raise ValueError("All four driving trials and three load trials are required")
    text = (STATIC / "scout_floor.html").read_text(encoding="utf-8")
    css = (STATIC / "scout_floor.css").read_text(encoding="utf-8")
    text = text.replace('<link rel="stylesheet" href="scout_floor.css">', f"<style>{css}</style>")
    entries = json.dumps(catalog, separators=(",", ":")).replace("<", "\\u003c")
    bootstrap = '<script type="application/json" id="factory-recordings">' + entries + '</script>'
    replay = (STATIC / "scout_floor_recording.js").read_text(encoding="utf-8")
    text = text.replace('<script src="scout_live_scene.js">', bootstrap+"<script>"+replay+'</script><script src="scout_live_scene.js">')
    for script in ("scout_live_scene", "scout_floor_art", "scout_floor_scene", "scout_floor"):
        source = (STATIC / (script + ".js")).read_text(encoding="utf-8")
        text = text.replace(f'<script src="{script}.js"></script>', "<script>"+source+"</script>")
    if '<script src=' in text or 'href="scout_floor.css"' in text:
        raise ValueError("Unbundled asset in offline viewer")
    return text.encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args = cli.parse_args()
    data = render()
    if args.check:
        # libm can round the last bit of a visual quaternion differently across platforms.
        # Keep all scripts, compressed journal bytes, and identifiers exact.
        pattern = rb'(<script type="application/json" id="factory-recordings">)(.*?)(</script>)'
        saved = OUTPUT.read_bytes()
        if re.sub(pattern, b"", saved, count=1) != re.sub(pattern, b"", data, count=1):
            raise SystemExit("Regenerate the factory viewer scripts or markup.")
        previous = re.search(pattern, saved)
        generated = re.search(pattern, data)
        if previous is None or generated is None:
            raise SystemExit("Missing embedded factory recordings.")
        check_record(json.loads(previous.group(2)), json.loads(generated.group(2)))
    else:
        OUTPUT.write_bytes(data)
    print(f"{OUTPUT.name}  {len(data)} bytes  {hashlib.sha256(data).hexdigest()}")
