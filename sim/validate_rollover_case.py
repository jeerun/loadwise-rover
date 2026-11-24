"""Check the archived four-wheel rollover at two physics steps in fresh Gazebo worlds."""
import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
import math
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from parameters import HERE, PROFILES, parameters
from search_rollover import case_spec

ROOT = HERE.parent
ORIGINAL = ROOT / "results/rollover_search/reduced_case.json"
HISTORICAL = ROOT / "results/rollover_replay/trial_00/evaluation.json"
STEPS = (0.001, 0.0005)
REPEATS = (1, 2)
SAMPLE_S = 0.02
CROSSING_TOLERANCE_S = 0.10


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cases():
    for profile, dt, repeat in itertools.product(PROFILES, STEPS, REPEATS):
        yield f"{profile}-{round(dt * 1e6)}us-r{repeat}", profile, dt, repeat


def observations(data, spec):
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
    expected = round(spec["sim_duration_s"] / SAMPLE_S)
    if len(rows) != expected:
        raise ValueError(f"Expected {expected} samples, found {len(rows)}")
    crossing = None
    gap = None
    peak = 0.
    for index, row in enumerate(rows, 1):
        stamp, roll, pitch, wheel_gap = (float(row[k]) for k in
                                         ("time_s", "roll_deg", "pitch_deg", "max_wheel_gap_m"))
        if not all(math.isfinite(x) for x in (stamp, roll, pitch, wheel_gap)):
            raise ValueError("Nonfinite observation")
        if not math.isclose(stamp, index * SAMPLE_S, rel_tol=0., abs_tol=1e-7):
            raise ValueError(f"Unexpected sample time {stamp} at index {index}")
        if stamp >= spec["drive_start_s"]:
            angle = max(abs(roll), abs(pitch))
            peak = max(peak, angle)
            gap = wheel_gap if gap is None else max(gap, wheel_gap)
            if crossing is None and angle >= 60.:
                crossing = stamp
    return dict(samples=len(rows), rollover=crossing is not None, first_crossing_sim_s=crossing,
                peak_abs_roll_or_pitch_deg=peak, peak_wheel_gap_m=gap)


def validate(records, historical):
    reference = [r for r in records if r["profile"] == historical["case"]["profile"]]
    crossings = [r["first_crossing_sim_s"] for r in reference if r["rollover"]]
    worst = max((abs(t - historical["first_failure_s"]) for t in crossings), default=None)
    reproduced = len(crossings) == len(reference) and bool(reference)
    agrees = all(len({r["rollover"] for r in records if r["profile"] == p}) == 1 for p in PROFILES)
    return dict(original_rollover_at_both_steps_in_both_repeats=reproduced,
                worst_crossing_difference_from_archived_sim_s=worst,
                all_profiles_agree_on_rollover_across_steps_and_repeats=agrees,
                status="PASS" if reproduced and agrees and worst <= CROSSING_TOLERANCE_S else "FAIL")


def report(records, gate):
    lines = ["# Four-wheel rollover replay at two integration steps", "",
             "A fresh headless Gazebo DART world ran each row. The same finite wheel motor and steering "
             "torques tracked a 1.775 m/s request on a 1.6 m turn. Each rack carried 30 kg. "
             "The physical stress input bypassed the route governor. All times below use simulation seconds.",
             "", "| Payload | Step (ms) | Repeat | ≥60° | First crossing (s) | Peak body angle (°) | Peak wheel gap (mm) |",
             "| --- | ---: | ---: | --- | ---: | ---: | ---: |"]
    for r in records:
        first = "—" if r["first_crossing_sim_s"] is None else f"{r['first_crossing_sim_s']:.2f}"
        lines.append(f"| {r['profile']} | {1000*r['dt_s']:g} | {r['repeat']} | "
                     f"{'Yes' if r['rollover'] else 'No'} | {first} | "
                     f"{r['peak_abs_roll_or_pitch_deg']:.2f} | {1000*r['peak_wheel_gap_m']:.2f} |")
    lines += ["", f"**Prespecified validation result — {gate['status']}.** "
              "The archived raised-offset crossing occurred at 3.54 s. The criteria in [plan.json](plan.json) "
              "were recorded before running. Wheel gap is inferred from the wheel center height and radius. "
              "Joint feedback runs each physics tick, so step sensitivity includes both feedback sampling and integration.",
              "", "Replay checks data integrity and recomputes the crossing directly from every sampled pose using "
              "`python sim/validate_rollover_case.py --verify results/rollover_validation`. "
              "For fresh physics, activate the project's locked Gazebo environment and run "
              "`python sim/validate_rollover_case.py --out build/new-rollover-validation` from the repository root.",
              ""]
    return "\n".join(lines)


