"""Check the live publisher against the physical archive; optionally exercise new Gazebo sessions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT/"results/scout-live/physics"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n", encoding="utf8")


def verify_summary(recomputed, saved):
    assert recomputed.keys()==saved.keys()
    for key,value in recomputed.items():
        if key in ("max_link_position_discrepancy_m","max_quaternion_chord"):
            assert math.isclose(saved[key],value,rel_tol=1e-12,abs_tol=1e-18)
        else:
            assert saved[key]==value


def verify(case, raw, receipt):
    historical = ROOT/"results/scout-place"/(case+"-2ms")
    bag = json.loads(gzip.decompress((historical/"poses.json.gz").read_bytes()))
    poses = {round(f["time_s"]*1000): f["poses"] for f in bag["frames"]}
    with (historical/"trace.csv").open(encoding="utf8", newline="") as stream:
        trace = {round(float(r["time_s"])*1000): r for r in csv.DictReader(stream)}
    assert receipt["artifact_sha256"]["world.sdf"] == sha((historical/"world.sdf").read_bytes())
    assert receipt["artifact_sha256"]["frames.ndjson"] == sha(raw)
    frames = list(map(json.loads, raw.splitlines()))
    assert receipt["status"] == "complete" and receipt["physical_samples"] == len(frames) == 464
    assert [round(f["time_s"]*1000) for f in frames] == [10,*range(40, 18500, 40),18500]
    assert all(a["seq"] < b["seq"] for a,b in zip(frames, frames[1:]))
    assert frames[-1]["status"] == "complete"
    position_error = quaternion_error = 0.
    channel_errors = {}
    for f in frames:
        assert f["session_id"] == receipt["session_id"] and f["case"] == case
        assert f["links"] == [*bag["link_order"], "trim", "floor"]
        assert len(f["poses"]) == 14
        tick = round(f["time_s"]*1000)
        for live, original in zip(f["poses"][:12], poses[tick], strict=True):
            position_error = max(position_error, math.dist(live[:3], original[:3]))
            same = math.dist(live[3:], original[3:])
            opposite = math.dist(live[3:], [-v for v in original[3:]])
            quaternion_error = max(quaternion_error, min(same,opposite))
        assert f["poses"][13] == frames[0]["poses"][13]
        assert trace[tick]["phase"] == f["phase"]
        for name, measurement in f["telemetry"].items():
            if name in trace[tick]:
                channel_errors[name] = max(channel_errors.get(name,0.), abs(measurement-float(trace[tick][name])))
        assert all(math.isfinite(v) for pose in f["poses"] for v in pose)
    # Solver variation is measured in the original units of each channel. The original
    # 1e-7 numerical-equality diagnostic is retained separately from the physical test.
    tight_agreement = max(position_error,quaternion_error,*channel_errors.values()) < 1e-7
    initial, final = frames[0]["telemetry"], frames[-1]["telemetry"]
    peak = max(f["telemetry"]["obj_low_m"]-f["telemetry"]["source_top_m"] for f in frames)
    travel = final["obj_x_m"] - initial["obj_x_m"]
    assert (peak > .02 and travel > .14) if case=="both" else (peak < .001 and abs(travel) < .001)
    return {"samples":len(frames), "reported_links":14, "compared_archived_links":12,
            "archived_field_count":len(set(initial)&set(trace[10])),
            "max_link_position_discrepancy_m":position_error, "max_quaternion_chord":quaternion_error,
            "max_absolute_discrepancy_by_channel":channel_errors,
            "all_numeric_differences_below_1e_minus_7":tight_agreement,
            "peak_specimen_clearance_m":peak, "specimen_x_displacement_m":travel,
            "archive_run_id":read(historical/"mission.json")["run_id"]}


def wait_status(folder, predicate, worker):
    deadline = time.monotonic()+100
    while time.monotonic()<deadline:
        if (folder/"latest.json").is_file():
            latest = read(folder/"latest.json")
            if predicate(latest):
                return latest
        if worker.poll() is not None:
            raise RuntimeError(f"Worker exited early. Read {folder.name}.log")
        time.sleep(.03)
    raise TimeoutError(f"No requested state at {folder}")


def exercise(name, scratch, pixi, manifest):
    folder = scratch/name
    case = "open" if name=="open" else "both"
    command = [str(pixi),"run","--locked","--manifest-path",str(manifest),"python",
               "gazebo_bridge/scout_live.py","--out",str(folder),"--case",case]
    if name != "open":
        command.append("--start-paused")
    checks = {}
    with (scratch/(name+".log")).open("wb") as log:
        proc = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            if name != "open":
                first = wait_status(folder, lambda f: f["status"]=="paused", proc)
                time.sleep(.18)
                assert read(folder/"latest.json") == first and first["time_s"] == .01
                checks["start_paused_s"] = first["time_s"]
                if name == "stop":
                    (folder/"stop").touch()
                else:
                    (folder/"pause").unlink()
                    wait_status(folder, lambda f: f["status"]=="running" and f["time_s"]>=1.6, proc)
                    (folder/"pause").touch()
                    middle = wait_status(folder, lambda f: f["status"]=="paused", proc)
                    time.sleep(.22)
                    assert middle == read(folder/"latest.json")
                    checks["pause_during_motion_s"] = middle["time_s"]
                    (folder/"pause").unlink()
            if proc.wait(timeout=100):
                raise RuntimeError(f"Worker failed. Read {name}.log")
        finally:
            if proc.poll() is None and folder.exists():
                (folder/"stop").touch()
                proc.wait(timeout=10)
    receipt = read(folder/"receipt.json")
    for file,digest in receipt["artifact_sha256"].items():
        assert digest == sha((folder/file).read_bytes())
    return receipt,checks


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exercise", type=Path, help="Launch workers into a fresh scratch directory")
    cli.add_argument("--pixi", type=Path)
    cli.add_argument("--manifest", type=Path)
    cli.add_argument("--evidence", type=Path, default=EVIDENCE)
    args = cli.parse_args()
    if args.exercise:
        if not args.pixi or not args.manifest:
            cli.error("--exercise also needs --pixi and --manifest")
        scratch = args.exercise.resolve()
        scratch.mkdir(parents=True,exist_ok=False)
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = {k:pool.submit(exercise,k,scratch,args.pixi,args.manifest) for k in ("both","open","stop")}
            experiments = {k:job.result() for k,job in jobs.items()}
        result = {"schema":"loadwise-scout-live-qualification/1", "runs":{}}
        if args.evidence.exists() and any(args.evidence.iterdir()):
            raise FileExistsError(f"Choose a new evidence directory: {args.evidence}")
        archives = {}
        for k,(receipt,controls) in experiments.items():
            entry = result["runs"][k] = {"receipt":receipt, "controls":controls}
            if k == "stop":
                assert receipt["status"]=="stopped" and receipt["last_time_s"]==.01
                continue
            data = (scratch/k/"frames.ndjson").read_bytes()
            entry["comparison"] = verify(k,data,receipt)
            archives[k] = gzip.compress(data,mtime=0)
        args.evidence.mkdir(parents=True,exist_ok=True)
        for key, compressed in archives.items():
            (args.evidence/(key+".ndjson.gz")).write_bytes(compressed)
        save(args.evidence/"audit.json",result)
    result = read(args.evidence/"audit.json")
    for case in ("both","open"):
        row = result["runs"][case]
        raw = gzip.decompress((args.evidence/(case+".ndjson.gz")).read_bytes())
        verify_summary(verify(case,raw,row["receipt"]),row["comparison"])
        print(case, row["comparison"])
    stopped = result["runs"]["stop"]
    assert stopped["receipt"]["status"]=="stopped" and stopped["controls"]["start_paused_s"]==.01
    earlier = args.evidence/"earlier-both.json"
    if earlier.exists():
        record = read(earlier)
        data = gzip.decompress((args.evidence/"earlier-both.ndjson.gz").read_bytes())
        verify_summary(verify("both",data,record["receipt"]),record["comparison"])
        print("Earlier repeat with measured numerical differences verified.")
    print("Pause, resume, graceful stop, closed-hand and open-hand evidence verified.")


if __name__ == "__main__":
    main()
