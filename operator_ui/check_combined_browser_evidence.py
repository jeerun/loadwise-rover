"""Check selected 3D recovery views against the sealed standalone and Gazebo journals."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results/scout-combined"
VIEW = STUDY / "view"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    cases = {f"recovery-{policy}-{step}ms" for policy in ("lever", "wheels") for step in (1, 2)}
    for kind in ("offline", "server"):
        receipt = json.loads((VIEW / (kind + ".json")).read_bytes())
        assert receipt["source"] == kind and set(receipt["runs"]) == cases
        samples = {}
        for key, checked in receipt["runs"].items():
            trial = STUDY / key.removeprefix("recovery-")
            data = gzip.decompress((trial / "frames.ndjson.gz").read_bytes())
            meta = json.loads((trial / "combined.json").read_bytes())
            assert sha(data) == checked["journal_sha256"]
            assert sha((trial / "world.sdf").read_bytes()) == checked["world_sha256"]
            assert checked["run_id"] == meta["session_id"]
            rows = list(map(json.loads, data.splitlines()))
            times = [rows[0]["time_s"]] + [b["time_s"] for a,b in zip(rows,rows[1:]) if a["phase"] != b["phase"]] + [rows[-1]["time_s"]]
            assert times == checked["checked_times"]
            samples[checked["run_id"]] = {r["time_s"] for r in rows}
        assert len(samples) == len(cases)
        trace = receipt["balance"]
        assert len(trace) == 9 and all(a["time_s"] < b["time_s"] for a, b in zip(trace,trace[1:]))
        trial = STUDY / "lever-1ms" / "frames.ndjson.gz"
        positions = {row["time_s"]: row for row in map(json.loads,gzip.decompress(trial.read_bytes()).splitlines())}
        for sample in trace:
            source_frame = positions[sample["time_s"]]
            links = dict(zip(source_frame["links"],source_frame["poses"],strict=True))
            axle = (links["left"][0]+links["right"][0])/2
            assert abs(sample["axle_x_m"] - axle) < 1e-6
            assert abs(sample["body_pitch_deg"] - source_frame["telemetry"]["pitch_deg"]) < .01
            assert abs(sample["axle_px"] - sample["origin_px"] - sample["px_per_m"]*(axle - sample["origin_m"])) < 1
        assert trace[1]["motion"]=="Forward" and trace[3]["motion"]=="Back"
        assert abs(trace[6]["body_pitch_deg"]) > 85
        for name, detail in receipt["images"].items():
            assert detail["t"] in samples[detail["run"]]
            assert sha((VIEW / name).read_bytes()) == detail["sha256"]
        if kind == "offline":
            assert sha((ROOT / "submission/Scout-Factory.html").read_bytes()) == receipt["standalone_sha256"]
            movie = receipt["movie"]
            assert movie["session"] == receipt["runs"]["recovery-lever-1ms"]["run_id"]
            assert movie["first_s"] < .4 and 17 < movie["last_s"] and movie["captures"] >= 50
            assert sha((VIEW / movie["name"]).read_bytes()) == movie["sha256"]
    print("Verified combined scout browser frames, original journals and continuous loaded-fall film.")


if __name__ == "__main__":
    main()