def verify(out):
    plan = read_json(out / "plan.json")
    summary = read_json(out / "summary.json")
    if sha((out / "plan.json").read_bytes().replace(b"\r\n", b"\n")) != summary["plan_sha256_lf"]:
        raise ValueError("Plan digest differs")
    records = summary["records"]
    if len(records) != len(list(cases())):
        raise ValueError("Incomplete experiment matrix")
    for (key, profile, dt, repeat), actual in zip(cases(), records):
        if (key, profile, dt, repeat) != (actual["id"], actual["profile"], actual["dt_s"], actual["repeat"]):
            raise ValueError(f"Unexpected trial identity for {key}")
        data = gzip.decompress((out / f"{key}.csv.gz").read_bytes())
        if sha(data) != actual["csv_sha256"] or observations(data, plan["original_case"]) != {
                k: actual[k] for k in ("samples", "rollover", "first_crossing_sim_s",
                                       "peak_abs_roll_or_pitch_deg", "peak_wheel_gap_m")}:
            raise ValueError(f"Trace verification failed for {key}")
    if validate(records, plan["historical"]) != summary["gate"]:
        raise ValueError("Gate differs from recorded observations")
    print(f"Verified {len(records)} traces and assessment {summary['gate']['status']}")


def run(out):
    spec, prior = read_json(ORIGINAL), read_json(HISTORICAL)
    if spec != case_spec(spec["profile"], spec["speed_mps"]) or prior["case"] != spec or not prior["failed"]:
        raise ValueError("The archived case, replay or source identity has changed")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Use an empty output directory")
    package_dir = Path(sys.prefix) / "conda-meta"
    packages = []
    for name in ("dartsim-cpp", "gz-sim", "gz-sim8-python", "libgz-physics7", "python"):
        matches = list(package_dir.glob(f"{name}-[0-9]*.json"))
        if len(matches) != 1:
            raise ValueError(f"Activate the locked Gazebo environment with exactly one {name} package")
        meta = read_json(matches[0])
        packages.append({k: meta[k] for k in ("name", "version", "build")})
    lock = HERE / "gazebo-env/pixi.lock"
    if (Path(sys.prefix).parents[2] / "pixi.lock").read_bytes() != lock.read_bytes():
        raise ValueError("Active Pixi lock differs from the repository lock")
    plan = dict(schema="GUARDIAN-ROLLOVER-VALIDATION-1", started_utc=datetime.now(timezone.utc).isoformat(),
                seed=None, original_case=spec, historical=prior, profiles=[parameters(p) for p in PROFILES],
                physics_steps_s=STEPS, repeats=list(REPEATS), sample_period_sim_s=SAMPLE_S,
                command="python sim/validate_rollover_case.py --out <empty-directory>",
                budget=dict(physical_runs=12, timeout_per_run_wall_s=90),
                criteria={"rollover": "First sampled absolute roll or pitch >=60 deg at or after drive onset",
                          "original": "All four raised_offset trials reproduce the archived rollover",
                          "crossing_tolerance_s": CROSSING_TOLERANCE_S, "rationale": "Five pose samples",
                          "sensitivity": "All four classifications agree within each profile"},
                source_revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                source_status=subprocess.check_output(["git", "status", "--short", "--", "sim", "results/rollover_search",
                                                      "results/rollover_replay"], cwd=ROOT, text=True).splitlines(),
                runner_sha256_lf=sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
                gazebo_lock_sha256=sha(lock.read_bytes()), installed_packages=packages,
                platform=platform.platform(), target_mode="HOST REFERENCE / Gazebo stress fixture")
    write_json(out / "plan.json", plan)
    records = []
    for key, profile, dt, repeat in cases():
        start = time.monotonic()
        with tempfile.TemporaryDirectory() as scratch:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "--trial", profile, str(dt), scratch],
                           check=True, timeout=plan["budget"]["timeout_per_run_wall_s"])
            raw = (Path(scratch) / f"{profile}_challenge_{dt:g}.csv").read_bytes().replace(b"\r\n", b"\n")
        wall = time.monotonic() - start
        (out / f"{key}.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
        records.append(dict(id=key, profile=profile, dt_s=dt, repeat=repeat, wall_s=wall,
                            csv_sha256=sha(raw), **observations(raw, spec)))
    gate = validate(records, prior)
    write_json(out / "summary.json", dict(
        plan_sha256_lf=sha((out / "plan.json").read_bytes().replace(b"\r\n", b"\n")), records=records, gate=gate))
    (out / "report.md").write_text(report(records, gate), encoding="utf-8")
    verify(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="Create fresh headless physics runs")
    group.add_argument("--verify", type=Path, help="Check recorded results with standard Python")
    group.add_argument("--trial", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.trial:
        from motion_trials import CASES, trial
        profile, step, scratch = args.trial
        spec = read_json(ORIGINAL)
        CASES["challenge"] = (spec["speed_mps"], 1 / spec["radius_m"])
        trial(profile, float(step), "challenge", Path(scratch), spec["steer_damping_nm_s_per_rad"])
    elif args.out:
        run(args.out)
    else:
        verify(args.verify)


if __name__ == "__main__":
    main()
