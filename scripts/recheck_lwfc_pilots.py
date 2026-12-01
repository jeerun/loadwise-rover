"""Re-check retained LWFC guest pilots with the host replay build, on copies of the recorded runs (no guest).

Each named run folder under results/lwfc/pilots/ is copied to build/ci-lwfc/<id>/, because check_lwfc.py writes
check.json into the folder it checks, and runtime/lwfc/check_lwfc.py checks the copy. The retained folders are only
read. The replay needs a host build of the core the pilots ran: by default build/lwfc-host (`python
runtime/lwfc/build_lwfc.py --host`), or the folder named by --host-build, e.g. build/lwfc-host-68bddd6 from `python
runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6` for the build-D pilots.

A run is accepted when the checker's verdict is PASS. One other outcome is accepted, and it is printed as such: a
pilot of a superseded draft of its shift. The 2026-11-28 pilots ran shift files whose title and status wording was
corrected before registration, so results/lwfc/plan.json now binds newer digests and the checker fails `registration`
for them. Such a run is accepted only when all of these hold:
- `registration` is the only failing check and the runner status is completed;
- the copy's shift.json digest is listed for its shift in plan.json `superseded_draft_sha256`;
- that shift.json equals the current shift file apart from its "title" and "status" strings;
- the run lasted the shift's full duration, and a fault run's faults.json digest is the one plan.json binds now;
- the pilot's retained check.json, as recorded, is PASS for the same shift digest.
Anything else fails. --negative also tampers with copies of the named runs (check_lwfc.py --negative); every
tampered copy must fail the check that covers it.

usage: python -m scripts.recheck_lwfc_pilots [--host-build build/lwfc-host-68bddd6] dev-07494b dev-504ed3 ...
       [--negative dev-504ed3]
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
PILOTS = Path("results/lwfc/pilots")
PLAN = Path("results/lwfc/plan.json")
OUT = Path("build/ci-lwfc")
WORDING = ("title", "status")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def without_wording(record):
    return {k: v for k, v in record.items() if k not in WORDING}


def assess(result, copy, retained, plan, root=ROOT):
    """Return (accepted, how, problems) for one checker result of a copy of a retained pilot."""
    if result.get("verdict") == "PASS":
        return True, "checker PASS", []
    checks = result.get("checks", {})
    failed = sorted(name for name, c in checks.items() if not c.get("ok"))
    problems = []
    if failed != ["registration"]:
        problems.append("failed checks: " + ", ".join(failed))
    if result.get("run_status") != "completed":
        problems.append(f"runner status {result.get('run_status')}")
    reg = checks.get("registration", {})
    path, digest = reg.get("shift"), reg.get("shift_sha256")
    if not path or not digest:
        return False, "FAIL", problems + ["the registration check names no shift digest"]
    if sha256(Path(copy) / "shift.json") != digest:
        problems.append("the copy's shift.json does not have the digest the checker reported")
    if digest not in (plan.get("superseded_draft_sha256") or {}).get(path, []):
        problems.append(f"shift digest {digest[:12]} is not a superseded draft of {path} in plan.json")
    current = Path(root) / path
    if not current.is_file():
        problems.append(f"{path} is missing")
    elif without_wording(read_json(current)) != without_wording(read_json(Path(copy) / "shift.json")):
        problems.append(f"shift.json differs from the current {path} beyond its title and status")
    if reg.get("duration_s") != reg.get("registered_duration_s"):
        problems.append(f"shortened run: {reg.get('duration_s')} s of {reg.get('registered_duration_s')} s")
    if "faults_sha256" in reg and reg["faults_sha256"] != plan.get("registered_sha256", {}).get("results/lwfc/faults.json"):
        problems.append(f"faults.json digest {str(reg['faults_sha256'])[:12]} is not the one plan.json binds")
    recorded_path = Path(retained) / "check.json"
    if not recorded_path.is_file():
        problems.append("the pilot has no retained check.json")
    else:
        recorded = read_json(recorded_path)
        if recorded.get("verdict") != "PASS":
            problems.append(f"the retained check.json verdict is {recorded.get('verdict')}")
        if recorded.get("checks", {}).get("registration", {}).get("shift_sha256") != digest:
            problems.append("the retained check.json names a different shift digest")
    if problems:
        return False, "FAIL", problems
    return True, (f"pilot of the superseded draft of {path} ({digest[:12]}), which differs from the current draft "
                  "only in its title and status; every other check ok"), []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", help="pilot ids under results/lwfc/pilots/")
    parser.add_argument("--negative", action="append", default=[], metavar="RUN",
                        help="also tamper with copies of this run; each copy must fail (repeatable)")
    parser.add_argument("--host-build", metavar="DIR",
                        help="replay with this host build folder (relative to the repository) instead of build/lwfc-host")
    args = parser.parse_args(argv)
    root = ROOT
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from runtime.lwfc import check_lwfc as checker

    if args.host_build:
        checker.HOST_BUILD = root / args.host_build
        print(f"replay build: {args.host_build}")

    plan = read_json(root / PLAN)
    out = root / OUT
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    failures = 0
    for run in args.runs:
        retained = root / PILOTS / run
        if not (retained / "run.json").is_file():
            print(f"RECHECK FAIL {run}: not a retained run_shift.py pilot folder")
            failures += 1
            continue
        copy = out / run
        shutil.copytree(retained, copy)
        result = checker.check(copy)
        print(checker.summary_text(result))
        accepted, how, problems = assess(result, copy, retained, plan, root)
        print(f"RECHECK {'PASS' if accepted else 'FAIL'} {run}: {how}")
        for problem in problems:
            print(f"  - {problem}")
        failures += not accepted
    for run in args.negative:
        copy = out / run
        if not copy.is_dir():
            print(f"NEGATIVE FAIL {run}: re-check it first (name it among the runs)")
            failures += 1
            continue
        cases = checker.negative(copy)
        for case in cases:
            print(f"  negative: {case['case']:<38} {'rejected' if case['ok'] else 'NOT REJECTED'} "
                  f"{case.get('failed_checks', case.get('error'))}")
        rejected = sum(1 for case in cases if case["ok"])
        print(f"NEGATIVE {'PASS' if cases and rejected == len(cases) else 'FAIL'} {run}: {rejected} of {len(cases)} tampered copies rejected")
        failures += not (cases and rejected == len(cases))
    print(f"{len(args.runs)} pilots re-checked, {len(args.negative)} negative sets, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
