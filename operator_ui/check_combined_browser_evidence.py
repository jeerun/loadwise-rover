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
        for name, detail in receipt["images"].items():
            assert detail["t"] in samples[detail["run"]]
            assert sha((VIEW / name).read_bytes()) == detail["sha256"]
        if kind == "offline":
            assert sha((ROOT / "submission/Scout-Factory.html").read_bytes()) == receipt["standalone_sha256"]
            movie = receipt["movie"]
            assert movie["session"] == receipt["runs"]["recovery-lever-1ms"]["run_id"]
            assert movie["first_s"] < 17 < movie["last_s"] and movie["captures"] >= 50
            assert sha((VIEW / movie["name"]).read_bytes()) == movie["sha256"]
    print("Verified combined scout browser frames, original journals and continuous loaded-fall film.")


if __name__ == "__main__":
    main()
