"""The registered LWFC guest runs and their batches, read only from the run folders under results/lwfc/.

A registered run is a folder results/lwfc/<run>/ whose run.json names the purpose "registered guest run" and whose
check.json (runtime/lwfc/check_lwfc.py) confirms the registration: the shift bound by the plan digest, a start after
plan.json registered_utc and the registered ELFs. plan.json registers one shift-a run and one run per fault case; a
batch is that set of runs, taken in the order the runs started. Every figure comes from these files. The only text
that does not is CAUSES, the cause the project recorded for a failed registered run; it carries no figures.

  python -m operator_ui.lwfc_registered     print the batches
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Recorded causes of failed registered runs (by run id); kept with the result, never in place of it.
CAUSES = {
    "shift-f-gw-kill-20261201t122530z": "a host-timestamp tie on batch 1's coarse runner clock: replies after the new "
                                        "lwfc_gw's READY carried READY's timestamp",
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def failures(check):
    """Each failed check, and for the fault check each failed expectation with its recorded figures."""
    out = []
    for name, result in check["checks"].items():
        if result.get("ok", True):
            continue
        expect = {k: v for k, v in (result.get("expect") or {}).items() if isinstance(v, dict) and not v.get("ok", True)}
        if not expect:
            out.append(dict(check=name))
        for key, value in expect.items():
            out.append(dict(check=name, expectation=key, **{k: v for k, v in value.items() if k != "ok"}))
    return out


def registered_runs(root=ROOT):
    plan = json.loads((root / "results/lwfc/plan.json").read_bytes())
    need(plan.get("registered_utc"), "results/lwfc/plan.json is not registered")
    runs = []
    for folder in sorted(p for p in (root / "results/lwfc").iterdir() if p.is_dir()):
        if not (folder / "run.json").is_file() or not (folder / "check.json").is_file():
            continue
        run = json.loads((folder / "run.json").read_bytes())
        if run.get("purpose") != "registered guest run":
            continue
        check = json.loads((folder / "check.json").read_bytes())
        registration = check["checks"].get("registration", {})
        need(registration.get("ok") and registration.get("started_after_registration")
             and registration.get("plan_registered_utc") == plan["registered_utc"]
             and check["run_id"] == run["run_id"] == folder.name and run["mode"] == check["mode"] == "qnx-guest",
             f"{folder.name}: check.json does not confirm the registration")
        fault = run.get("fault")
        runs.append(dict(run=run["run_id"], folder=folder.relative_to(root).as_posix(),
                         case=fault["id"] if fault else run["shift"]["id"], started_utc=run["started_utc"],
                         finished_utc=run["finished_utc"], verdict=check["verdict"], clock=run.get("host_clock"),
                         failed=failures(check), cause=CAUSES.get(run["run_id"])))
    return plan, sorted(runs, key=lambda r: (r["started_utc"], r["run"]))


def batches(root=ROOT):
    plan, runs = registered_runs(root)
    cases = [r["id"] for r in plan["runs"] if r["id"] != "faults"] + list(next(r for r in plan["runs"] if r["id"] == "faults")["cases"])
    need(len(runs) % len(cases) == 0, f"{len(runs)} registered runs are not whole batches of {len(cases)}")
    out = []
    for start in range(0, len(runs), len(cases)):
        group = runs[start:start + len(cases)]
        need(sorted(r["case"] for r in group) == sorted(cases), f"registered batch {len(out) + 1} does not hold each planned run once")
        clocks = {json.dumps(r["clock"], sort_keys=True) for r in group}
        need(len(clocks) == 1, f"registered batch {len(out) + 1} mixes runner clocks")
        need(all(not r["failed"] for r in group if r["verdict"] == "PASS"), "a PASS run with a failed check")
        out.append(dict(number=len(out) + 1, runs=group, passed=sum(r["verdict"] == "PASS" for r in group), total=len(group),
                        clock=group[0]["clock"], started_utc=group[0]["started_utc"], finished_utc=group[-1]["finished_utc"]))
    return out


def clock_text(clock):
    if not clock:
        return "runner clock not recorded"
    return "runner clock %s, %g s resolution" % (clock["implementation"], clock["resolution_s"])


def failure_text(run):
    parts = []
    for f in run["failed"]:
        if "measured_ms" in f and "limit_ms" in f:
            text = "%s measured %g ms against a %g ms limit" % (f["expectation"], f["measured_ms"], f["limit_ms"])
            if "replies_after_kill_before_ready" in f:
                text += ", with %d replies counted between the kill and the new process's READY" % f["replies_after_kill_before_ready"]
            parts.append(text)
        else:
            parts.append(f.get("expectation") or f["check"])
    text = "%s %s: %s" % (run["case"], run["verdict"], "; ".join(parts) or "see check.json")
    return text + (" (cause: " + run["cause"] + ")" if run["cause"] else "")


def summary(found=None):
    """One sentence per batch, each with its verdicts and, for a failed run, the failed measure and its cause."""
    found = batches() if found is None else found
    lines = []
    for b in found:
        text = "Batch %d (%s to %s UTC, %s): %d of %d runs PASS" % (b["number"], b["started_utc"][11:16], b["finished_utc"][11:16],
                                                                   clock_text(b["clock"]), b["passed"], b["total"])
        failed = [failure_text(r) for r in b["runs"] if r["verdict"] != "PASS"]
        lines.append(text + ("; " + "; ".join(failed) if failed else "") + ".")
    return lines


def batch_of(run_id, found=None):
    found = batches() if found is None else found
    return next((b for b in found if any(r["run"] == run_id for r in b["runs"])), None)


if __name__ == "__main__":
    for line in summary():
        print(line)
