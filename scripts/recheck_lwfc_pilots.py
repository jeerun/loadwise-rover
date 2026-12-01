"""Re-check retained LWFC guest runs with a host replay build, on copies of the recorded runs (no guest).

Two kinds of retained run folder are re-checked the same way:
- pilots (the default): results/lwfc/pilots/<id>/, copied to build/ci-lwfc/<id>/;
- registered runs (--registered): results/lwfc/<id>/, whose run.json purpose is "registered guest run", copied to
  build/ci-lwfc-registered/<id>/.
check_lwfc.py writes check.json into the folder it checks, so runtime/lwfc/check_lwfc.py checks the copy. The retained
folders are only read, and the script fails if the digest of any retained file changed during the re-check. The replay
needs a host build of the core the runs ran: by default build/lwfc-host (`python runtime/lwfc/build_lwfc.py --host`),
or the folder named by --host-build: build/lwfc-host-68bddd6 from `python runtime/lwfc/build_lwfc.py --replay-core
results/lwfc/replay-cores/68bddd6` for the build-D pilots, build/lwfc-host-8a62ad5 from `--replay-core
results/lwfc/replay-cores/8a62ad5` for the registered runs.

A pilot is accepted when the checker's verdict is PASS. One other outcome is accepted, and it is printed as such: a
pilot of a superseded draft of its shift. The 2026-11-28 pilots ran shift files whose title and status wording was
corrected before registration, so results/lwfc/plan.json now binds newer digests and the checker fails `registration`
for them. Such a run is accepted only when all of these hold:
- `registration` is the only failing check and the runner status is completed;
- the copy's shift.json digest is listed for its shift in plan.json `superseded_draft_sha256`;
- that shift.json equals the current shift file apart from its "title" and "status" strings;
- the run lasted the shift's full duration, and a fault run's faults.json digest is the one plan.json binds now;
- the pilot's retained check.json, as recorded, is PASS for the same shift digest.
Anything else fails.

A registered run must reproduce its retained check.json, whatever that verdict was. It is accepted only when all of
these hold:
- the verdict is the recorded one: a registered run that newly passes or newly fails is rejected (batch-1 gw-kill must
  FAIL again);
- the failing checks, every path in check.json whose "ok" is false, are the recorded ones;
- the whole check.json equals the recorded one field by field, except the fields in LEGITIMATE, which differ between
  two checks of the same files: when the checker ran, and where and which host build replayed the journal. Every
  field that differs is printed, with its reason; any other difference rejects the run;
- registration: a registered guest run that started after plan.json registered_utc, with the shift and fault digests
  plan.json binds, the shift's full duration and the registered ELF digests, local and after the guest round trip;
- provenance: the replay provenance is ok, controller/qnx-build.json is the build receipt plan.json registers, its
  core digests equal those of the host build, and the replay executable is the one the host build receipt records;
- the retained files match run.json files_sha256, and each fetched guest file the digest run.json records for it.
--registered --require-all also fails unless the runs named are every registered run folder in results/lwfc/.

--negative also tampers with copies of the named runs (check_lwfc.py --negative); every tampered copy must fail the
check that covers it. For a registered run the cases must include the registration ones: a controller build the plan
does not bind, and a run started before the registration.

usage: python -m scripts.recheck_lwfc_pilots [--host-build build/lwfc-host-68bddd6] dev-07494b dev-504ed3 ...
       [--negative dev-504ed3]
       python -m scripts.recheck_lwfc_pilots --registered [--require-all] --host-build build/lwfc-host-8a62ad5
       shift-a-20261201t124203z ... [--negative shift-a-20261201t124203z]
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
PILOTS = Path("results/lwfc/pilots")
REGISTERED = Path("results/lwfc")
PLAN = Path("results/lwfc/plan.json")
OUT = Path("build/ci-lwfc")
OUT_REGISTERED = Path("build/ci-lwfc-registered")
WORDING = ("title", "status")
PURPOSE = "registered guest run"
# The only check.json fields that may differ between the recorded check of a registered run and its re-check of the
# same files, and why. Everything else, measured values included, must be equal.
LEGITIMATE = {
    "checked_utc": "when the checker ran (the checking host's UTC wall clock)",
    "checks.replay.executable": "where the host replay build is; the recorded checks used build/lwfc-host from --host",
    "checks.replay.executable_sha256": "the bytes of that host build of the same core sources. They depend on the "
                                       "compiler, its flags and the platform, and a Windows build changes them on "
                                       "every link, because the linker writes the link time into the executable, so "
                                       "the recorded digest cannot be reproduced. It must equal the output digest "
                                       "that the replay build's own build.json records, and the provenance fields, "
                                       "which tie the build to the run's core, must stay equal",
}
REGISTRATION_NEGATIVES = ("a controller build the plan does not bind", "a run started before the registration")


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


# ---- registered runs ---------------------------------------------------------------------------------------------
def flatten(node, path="", out=None):
    """{dotted path: canonical JSON text} of every leaf; an empty object or list is a leaf, so it cannot vanish."""
    out = {} if out is None else out
    if isinstance(node, dict) and node:
        for key, value in node.items():
            flatten(value, f"{path}.{key}" if path else key, out)
    elif isinstance(node, list) and node:
        for i, value in enumerate(node):
            flatten(value, f"{path}[{i}]", out)
    else:
        out[path] = json.dumps(node, sort_keys=True)  # 5 and 5.0, or 1 and true, stay different
    return out


def differences(recorded, rechecked):
    """[(path, recorded text or None, re-checked text or None)] for every leaf that differs or exists on one side only."""
    a, b = flatten(recorded), flatten(rechecked)
    return [(path, a.get(path), b.get(path)) for path in sorted(set(a) | set(b)) if a.get(path) != b.get(path)]


def _failing(node, path=""):
    """(path, object) of every object in a check.json whose "ok" is false: a check, or a measure inside one."""
    if isinstance(node, dict):
        if path and node.get("ok") is False:
            yield path, node
        for key, value in node.items():
            yield from _failing(value, f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _failing(value, f"{path}[{i}]")


def failing_checks(doc):
    return sorted(path for path, _ in _failing(doc))


def failing_measures(doc):
    """'path: key value, ...' of each failing object that holds no failing object itself: its measured values."""
    found = list(_failing(doc))
    lines = []
    for path, node in found:
        if any(other.startswith((path + ".", path + "[")) for other, _ in found):
            continue
        values = ", ".join(f"{k} {json.dumps(v)}" for k, v in node.items() if k != "ok" and not isinstance(v, (dict, list)))
        lines.append(f"{path}: {values}")
    return sorted(lines)


def core_digests(sources):
    """The portable core: the files directly in include/lwfc/ (what check_lwfc.py's replay provenance compares)."""
    return {k: v for k, v in sources.items() if k.startswith("include/lwfc/") and "/" not in k[len("include/lwfc/"):]}


def registered_runs(root=ROOT):
    """Ids of the folders in results/lwfc/ whose run.json says they are registered guest runs."""
    return sorted(p.parent.name for p in (Path(root) / REGISTERED).glob("*/run.json") if read_json(p).get("purpose") == PURPOSE)


def intact(retained):
    """Problems of a retained run folder against the digests its runner recorded in run.json."""
    retained = Path(retained)
    receipt = read_json(retained / "run.json")
    listed = receipt.get("files_sha256") or {}
    problems = [] if listed else ["run.json lists no files_sha256"]
    for p in sorted(retained.rglob("*")):
        name = p.relative_to(retained).as_posix()
        if not p.is_file() or name in ("run.json", "check.json"):
            continue
        if name not in listed:
            problems.append(f"{name} is not listed in run.json files_sha256")
        elif sha256(p) != listed[name]:
            problems.append(f"{name} does not match run.json files_sha256")
    problems += [f"{name} is listed in run.json files_sha256 but missing" for name in listed if not (retained / name).is_file()]
    for name, rec in ((receipt.get("controller") or {}).get("guest_files") or {}).items():
        stored = retained / "controller" / "guest" / rec.get("stored_as", name)
        data = stored.read_bytes() if stored.is_file() else None
        if data is not None and stored.suffix == ".gz":
            data = gzip.decompress(data)
        if data is None or hashlib.sha256(data).hexdigest() != rec.get("sha256"):
            problems.append(f"controller/guest/{stored.name} does not hold the guest's {name} as run.json records it")
    return problems


def assess_registered(rechecked, retained, plan, host_build):
    """Return (accepted, how, problems, explained) for the re-check of a copy of a registered run: rechecked is the
    check.json the checker wrote into the copy, retained the registered run folder, host_build the replay build."""
    retained, host_build = Path(retained), Path(host_build)
    recorded_path = retained / "check.json"
    if not recorded_path.is_file():
        return False, "FAIL", ["the registered run has no retained check.json"], []
    recorded = read_json(recorded_path)
    problems, explained = [], []
    was, now = recorded.get("verdict"), rechecked.get("verdict")
    if now != was:
        problems.append(f"verdict {now}, recorded {was}: the registered run newly {'passes' if now == 'PASS' else 'fails'}")
    failing, recorded_failing = failing_checks(rechecked), failing_checks(recorded)
    if failing != recorded_failing:
        problems.append(f"failing checks {', '.join(failing) or 'none'}; recorded {', '.join(recorded_failing) or 'none'}")
    for path, old, new in differences(recorded, rechecked):
        if path in LEGITIMATE:
            explained.append((path, old, new, LEGITIMATE[path]))
        else:
            problems.append(f"{path}: recorded {old if old is not None else '(absent)'}, re-check {new if new is not None else '(absent)'}")
    checks = rechecked.get("checks") or {}
    reg, build = checks.get("registration") or {}, plan.get("registered_build") or {}
    elf = build.get("elf_sha256") or {}
    if reg.get("purpose") != PURPOSE:
        problems.append(f"registration: purpose {reg.get('purpose')!r} is not {PURPOSE!r}")
    if reg.get("bound_by_plan_digest") is not True:
        problems.append(f"registration: {reg.get('shift')} is not a shift plan.json binds")
    if not plan.get("registered_utc") or reg.get("plan_registered_utc") != plan.get("registered_utc"):
        problems.append(f"registration: the check saw registered_utc {reg.get('plan_registered_utc')}, plan.json has {plan.get('registered_utc')}")
    if reg.get("started_after_registration") is not True:
        problems.append("registration: the run did not start after plan.json registered_utc")
    rb = reg.get("registered_build") or {}
    if not elf or rb.get("ok") is not True or rb.get("binaries") != len(elf):
        problems.append(f"registration: the run's ELFs are not the {len(elf)} of plan.json registered_build (differing {rb.get('differing')})")
    if reg.get("ok") is not True:
        problems.append("registration: the check failed (shift or fault digest, duration, start or build)")
    replay = checks.get("replay") or {}
    if (replay.get("provenance") or {}).get("ok") is not True:
        problems.append("replay provenance: the host build's core is not the one the run's controller was built from")
    receipt = retained / "controller" / "qnx-build.json"
    host_receipt = read_json(host_build / "build.json") if (host_build / "build.json").is_file() else {}
    if not receipt.is_file() or sha256(receipt) != build.get("build_receipt_sha256"):
        problems.append("controller/qnx-build.json is not the build receipt plan.json registered_build names")
    else:
        guest, host = core_digests(read_json(receipt).get("source_sha256_lf") or {}), core_digests(host_receipt.get("source_sha256_lf") or {})
        if not guest or guest != host:
            differ = sorted(k for k in set(guest) | set(host) if guest.get(k) != host.get(k))
            problems.append(f"the host build's core differs from the registered build receipt's: {', '.join(differ) or 'no core files'}")
    exe = replay.get("executable") or ""
    if not exe or replay.get("executable_sha256") != (host_receipt.get("output_sha256") or {}).get(Path(exe).name):
        problems.append(f"the replay executable {exe or '(none)'} is not the one {host_build.name}/build.json records")
    problems += intact(retained)
    if problems:
        return False, "FAIL", problems, explained
    how = f"{now} as recorded" + (f", failing {', '.join(failing)}" if failing else "")
    how += f"; registered build, start after registration and provenance ok; {len(explained)} fields differ, each explained"
    return True, how, [], explained


def digests(folder):
    return {p.relative_to(folder).as_posix(): sha256(p) for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def main(argv=None, root=None, checker=None):
    """root and checker exist for the unit tests; by default the repository and runtime/lwfc/check_lwfc.py."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", help="pilot ids under results/lwfc/pilots/, or with --registered run ids under results/lwfc/")
    parser.add_argument("--registered", action="store_true",
                        help="the runs are registered runs under results/lwfc/; each must reproduce its retained check.json")
    parser.add_argument("--require-all", action="store_true",
                        help="with --registered: fail unless the runs named are every registered run folder in results/lwfc/")
    parser.add_argument("--negative", action="append", default=[], metavar="RUN",
                        help="also tamper with copies of this run; each copy must fail (repeatable)")
    parser.add_argument("--host-build", metavar="DIR",
                        help="replay with this host build folder (relative to the repository) instead of build/lwfc-host")
    args = parser.parse_args(argv)
    if args.require_all and not args.registered:
        parser.error("--require-all needs --registered")
    root = ROOT if root is None else Path(root)
    if checker is None:
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from runtime.lwfc import check_lwfc as checker

    if args.host_build:
        checker.HOST_BUILD = root / args.host_build
        print(f"replay build: {args.host_build}")
    source, out = (REGISTERED, root / OUT_REGISTERED) if args.registered else (PILOTS, root / OUT)
    plan = read_json(root / PLAN)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    failures = 0
    before, why = {}, {}
    for run in args.runs:
        retained = root / source / run
        receipt = read_json(retained / "run.json") if (retained / "run.json").is_file() else None
        if receipt is None or (args.registered and receipt.get("purpose") != PURPOSE):
            what = f"a registered run folder (run.json purpose {PURPOSE!r})" if args.registered else "a retained run_shift.py pilot folder"
            print(f"RECHECK FAIL {run}: not {what}")
            failures += 1
            continue
        before[run] = digests(retained)
        copy = out / run
        shutil.copytree(retained, copy)
        result = checker.check(copy)
        print(checker.summary_text(result))
        if args.registered:
            rechecked = read_json(copy / "check.json")  # as written, so it compares with the retained file as JSON
            accepted, how, problems, explained = assess_registered(rechecked, retained, plan, checker.HOST_BUILD)
        else:
            (accepted, how, problems), explained = assess(result, copy, retained, plan, root), []
        print(f"RECHECK {'PASS' if accepted else 'FAIL'} {run}: {how}")
        if args.registered:
            for line in failing_measures(rechecked):
                print(f"  failing{' as recorded' if accepted else ''}: {line}")
        for path, old, new, reason in explained:
            print(f"  differs: {path}: recorded {old}, re-check {new}")
            why[path] = reason
        for problem in problems:
            print(f"  - {problem}")
        failures += not accepted
    if why:
        print("Fields that differ from a recorded check.json, and why they may (no other field may differ):")
        for path, reason in why.items():
            print(f"  {path}: {reason}")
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
        missing = [t for t in REGISTRATION_NEGATIVES if t not in {c["case"] for c in cases}] if args.registered else []
        ok = bool(cases) and rejected == len(cases) and not missing
        print(f"NEGATIVE {'PASS' if ok else 'FAIL'} {run}: {rejected} of {len(cases)} tampered copies rejected"
              + (f"; registration cases missing: {', '.join(missing)}" if missing else ""))
        failures += not ok
    if args.require_all:
        every = registered_runs(root)
        unnamed = sorted(set(every) - set(args.runs))
        print(f"REQUIRE-ALL {'FAIL' if unnamed else 'PASS'}: {len(every) - len(unnamed)} of {len(every)} registered run "
              f"folders in results/lwfc/ named" + (f"; not named: {', '.join(unnamed)}" if unnamed else ""))
        failures += bool(unnamed)
    changed = [run for run, digest in before.items() if digests(root / source / run) != digest]
    print(f"RETAINED {'FAIL' if changed else 'PASS'}: {len(before) - len(changed)} of {len(before)} retained folders "
          f"unchanged by the re-check" + (f"; changed: {', '.join(changed)}" if changed else ""))
    failures += len(changed)
    kind = "registered runs" if args.registered else "pilots"
    print(f"{len(args.runs)} {kind} re-checked, {len(args.negative)} negative sets, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
