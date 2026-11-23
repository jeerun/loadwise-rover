"""Run the scout interference study on the owner's QNX guest.

Each run replays the 2,900 recorded requests of one native scout trial on the guest, one per 10 ms
timer release, while one kind of interference is applied. The guest script prints everything the run
produced. This program stores that text unchanged and derives the run summary from it.

    python runtime/scout_interference.py --owner-config CONFIG                 the registered series
    python runtime/scout_interference.py --owner-config CONFIG --pilot NAME    one unrecorded trial of a condition
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.build_scout import SERVICE_SOURCES, TOOLS
from runtime.check_scout_interference import (BLOCKS, CONDITIONS, SOURCE_TRIAL, STUDY, audit, packed, run_folder, session, sha,
                                               summarise, ticks_csv)
from runtime.takeover_qnx import live_target, safe_error
from scripts.provenance import source_sha256

SCRIPT = ROOT / "runtime/scout_interference.sh"
BINARIES = ("scout_balance", *TOOLS)


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def checked_build(bundle):
    build = json.loads((bundle / "scout-build.json").read_bytes())
    digests = dict(scout_balance=build["binary_sha256"], **build.get("tools_sha256", {}))
    if (build["target"] != "gcc_ntox86_64" or "-ffp-contract=off" not in build["flags"]
            or build.get("service_source_lf_sha256") != {name: source_sha256(ROOT / name) for name in SERVICE_SOURCES}
            or digests != {name: sha(bundle / name) for name in BINARIES}):
        raise ValueError("Build receipt does not match the QNX binaries and the current sources")
    return build, digests


def deploy(target, bundle, digests, data):
    """Upload to a fresh guest directory, read every executable back and compare digests before anything runs."""
    remote = "/tmp/lwstudy-" + secrets.token_hex(8)
    scp = ["scp", "-q", "-B", *target.options, "-P", target.port]
    subprocess.run(target.ssh("umask 077 && mkdir " + remote), capture_output=True, check=True, timeout=20)
    with tempfile.TemporaryDirectory(prefix="lw-study-") as scratch:
        scratch = Path(scratch)
        (scratch / "session.txt").write_bytes(data)
        files = [str((bundle / name).resolve()) for name in BINARIES] + [str(scratch / "session.txt"), str(SCRIPT)]
        subprocess.run([*scp, *files, target.destination + ":" + remote + "/"], capture_output=True, check=True, timeout=90)
        back = scratch / "back"
        back.mkdir()
        sources = [target.destination + ":" + remote + "/" + name for name in BINARIES]
        subprocess.run([*scp, *sources, str(back)], capture_output=True, check=True, timeout=90)
        deployed = {name: sha(back / name) for name in BINARIES}
    if deployed != digests:
        raise ValueError("A round-tripped target executable differs from the build")
    subprocess.run(target.ssh("chmod 700 " + " ".join(remote + "/" + name for name in BINARIES)), capture_output=True, check=True, timeout=20)
    return remote, deployed


def guest_run(target, remote, condition):
    done = subprocess.run(target.ssh(f"cd {remote} && sh ./scout_interference.sh {condition}"), capture_output=True, timeout=150,
                          stdin=subprocess.DEVNULL)
    text = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    return text.replace(target.destination, "<guest>").replace(target.destination.split("@")[-1], "<guest>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, default=ROOT / "build/gcc_ntox86_64")
    parser.add_argument("--proof", type=Path, default=ROOT / "results/qnx_native/trial04/proof.json")
    parser.add_argument("--pilot", choices=CONDITIONS, help="Run one condition once and print its summary. Nothing is stored.")
    args = parser.parse_args()
    build, digests = checked_build(args.bundle)
    data, expected = session()
    target, _ = live_target(args.owner_config, args.proof)
    remote, deployed = deploy(target, args.bundle, digests, data)
    try:
        if args.pilot:
            text = guest_run(target, remote, args.pilot)
            print(json.dumps(summarise(text, expected), indent=1))
            return
        plan_path = STUDY / "plan.json"
        plan = json.loads(plan_path.read_bytes())
        if tuple(plan["conditions"]) != CONDITIONS or plan["blocks"] != BLOCKS or plan["source_trial"] != SOURCE_TRIAL:
            raise ValueError("The registered plan and this program disagree")
        order = 0
        for block in range(1, BLOCKS + 1):
            for condition in CONDITIONS:
                order += 1
                folder = run_folder(block, condition)
                folder.mkdir(parents=True, exist_ok=False)   # A run is never overwritten.
                started = utc()
                text = guest_run(target, remote, condition)
                finished = utc()
                (folder / "guest.txt.gz").write_bytes(packed(text.encode("utf-8")))
                record = dict(schema="loadwise-scout-interference-run/1", block=block, condition=condition, order=order,
                              started_utc=started, finished_utc=finished, plan_sha256=sha(plan_path),
                              guest_identity=target.proof["guest_identity"], proof_sha256=sha(args.proof),
                              build={key: build[key] for key in ("compiler_version", "flags", "target", "service_source_lf_sha256",
                                                                 "binary_sha256", "tools_sha256")},
                              deployed_sha256=deployed, script_lf_sha256=source_sha256(SCRIPT), source_trial=SOURCE_TRIAL,
                              session_sha256=hashlib.sha256(data).hexdigest(),
                              clocks=["guest CLOCK_MONOTONIC for releases, wake-up and command times",
                                      "guest ClockCycles for the message-passing exchange",
                                      "host UTC only for the order of runs"])
                try:
                    record["summary"] = summarise(text, expected)
                    (folder / "ticks.csv.gz").write_bytes(packed(ticks_csv(text)))
                    record["artifact_sha256"] = {name: sha(folder / name) for name in ("guest.txt.gz", "ticks.csv.gz")}
                    record["status"] = "completed"
                except Exception as error:   # The raw text stays. A run that cannot be read is kept as failed.
                    record.update(status="failed", error=safe_error(error))
                (folder / "run.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
                ready = record.get("summary", {}).get("command_ready_ns", {})
                print(f"{order:2d} block {block} {condition:15s} {record['status']} replies {record.get('summary', {}).get('replies')} "
                      f"command ready p50 {ready.get('p50', 0) / 1e6:.3f} ms max {ready.get('max', 0) / 1e6:.1f} ms", flush=True)
        (STUDY / "audit.json").write_text(json.dumps(audit(), indent=2) + "\n", encoding="utf-8", newline="\n")
    finally:
        subprocess.run(target.ssh("slay -f scout_statusd scout_probe scout_balance 2>/dev/null; rm -rf " + remote), capture_output=True, timeout=30)


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError, OSError) as exc:
        sys.exit(safe_error(exc))
