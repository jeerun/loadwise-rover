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

STATIC = ROOT / "operator_ui/static"
RESULTS = ROOT / "results/scout-live"
OUTPUT = ROOT / "submission/Scout-Factory.html"

def recovery_catalog(study=None, motion=""):
    """Load four independent, unbroken Gazebo journals from the combined scout trials.

    Another study with the same four cells names its folder and the subfolder that holds each recording.
    """
    folder = study or ROOT / "results/scout-combined"
    result = {}
    labels = {"grasp":"Grip", "lift":"Lift", "transfer":"Carry", "fall":"Disturbance",
              "deploy":"Levers deploy", "wheel_only":"Wheels respond", "wheel_catch":"Wheel catch",
              "recovered":"Upright dwell"}
    for policy in ("lever","wheels"):
        for step_ms in (1,2):
            name = f"{policy}-{step_ms}ms"
            trial = folder / name / motion
            meta = json.loads((trial/"combined.json").read_bytes())
            def checked(filename):
                data = (trial/filename).read_bytes()
                if hashlib.sha256(data).hexdigest() != meta["artifact_sha256"][filename]:
                    raise ValueError(f"Changed recovery artifact {name}/{filename}")
                return data
            scene = json.loads(checked("geometry.json"))
            receipt = json.loads(checked("receipt.json"))
            archive = checked("frames.ndjson.gz")
            raw = gzip.decompress(archive)
            rows = [json.loads(line) for line in raw.splitlines()]
            needed = {"body","left","right","left_lever","right_lever","specimen","source","receiver",
                      "carriage_l","carriage_r","forearm_l","forearm_r","pad_l","pad_r"}
            links = [link["name"] for link in scene["links"]]
            if (meta["mode"]!=policy or meta["step_s"]!=step_ms/1000 or meta["mass_g"]!=4
                or meta["status"]!="complete" or len(rows)!=receipt["physical_samples"]
                or hashlib.sha256(raw).hexdigest()!=receipt["artifact_sha256"]["frames.ndjson"]
                or hashlib.sha256(checked("world.sdf")).hexdigest()!=scene["world_sha256"]
                or not needed.issubset(links)
                or rows[-1]["time_s"]!=receipt["horizon_s"] or rows[0]["time_s"]!=.01
                or any(row["session_id"]!=meta["session_id"] or set(row["links"])!=set(links)
                       or row["case"]!="combined-"+policy for row in rows)
                or any(b["time_s"]<=a["time_s"] for a,b in zip(rows,rows[1:]))):
                raise ValueError(f"Incomplete or discontinuous recovery trajectory {name}")
            first = {}
            for row in rows:
                first.setdefault(row["phase"],row["time_s"])
            markers = [{"label":title,"time_s":first[p]} for p,title in labels.items() if p in first]
            end = rows[-1]["telemetry"]
            recovered = meta["events"].get("recovered_s")
            pairs = json.loads(checked("contacts.json"))["pairs"]
            sample = "specimen::specimen::loose"
            ground = pairs.get(f"ground::floor::ground / {sample}")
            end_t = receipt["horizon_s"]
            final_pad_faces = all(pairs.get(f"balance_scout::pad_{side}::face / {sample}",{}).get("last_s",-1)
                                  >= end_t-meta["step_s"]/2 for side in ("l","r"))
            verdict = (f"End result · Upright dwell confirmed at {recovered:.2f} s."
                       if recovered is not None else "End result · The scout did not regain the upright dwell.")
            if ground:
                t = ground["first_s"]
                markers.append({"label":"Specimen hits floor","time_s":next(row["time_s"] for row in rows if row["time_s"]>=t),"event_s":t})
                verdict += f" The specimen contacted the floor at {t:.3f} s."
            elif final_pad_faces:
                verdict += " Both pad faces contacted the specimen at the end; no specimen–floor contact was recorded."
            else:
                verdict += f" Final specimen bottom {end['obj_low_m']*1000:.1f} mm above floor."
            markers.sort(key=lambda event:event["time_s"])
            scene["scenarios"] = list(COURSES)+["recovery"]
            result["recovery-"+name] = {"scene":scene,"frames_gzip":base64.b64encode(archive).decode("ascii"),
                  "phase_markers":markers,"result":{"summary":verdict,"run_id":meta["session_id"],
                  "recovered_s":recovered,"first_specimen_floor_s":ground["first_s"] if ground else None,
                  "both_pad_faces_at_end":final_pad_faces,"journal_sha256":hashlib.sha256(raw).hexdigest()}}
    return result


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
    catalog.update(recovery_catalog())
    for item in catalog.values():
        item["scene"]["scenarios"] = list(COURSES)+["recovery"]
    text = (STATIC / "scout_floor.html").read_text(encoding="utf-8")
    css = (STATIC / "scout_floor.css").read_text(encoding="utf-8")
    text = text.replace('<link rel="stylesheet" href="scout_floor.css">', f"<style>{css}</style>")
    entries = json.dumps(catalog, separators=(",", ":")).replace("<", "\\u003c")
    bootstrap = '<script type="application/json" id="factory-recordings">' + entries + '</script>'
    text = text.replace('<script src="scout_live_scene.js">',bootstrap+'<script src="scout_live_scene.js">')
    for script in ("scout_live_scene", "scout_floor_art", "scout_floor_scene", "scout_floor_recording", "scout_floor"):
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
