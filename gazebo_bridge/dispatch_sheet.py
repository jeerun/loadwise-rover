"""Inspect an offline factory dispatch sheet and execute its registered native workcell trials."""
import argparse
import copy
import json
import math
from pathlib import Path
import secrets
import subprocess
import sys

from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from scripts.provenance import source_sha256

REGISTRY = ROOT / "operator_ui/mixed_dispatch.json"
EVIDENCE = ROOT / "results/endurance-v2"
QUALIFIED = {
    ("forklift", "pickup"): ("gazebo_bridge.mixed_floor", "Local pallet insertion and lift, truck x=14.35 to x=14.96 m on y=-0.62; QNX approves speed and steering."),
    ("endurance", "belt-arrival"): ("gazebo_bridge.outbound_dispatch", "Drive the loaded carrier from (23.35,1.50) to the belt approach at (29.20,1.50) m; QNX owns final motion approval."),
    ("endurance", "dock-arrival"): ("gazebo_bridge.outbound_dispatch", "Drive the loaded carrier from (23.35,1.50) to the staging approach at (39.60,1.50) m; QNX owns final motion approval."),
    ("scout", "maintenance"): ("gazebo_bridge.outbound_service", "Final empty-Scout approach from (35.70,0.20) to (35.70,-2.00) m inside the machine opening; QNX supplies both wheel torques."),
    ("endurance", "lift-station"): (
        "gazebo_bridge.floor_lift_trial",
        "Local terminal stage from the surveyed boarding gate (25.35,-2.80) m. QNX approves the wheels and hoist for a 950 mm shelf; cargo remains secured."),
}
CARRIER = {"belt-arrival": "outfeed", "dock-arrival": "shipping"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def document(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "Duplicate JSON field")
            result[key] = value
        return result

    require(len(raw) <= 128_000, "Sheet exceeds the export size limit")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=lambda v: require(False, "Non-finite JSON number"))


def references():
    expected = {}
    base = EVIDENCE / "outbound-dispatch"
    for key in ("outfeed", "shipping", "service"):
        folders = ([EVIDENCE / "outbound-service"] if key == "service"
                   else [*sorted((base / "attempts").glob(key + "-*")), base / key])
        expected[key] = []
        for path in folders:
            trial = read(path / "trial.json")
            report = read(path / "report.json") if key == "service" else None
            duration = (report["duration_s"] if report else
                        (len((path / "trace.csv").read_bytes().splitlines()) - 2) * read(path / "plan.json")["control_period_s"])
            expected[key].append(dict(run_id=trial["run_id"], reached_gate=report["status"] == "PASS" if report else trial["reached_pose_goal"],
                                      elapsed_s=round(duration, 6), source=path.relative_to(ROOT).as_posix(),
                                      poses_sha256=sha(path / "poses.json.gz"), native_sha256=sha(path / "native.json")))
    return expected


def finite_equal(a, b):
    return type(a) in (int, float) and math.isfinite(a) and abs(a-b) < 1e-8


