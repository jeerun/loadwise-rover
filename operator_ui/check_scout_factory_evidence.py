"""Bind the local 3D display captures to the measured factory physics streams."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/scout-live"
VIEW = RESULTS / "factory-view"


def load(file):
    return json.loads(file.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_view(kind, runs):
    folder = VIEW if kind == "live" else VIEW / "offline"
    report = load(folder / (kind + ".json"))
    assert report["kind"] == kind and report["pause_holds"] and set(report["cameras"]) == {"onboard","chase","orbit"}
    for name, checksum in report["files"].items():
        assert digest((folder / (name+".png")).read_bytes()) == checksum
    captured_sources = json.loads(gzip.decompress((VIEW / "renderer-v1.json.gz").read_bytes()))
    for name, checksum in report["source_sha256_lf"].items():
        assert digest(captured_sources[name].encode("utf-8")) == checksum
    for obs in report["observations"]:
        samples = runs.get(obs["run"])
        if samples is None:
            # Live browser terrain pause used a separate, deliberately interrupted worker.
            assert kind == "live" and obs["mode"] == "terrain"
            samples = [load(VIEW / "terrain-browser-pause.json")]
        sample = next(row for row in samples if row["time_s"] == obs["time_s"])
        assert sample["session_id"] == obs["run"] and sample["case"] == obs["mode"]
        assert sample["links"] == obs["links"]
        poses = dict(zip(sample["links"],sample["poses"],strict=True))
        assert poses["body"] == obs["pose"]
        assert poses.get("trolley") == obs.get("trolley_pose")
        telemetry = sample["telemetry"]
        assert [telemetry[k+"_omega_radps"] for k in ("left","right")] == obs["wheels"]
        assert telemetry["pitch_deg"] == obs["pitch_deg"] and telemetry["axle_x_m"] == obs["x_m"]
    if kind == "live":
        movie = report["movie"]
        assert digest((folder / movie["name"]).read_bytes()) == movie["sha256"]
        assert movie["run_id"] == report["observations"][0]["run"] and movie["last_s"] == 26.


def main():
    sessions = {}
    for key,entry in load(RESULTS / "factory-recordings.json").items():
        mode = entry.get("mode",key)
        receipt = load(RESULTS / entry["receipt"])
        raw = gzip.decompress((RESULTS / entry["journal"]).read_bytes())
        assert receipt["case"] == mode and receipt["status"] == "complete"
        assert digest(raw) == entry["journal_sha256"] == receipt["artifact_sha256"]["frames.ndjson"]
        assert entry["world_sha256"] == receipt["artifact_sha256"]["world.sdf"]
        frames = list(map(json.loads,raw.splitlines()))
        assert receipt["session_id"] == entry["run_id"] == frames[0]["session_id"]
        sessions[entry["run_id"]] = frames
    for kind in ("live", "offline"):
        check_view(kind,sessions)
    print("Factory journals, live and offline cameras, film and screen captures verified.")


if __name__ == "__main__":
    main()
