"""Probe the commissioned West lift with the order that arrived at PT1 staging."""
import argparse
import copy
import gzip
import json
from pathlib import Path
import re
import secrets
import subprocess

from runtime import freight_berth as berth
from runtime import west_freight as pt1
from runtime.rail_loading_zones import read, require
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256


ROOT = pt1.ROOT
STATION = ROOT / "results/endurance-v2/freight-berth/native"
ORDER = ROOT / "results/endurance-v2/west-apron-study/native/report.json"
RESULT = ROOT / "results/endurance-v2/west-dock-interface/intake.json"
CASES = (("arriving_pt1", "HOLD LOAD_MASS"), ("commissioned_reference", "RAISE FLOOR_SUPPORT"))


def registered_inputs():
    old = read(STATION / "native.json")
    wire = STATION / "wire.jsonl.gz"
    require(sha(wire) == old["wire_sha256"] and sha(STATION / "world.sdf") == old["world_sha256"],
            "Archived West receipt differs from its source")
    with gzip.open(wire, "rt", encoding="ascii") as stream:
        initial = json.loads(next(stream))
    fields = initial["request"].split()
    require(fields[:4] == ["LWBERTH1", old["run_id"], old["world_sha256"], "1"] and
            initial["reply"] == f"LWBERTH1 C {old['run_id']} 1 RAISE FLOOR_SUPPORT" and
            len(fields) == 17, "Expected the original supported, at-home intake frame")
    order = read(ORDER)
    spec = pt1.model()
    require((order["cargo_id"], order["gross_kg"]) == (spec["cargo_id"], spec["gross_kg"]),
            "PT1 order registration differs")
    sources = dict(world_sha256=old["world_sha256"], guest_elf_sha256=old["guest_elf_sha256"],
                   source_run=old["run_id"], source_wire_sha256=old["wire_sha256"],
                   freight_order_sha256_lf=source_sha256(ORDER), carton_id=order["cargo_id"],
                   arriving_gross_kg=order["gross_kg"], commissioned_gross_kg=float(fields[-2]))
    return sources, fields, old["guest_identity"]


def request(template, run_id, name, order_mass):
    fields = template.copy()
    fields[1] = run_id
    if name == "arriving_pt1":
        fields[-2] = str(float(order_mass))
    return " ".join(fields)


def check(record):
    sources, template, guest = registered_inputs()
    require(record["schema"] == "loadwise-west-dock-intake/1" and record["sources"] == sources
            and record["guest_identity"] == guest, "Mismatched controller, order or guest")
    cases = record["cases"]
    require(set(cases) == {name for name, _ in CASES}, "Incomplete intake comparison")
    require(len({row["run_id"].rsplit("-", 1)[0] for row in cases.values()}) == 1,
            "Intake observations come from different acquisitions")
    for name, expected in CASES:
        case = cases[name]
        rid = case["run_id"]
        require(re.fullmatch(r"dock-[a-f0-9]{16}-" + name, rid) is not None, "Unexpected run identity")
        ready, reply, end = case["stdout"]
        parts = ready.split()
        require(len(parts) == 6 and parts[:4] == ["LWBERTH1", "READY", rid, sources["world_sha256"]]
                and int(parts[4]) > 1 and int(parts[5]) > 1 and parts[4] != parts[5], "Invalid QNX handshaking")
        require(case["request"] == request(template, rid, name, sources["arriving_gross_kg"])
                and reply == f"LWBERTH1 C {rid} 1 {expected}" and end == f"LWBERTH1 END {rid} 1"
                and case["exit_code"] == 0, "Mismatch in intake observation, decision or session completion")


def negatives(record):
    for field in ("request", "stdout"):
        edited = copy.deepcopy(record)
        case = edited["cases"]["arriving_pt1"]
        if field == "request":
            fields = case[field].split()
            fields[-2] = str(record["sources"]["commissioned_gross_kg"])
            case[field] = " ".join(fields)
        else:
            case[field][1] = f"LWBERTH1 C {case['run_id']} 1 RAISE FLOOR_SUPPORT"
        try:
            check(edited)
        except ValueError:
            continue
        raise ValueError(f"Accepted an altered {field}")


def run(owner, out):
    require(not out.exists(), "Choose a new output file for a fresh native comparison")
    sources, template, guest = registered_inputs()
    binary = berth.BUILD / "freight-berth"
    require(sha(binary) == sources["guest_elf_sha256"], "Rebuild the archived West lift executable first")
    target, identity = pt1.target_from(owner)
    require(identity == guest, "Guest identity differs from the commissioned station")
    record = dict(schema="loadwise-west-dock-intake/1", sources=sources, guest_identity=identity,
                  started_utc=utc(), cases={})
    group = secrets.token_hex(8)
    with pt1.program(target, binary, sources["guest_elf_sha256"]) as program:
        for name, _ in CASES:
            rid = f"dock-{group}-{name}"
            packet = request(template, rid, name, sources["arriving_gross_kg"])
            proc = subprocess.run(target.ssh(f"exec {program} {rid} {sources['world_sha256']}"),
                                  input=packet+"\n", capture_output=True, text=True, check=True, timeout=10)
            record["cases"][name] = dict(run_id=rid, request=packet,
                                         stdout=proc.stdout.splitlines(), exit_code=proc.returncode)
    record["ended_utc"] = utc()
    check(record)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as dest:
        json.dump(record, dest, indent=2)
        dest.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--owner-config", type=Path)
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--negative", action="store_true", help="Reject altered command and mass observations")
    parser.add_argument("--out", type=Path, default=RESULT)
    args = parser.parse_args()
    require(not args.negative or args.check, "--negative requires offline --check")
    if args.owner_config:
        run(args.owner_config, args.out)
    data = read(args.out)
    check(data)
    if args.negative:
        negatives(data)
    for name, _ in CASES:
        print(data["cases"][name]["stdout"][1])


if __name__ == "__main__":
    main()
