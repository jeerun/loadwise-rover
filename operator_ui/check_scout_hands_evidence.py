"""Bind each displayed arm pose and scale reading to its originating Gazebo journal."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/scout-live"
VIEW = RESULTS / "payload-view"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def attach(sessions):
    observed = {row["run_id"] for row in read(VIEW/"live/live.json")["records"]}
    for path in sessions.glob("session-*/receipt.json"):
        receipt = read(path)
        sid = receipt["session_id"]
        if sid in observed:
            raw = (path.parent/"frames.ndjson").read_bytes()
            assert sha(raw) == receipt["artifact_sha256"]["frames.ndjson"]
            dest = VIEW/"runs"/sid
            dest.mkdir(parents=True,exist_ok=True)
            (dest/"frames.ndjson.gz").write_bytes(gzip.compress(raw,compresslevel=9,mtime=0))
            shutil.copyfile(path,dest/"receipt.json")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attach",type=Path,help="Seal evidence after a fresh live browser verification")
    args=parser.parse_args()
    if args.attach:
        attach(args.attach)
    for kind in ("live","offline"):
        reports = VIEW/kind
        result = read(reports/(kind+".json"))
        journals = {}
        if kind == "live":
            receipts = list((VIEW/"runs").glob("*/receipt.json"))
            film = result["movie"]
            assert film["run_id"] == result["records"][0]["run_id"]
            assert sha((reports/film["file"]).read_bytes()) == film["sha256"] and film["captures"] > 50
        else:
            receipts = list((RESULTS/"payload-weights").glob("*g-1ms/receipt.json"))
        for p in receipts:
            receipt=read(p)
            raw=gzip.decompress((p.parent/"frames.ndjson.gz").read_bytes())
            assert sha(raw)==receipt["artifact_sha256"]["frames.ndjson"]
            journals[receipt["session_id"]] = {line["time_s"]:line for line in map(json.loads,raw.splitlines())}
        for name,digest in result["files"].items():
            assert sha((reports/(name+".png")).read_bytes()) == digest
        assert {r["payload_g"] for r in result["records"]} == {2,4,8}
        for row in result["records"]:
            frame = journals[row["run_id"]][row["time_s"]]
            poses = dict(zip(frame["links"],frame["poses"],strict=True))
            telemetry = frame["telemetry"]
            assert len(poses) == 21 and all(poses[name] == pose for name,pose in row["poses"].items())
            assert row["scale_status"] == telemetry["scale_status"] == "weighed"
            assert row["scale_mass_g"] == telemetry["scale_mass_g"] and row["scale_force_n"] == telemetry["scale_force_n"]
            assert abs(row["scale_mass_g"]-row["payload_g"]) < .05
            assert f'{row["scale_mass_g"]:.2f}' in row["display"]["scaleReading"]
    print("Verified the recorded hands, specimen, pickup scale, mobile view and full transfer film.")


if __name__ == "__main__":
    main()