def inspect(sheet):
    from operator_ui.dispatch_routes import choices

    spec = read(REGISTRY)
    require(isinstance(sheet, dict) and sheet.get("schema") == "loadwise-dispatch-sheet/1"
            and sheet.get("status") == "planned" and sheet.get("frame") == "factory metres, +X east, +Y north", "Wrong sheet schema, status or frame")
    require(sheet.get("dispatch_sha256") == source_sha256(REGISTRY) and
            sheet.get("layout_sha256") == sha(EVIDENCE / "portal-fleet/layout.json"), "Stale dispatch or surveyed layout")
    require(sheet.get("workcell_run") == read(EVIDENCE / "mixed-floor/trial.json")["run_id"], "Unexpected workcell registration")
    require(sheet.get("recorded_arrivals") == references(), "Historical run references differ from the registered archive")
    rows = sheet.get("assignments")
    require(isinstance(rows, list) and 0 < len(rows) <= len(spec["roles"]), "Select one to three distinct machines")
    machines, stations = set(), set()
    result = []
    for row in rows:
        require(isinstance(row, dict), "Unrecognized assignment")
        fields = {"machine", "destination", "routing", "gates", "xy_m", "metres"}
        if row.get("destination") in ("receiving", "lift-station"):
            fields |= {"shelf_level", "height_m"}
        require(set(row) == fields, "Unrecognized assignment fields")
        machine, job, routing = (row[k] for k in ("machine", "destination", "routing"))
        require(all(isinstance(s, str) for s in (machine, job, routing)) and machine in spec["roles"] and job in spec["stations"],
                "Unknown machine or station")
        require(machine not in machines and job not in stations, "Duplicate machine or destination")
        machines.add(machine); stations.add(job)
        require(spec["stations"][job]["kind"] in spec["roles"][machine]["station_types"], "Incompatible vehicle and station")
        variants = choices(spec, machine, job)
        require(routing in ("main", "south") and routing in variants, "Unavailable aisle or route")
        path = variants[routing]
        coords = row["xy_m"]
        require(row["gates"] == path["gates"] and isinstance(coords, list) and len(coords) == len(path["xy_m"])
                and all(isinstance(p, list) and len(p) == 2 and all(finite_equal(x, y) for x, y in zip(p, q))
                        for p, q in zip(coords, path["xy_m"])) and finite_equal(row["metres"], path["metres"]), "Geometry or distance differs from factory route")
        binding = QUALIFIED.get((machine, job)) if routing == "main" else None
        desc = ("The south bypass has no registered physical execution." if routing == "south"
                else "This vehicle/station pairing has no registered physical execution.")
        level_fields = {}
        if job == "receiving":
            level, height = row["shelf_level"], row["height_m"]
            require(level in ("low", "raised", "custom") and type(height) in (int, float) and math.isfinite(height)
                    and .001 <= height <= 4., "Invalid shelf selection")
            if level != "custom":
                measured = read(EVIDENCE / "shelf" / level / "trial.json")["shelf_top_m"]
                require(finite_equal(height, measured), "Selected shelf height differs from the registered fixture")
            desc = ("This height requires a new physical fixture." if level == "custom"
                    else "The separate post-dock shelf experiment is archived. This outbound sheet has no qualified route to that shelf.")
            level_fields = dict(shelf_level=level, height_m=height)
        if job == "lift-station":
            level, height = row["shelf_level"], row["height_m"]
            require(level in ("lift", "custom") and type(height) in (int, float) and math.isfinite(height)
                    and .315 <= height <= 1.015 and finite_equal(height*1000, round(height*1000)),
                    "Height outside the lift table range or millimetre resolution")
            require(level == "custom" or finite_equal(height,.950), "Nominal lift-station selection requires 950 mm")
            if level != "lift":
                binding = None
            desc = "Custom lift height requires a separate registered physical run."
            level_fields = dict(shelf_level=level, height_m=height)
        result.append(dict(machine=machine, destination=job, routing=routing, **path, **level_fields,
                           state="qualified" if binding else "planning-only", stage=binding[1] if binding else desc))
    return result


def selected(rows, machine):
    keep = [r for r in rows if machine is None or r["machine"] == machine]
    require(keep, "Selected machine is absent from this sheet")
    require(all(r["state"] == "qualified" for r in keep),
            "Planning-only assignments present. Select one eligible machine with --machine, or revise the sheet.")
    return keep


def write_json(path, value):
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    tmp.replace(path)


