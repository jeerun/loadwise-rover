"""Run the registered runs of the arm study in their registered order, one fresh process per run.

    python runtime/scout_arm_series.py host
    python runtime/scout_arm_series.py qnx --owner-config <operator-local.json>

A run that already has its record is skipped, so the series can be resumed. A run that fails leaves a
record under results/scout-arm/failures and stops the series: nothing is retried silently. Raw
recordings go to build/scout-arm/raw, outside the repository.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_scout_arm import PLAN, STUDY, host_runs, keeps_recording, native_folder, native_runs, outcome, retain_host
from runtime.target_proof import utc

RAW = ROOT / "build/scout-arm/raw"


def failure(name, detail):
    folder = STUDY / "failures"
    folder.mkdir(exist_ok=True)
    stamp = utc()
    (folder / f"{name}-{stamp[:19].replace(':', '')}.json").write_bytes(
        (json.dumps(dict(schema="loadwise-scout-arm-failure/1", run=name, utc=stamp, **detail), indent=1) + "\n").encode("utf-8"))
    sys.exit(f"{name} failed: {detail['error']}. The series stops here.")


def host(only):
    for name, direction, policy, step, repeat in host_runs():
        if (only and name not in only) or (STUDY / "host" / name).exists():
            continue
        raw = RAW / ("host-" + name)
        if raw.exists():
            failure(name, dict(error="a raw recording of this run exists without a kept record", raw=raw.relative_to(ROOT).as_posix()))
        began = time.monotonic()
        done = subprocess.run([sys.executable, "gazebo_bridge/scout_arm_trial.py", "--out", str(raw), "--mode", policy, "--direction", direction,
                               "--step", str(step), "--plan", str(PLAN)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if done.returncode != 0 or not (raw / "combined.json").is_file():
            failure(name, dict(error="the trial process ended without a recording", exit_code=done.returncode))
        try:
            summary = retain_host(raw, name, keeps_recording(step, repeat))
        except Exception as error:
            failure(name, dict(error=f"{type(error).__name__}: {error}", raw=raw.relative_to(ROOT).as_posix()))
        row = outcome(summary)
        print(f"{name:26s} wall {time.monotonic() - began:5.1f} s  carried {row['carried']!s:5} settled {row['settled_s']} righted {row['upright_hold_s']} "
              f"held {row['held_at_end']!s:5} floor {row['specimen_first_floor_contact_s']}", flush=True)


def qnx(only, owner_config):
    for direction, policy, step in native_runs():
        folder = native_folder(direction, policy, step)
        name = folder.relative_to(STUDY / "native").as_posix()
        if only and name not in only:
            continue
        if folder.exists():
            record = json.loads((folder / "native.json").read_bytes())
            if record["status"] != "completed":
                sys.exit(f"{name} has a record with status {record['status']}. Decide what to do with it before the series continues.")
            continue
        began = time.monotonic()
        done = subprocess.run([sys.executable, "runtime/scout_arm_qnx.py", "--owner-config", str(owner_config), "--mode", policy,
                               "--direction", direction, "--step", str(step), "--raw", str(RAW)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if done.returncode != 0:
            # The adapter prints a scrubbed message. The guest address never reaches this log.
            sys.exit(f"{name} failed: {done.stderr.decode('utf-8', 'replace').strip()[-300:]}. Its record stays in place.")
        print(f"{name:20s} wall {time.monotonic() - began:5.1f} s  {done.stdout.decode('ascii', 'replace').strip().splitlines()[-1]}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("series", choices=("host", "qnx"))
    parser.add_argument("--owner-config", type=Path, help="Private target description of the QNX guest. Needed for the qnx series.")
    parser.add_argument("--only", nargs="*", default=[], help="Run only these runs, by folder name.")
    options = parser.parse_args()
    if not PLAN.is_file():
        sys.exit("Register the plan first: results/scout-arm/plan.json")
    if options.series == "host":
        host(set(options.only))
    elif options.owner_config is None:
        parser.error("--owner-config is required for the qnx series")
    else:
        qnx(set(options.only), options.owner_config)