def physical(row, jobdir, *, seal=False):
    machine = row["machine"]
    if machine == "forklift":
        from gazebo_bridge.mixed_floor_check import source_evidence, validate
        source_evidence(jobdir, read(jobdir / "trial.json"), seal)
        audit = validate(jobdir)
        native_path = jobdir / "native-session/native.json"
        actual_dir = jobdir
        signed = audit["native_decisions"]
    elif row["destination"] == "lift-station":
        from gazebo_bridge.check_floor_lift import check
        audit = check(jobdir)
        native_path = jobdir / "native.json"
        actual_dir = jobdir
        signed = audit["commands"]
        require(audit["native_wheel_and_hoist_authority"] and finite_equal(audit["requested_height_m"],row["height_m"])
                and all(audit["gates"].values()), "Lift ran a different height or authority")
    elif machine == "scout":
        from gazebo_bridge.outbound_service_check import verify
        audit = verify(jobdir)
        native_path = jobdir / "native.json"
        actual_dir = jobdir
        signed = audit["native_wheel_decisions"]
    else:
        from gazebo_bridge.outbound_dispatch_check import one
        dest = CARRIER[row["destination"]]
        actual_dir = jobdir / dest
        trial = read(actual_dir / "trial.json")
        failed = not trial["reached_pose_goal"]
        audit = one(jobdir, read(jobdir / "plan.json"), read(jobdir / "layout.json"), dest,
                    failed_folder=actual_dir if failed else None)
        if failed:
            audit.update(status="FAILED_MISSION", source_dir=dest)
        native_path = actual_dir / "native.json"
        signed = audit["native_applied_samples"]
    status = audit.get("status", "PASS")
    native = read(native_path)
    require(native["guest_identity"]["system"] == "QNX" and native["guest_identity"]["release"] == "8.0.0"
            and native["run_id"] == audit["run_id"], "Runner lacks matching native evidence")
    trial = read(actual_dir / "trial.json")
    files = dict(trial=sha(actual_dir / "trial.json"), native=sha(native_path),
                 poses=sha(actual_dir / "poses.json.gz"), world=sha(actual_dir / "world.sdf"), trace=sha(actual_dir / "trace.csv"))
    return dict(machine=machine, destination=row["destination"], routing=row["routing"], stage=row["stage"], status=status,
                run_id=audit["run_id"], guest_identity=native["guest_identity"], applied_native_samples=signed, files_sha256=files, audit=audit)


def execute(sheet_path, jobs, owner, out):
    require(owner.is_file(), "Supply the private owner configuration of a verified QNX target")
    out.mkdir(parents=True, exist_ok=False)
    witness = out / "witness"
    witness.mkdir()
    summary = dict(schema="loadwise-dispatch-execution/1", batch_id="dispatch-" + secrets.token_hex(8),
                   sheet_sha256=sha(sheet_path), dispatch_sha256=source_sha256(REGISTRY),
                   selected_machines=[r["machine"] for r in jobs], status="in-progress", jobs=[])
    for row in jobs:
        name = row["machine"]
        jobdir = out / name
        module = QUALIFIED[(name, row["destination"])][0]
        args = [sys.executable, "-m", module, "--out", str(jobdir.resolve()), "--owner-config", str(owner.resolve())]
        if row["destination"] == "lift-station":
            args.extend(["--case","nominal"])
        elif row["destination"] in CARRIER:
            args.extend(["--destination", CARRIER[row["destination"]]])
        write_json(out / "receipt.json", summary)
        try:
            result = subprocess.run(args, cwd=ROOT)
            # A physically failed carrier run can have usable data including its applied host stop.
            job = physical(row, jobdir, seal=True)
            require(result.returncode == (0 if job["status"] == "PASS" else 1), "Runner status disagrees with physical outcome")
            actual = jobdir / CARRIER[row["destination"]] if row["destination"] in CARRIER else jobdir
            native = (actual / "native-session" if name == "forklift" else actual) / "native.json"
            for kind, path in (("trial", actual / "trial.json"), ("native", native)):
                (witness / f"{name}-{kind}.json").write_bytes(path.read_bytes())
        except (ValueError, OSError, KeyError, RuntimeError) as exc:
            summary["jobs"].append(dict(machine=name, destination=row["destination"], status="unverified", error=type(exc).__name__))
            summary["status"] = "interrupted"
            write_json(out / "receipt.json", summary)
            raise
        summary["jobs"].append(job)
        write_json(out / "receipt.json", summary)
    summary["status"] = "PASS" if all(j["status"] == "PASS" for j in summary["jobs"]) else "FAILED_MISSION"
    write_json(out / "receipt.json", summary)
    return summary


def verify_receipt(path, sheet, rows, receipt_path, raw=None):
    receipt = read(receipt_path)
    require(receipt["schema"] == "loadwise-dispatch-execution/1" and receipt["sheet_sha256"] == sha(path) and
            receipt["dispatch_sha256"] == sheet["dispatch_sha256"], "Receipt belongs to another sheet")
    jobs = receipt["jobs"]
    require(jobs and len(set(j["run_id"] for j in jobs)) == len(jobs) and len({j["machine"] for j in jobs}) == len(jobs), "Absent or reused physical session")
    require(receipt["selected_machines"] == [j["machine"] for j in jobs], "Missing selected execution")
    old_runs = {r["run_id"] for group in sheet["recorded_arrivals"].values() for r in group} | {sheet["workcell_run"]}
    lookup = {r["machine"]: r for r in rows}
    for j in jobs:
        entry = lookup[j["machine"]]
        require(entry["state"] == "qualified" and all(j[k] == entry[k] for k in ("destination", "routing", "stage")) and
                j["run_id"] == j["audit"]["run_id"] and j["run_id"] not in old_runs and j["guest_identity"]["system"] == "QNX" and
                j["guest_identity"]["release"] == "8.0.0" and j["applied_native_samples"] > 0 and
                all(len(d) == 64 and all(c in "0123456789abcdef" for c in d) for d in j["files_sha256"].values()) and
                j["files_sha256"]["trial"] == j["audit"]["trial_sha256"], "Invalid folded physical result")
        if raw is not None:
            require(j == physical(entry, raw / entry["machine"]), "Fresh independent audit disagrees with receipt")
        values = {}
        for kind in ("trial", "native"):
            witness = receipt_path.parent / "witness" / f"{entry['machine']}-{kind}.json"
            require(sha(witness) == j["files_sha256"][kind], "Changed compact "+kind+" witness")
            values[kind] = read(witness)
            require(values[kind]["run_id"] == j["run_id"], "Detached "+kind+" witness")
        require(values["native"]["guest_identity"] == j["guest_identity"], "Mismatched native identity")
        for key, filename in (("poses", "poses.json.gz"), ("world", "world.sdf"), ("trace", "trace.csv")):
            require(values["trial"]["files"][filename] == j["files_sha256"][key], "Changed raw artifact fingerprint")
        native, trial, audit = values["native"], values["trial"], j["audit"]
        count = j["applied_native_samples"]
        if entry["destination"] == "lift-station":
            require(trial["case"] == "nominal" and trial["files"]["native.json"] == j["files_sha256"]["native"]
                    and native["world_sha256"] == j["files_sha256"]["world"] and native["downloaded_guest_elf_sha256"] == native["build"]["elf_sha256"]
                    and finite_equal(audit["requested_height_m"],entry["height_m"]) and audit["native_wheel_and_hoist_authority"]
                    and count == trial["samples"] == audit["commands"] and all(audit["gates"].values()) and j["status"] == "PASS",
                    "Lift height, native authority or physical outcome changed")
        elif entry["machine"] == "endurance":
            require(trial["destination"] == CARRIER[entry["destination"]] and native["status"] == "passed"
                    and trial["files"]["native.json"] == j["files_sha256"]["native"] and
                    trial["reached_pose_goal"] == (j["status"] == "PASS") and count == audit["native_applied_samples"],
                    "Carrier destination, authority or physical outcome changed")
        elif entry["machine"] == "forklift":
            require(trial["producer"] == "qnx-lockstep" and native["status"] == "passed" and
                    trial["files"]["native-session/native.json"] == j["files_sha256"]["native"] and
                    native["response_count"] == count == audit["native_decisions"] and
                    j["status"] == audit["status"] and all(audit["gates"].values()), "Forklift native count or physical gates changed")
        else:
            require(native["trial_sha256"] == j["files_sha256"]["trial"] and native["status"] == "completed" and
                    native["build"]["world_sha256"] == j["files_sha256"]["world"] and
                    trial["wheel_owner"] == "QNX" and int(native["stats"]["ipc_samples"]) == count == audit["native_wheel_decisions"]
                    and j["status"] == audit["status"], "Scout native torque count, world or physical outcome changed")
    require(receipt["status"] == ("PASS" if all(j["status"] == "PASS" for j in jobs) else "FAILED_MISSION"), "Wrong batch completion status")
    return receipt


def negatives(sheet):
    from operator_ui.dispatch_routes import choices
    tests = (("dispatch_sha256", "0"*64), ("layout_sha256", "0"*64), ("workcell_run", "stale"))
    bad = []
    for field, value in tests:
        forged=copy.deepcopy(sheet); forged[field]=value; bad.append(forged)
    for field,value in (("destination","unknown"),("routing","side-door"),("gates",[]),("xy_m",[]),("metres",99999)):
        forged=copy.deepcopy(sheet);forged["assignments"][0][field]=value;bad.append(forged)
    forged=copy.deepcopy(sheet);forged["assignments"].append(forged["assignments"][0]);bad.append(forged)
    forged=copy.deepcopy(sheet);forged["assignments"][0].update(machine="scout",destination="pickup");bad.append(forged)
    for test in bad:
        try:inspect(test)
        except ValueError:continue
        raise ValueError("Accepted a modified sheet")
    # A geometrically valid south route remains a planning row, including for
    # the same machine and station as a registered main-aisle run.
    spec=read(REGISTRY)
    mixed=copy.deepcopy(sheet)
    mixed["assignments"]=[dict(machine="forklift",destination="pickup",routing="main",**choices(spec,"forklift","pickup")["main"]),
                          dict(machine="endurance",destination="belt-arrival",routing="south",**choices(spec,"endurance","belt-arrival")["south"])]
    rows=inspect(mixed)
    require(rows[1]["state"]=="planning-only" and selected(rows,"forklift")==rows[:1], "Incorrect explicit subset")
    for machine in (None,"endurance"):
        try:selected(rows,machine)
        except ValueError:continue
        raise ValueError("A south plan could start a physical job")
    shelf = copy.deepcopy(sheet)
    row = dict(machine="endurance", destination="receiving", routing="main", shelf_level="raised", height_m=.679,
               **choices(spec, "endurance", "receiving")["main"])
    shelf["assignments"] = [row]
    require(inspect(shelf)[0]["state"] == "planning-only", "Shelf workcell misrepresented as continuous dispatch")
    row["height_m"] = .800
    try:inspect(shelf)
    except ValueError:pass
    else:raise ValueError("Accepted mismatched shelf registration")
    row["shelf_level"] = "custom"
    require(inspect(shelf)[0]["state"] == "planning-only", "Custom height promoted")
    if "lift-station" in spec["stations"]:
        row.update(destination="lift-station", shelf_level="lift", height_m=.95, **choices(spec,"endurance","lift-station")["main"])
        require(inspect(shelf)[0]["state"]=="qualified", "Registered boarding and lift stage unavailable")
        row.update(shelf_level="custom",height_m=.900)
        require(inspect(shelf)[0]["state"]=="planning-only", "Custom shelf height acquired native qualification")
        for level,height in (("lift",.8),("custom",1.016),("custom",.314),("custom",.6004)):
            row.update(shelf_level=level,height_m=height)
            try:inspect(shelf)
            except ValueError:continue
            raise ValueError("Accepted invalid lift height")
        return len(bad)+7
    return len(bad)+3


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet",type=Path)
    p.add_argument("--machine",choices=("forklift","endurance","scout"))
    p.add_argument("--out",type=Path);p.add_argument("--owner-config",type=Path)
    flags=p.add_mutually_exclusive_group();flags.add_argument("--run",action="store_true");flags.add_argument("--check",action="store_true")
    p.add_argument("--receipt",type=Path,help="Compact execution receipt for --check (default: beside the sheet)")
    p.add_argument("--raw",type=Path,help="With --check, independently re-audit the complete execution directory")
    p.add_argument("--negative",action="store_true")
    args=p.parse_args()
    payload=document(args.sheet.read_bytes())
    rows=inspect(payload)
    result=dict(assignments=rows)
    if args.negative:result["rejected_mutations"]=negatives(payload)
    if args.run:
        require(args.owner_config is not None and args.out is not None,"--run needs --owner-config and a new --out directory")
        result=execute(args.sheet,selected(rows,args.machine),args.owner_config,args.out)
    if args.check:
        receipt=verify_receipt(args.sheet,payload,rows,args.receipt or (args.sheet.parent/"receipt.json"),args.raw)
        result["verified_batch"]=receipt["batch_id"]
    print(json.dumps(result,indent=2))
    return 1 if result.get("status")=="FAILED_MISSION" else 0


if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,RuntimeError) as exc:raise SystemExit(str(exc))
