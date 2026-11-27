"""Acquire matched West receiving runs with separately registered QNX controllers."""
import argparse
import gzip
import json
import math
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from runtime import west_freight as west
from runtime.rail_loading_zones import read, require, save
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256

ROOT = west.ROOT
STUDY = ROOT / "results/endurance-v2/west-apron-study"
RESULT = STUDY / "native"
BUILD = ROOT / "build/west-apron-native"
ROUTES = {
    "baseline": west.ROUTE,
    "existing": STUDY / "existing-route.json",
    "alternative": STUDY / "route.json",
}
SOURCES = (Path(__file__).resolve(), west.SRC, ROOT / "runtime/west_freight.py",
           west.factory_handoff.SOURCE, ROOT / "runtime/rail_transfer.py",
           ROOT / "runtime/scout_qnx.py")
SCOPE = ("One clear simulated delivery per surveyed route. Independent PT1 and Production B "
         "processes on a QNX virtual guest. The host integrates finite longitudinal speed "
         "along the prescribed centreline. No measured steering, tyre forces or collision contacts.")


def sources():
    return {p.relative_to(ROOT).as_posix(): source_sha256(p) for p in SOURCES}


def route_model(path):
    reference = read(west.ROUTE)
    route = read(path)
    for field in ("vehicle_id", "stand_id", "repack", "origin_pose", "west_pose"):
        require(route[field] == reference[field], f"Changed {field} in matched comparison")
    require(route["id"] and math.isfinite(route["length_m"]), "Invalid route identity or distance")
    controls = west.model()["controls"]
    start = 0.
    legs = []
    for index, leg in enumerate(route["legs"]):
        end, gear, cap = leg["end_s_m"], leg["gear"], leg["max_speed_mps"]
        expected_cap = reference["legs"][0 if index == 0 else -1]["max_speed_mps"]
        require(abs(start - leg["start_s_m"]) < 1e-6 and end > start and math.isfinite(end)
                and gear in (-1, 1) and 0 < cap == expected_cap <= controls["max_speed_mps"],
                "Leg continuity, gear or matched travel / shunt speed cap changed")
        expected_gear = -legs[-1]["gear"] if legs else 1
        require(gear == expected_gear, "Expected alternating signed legs")
        legs.append(dict(end_m=end, gear=gear, cap_mps=cap))
        start = end
    require(len(legs) > 1 and abs(start - route["length_m"]) < 1e-6, "Incomplete signed route")
    maneuver_distance = route["length_m"] - legs[0]["end_m"]
    reference_distance = reference["length_m"] - reference["legs"][0]["end_s_m"]
    require(abs(maneuver_distance - reference_distance) < 1e-6, "Changed distance under the shunt speed cap")
    for field, segment in (("origin_pose", route["segments"][0]["start_pose"]),
                           ("west_pose", route["segments"][-1]["end_pose"])):
        require(all(abs(x-y) < 1e-7 for x, y in zip(route[field], segment, strict=True)),
                f"Driven segments miss registered {field}")
    spec = west.model()
    spec.update(route_id=route["id"], route_sha256=source_sha256(path), length_m=route["length_m"], legs=legs)
    return spec


def compile_program(name, spec):
    compiler = shutil.which("q++")
    require(compiler, "Activate the installed QNX SDP environment")
    directory = BUILD / name
    directory.mkdir(parents=True, exist_ok=True)
    include = directory / "west_freight_model.inc"
    include.write_bytes(west.header(spec))
    elf = directory / "west-freight"
    flags = ["-Vgcc_ntox86_64", "-D_QNX_SOURCE", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
             "-I" + directory.relative_to(ROOT).as_posix(), west.SRC.relative_to(ROOT).as_posix(),
             "-o", elf.relative_to(ROOT).as_posix()]
    subprocess.run([compiler, *flags], cwd=ROOT, check=True, timeout=90)
    return elf, dict(model_sha256=west.registration(spec), source_sha256_lf=source_sha256(west.SRC),
                     header_sha256=sha(include), elf_sha256=sha(elf), flags=flags, target="gcc_ntox86_64",
                     compiler=subprocess.check_output([compiler, "--version"], text=True).splitlines()[0])


def acquire(out, owner):
    from runtime.check_west_apron_comparison import review
    require(not out.exists(), "Choose a new output directory")
    specs = {name: route_model(path) for name, path in ROUTES.items()}
    require(specs["baseline"] == west.model(), "Baseline register diverged from the original")
    builds = {name: compile_program(name, spec) for name, spec in specs.items()}
    companion = west.factory_handoff
    companion_proof = read(companion.BUILD)
    require(sha(companion.GUEST) == companion_proof["guest_roundtrip_sha256"]
            and source_sha256(companion.SOURCE) == companion_proof["source_sha256_lf"]
            and west.model_sha256() == companion_proof["model_sha256"], "Check registered station ELF")
    target, identity = west.target_from(owner)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".west-apron-", dir=out.parent) as scratch:
        folder = Path(scratch) / "native"
        folder.mkdir()
        evidence = dict(schema="loadwise-west-apron-native/1", started_utc=utc(), authority="QNX",
                        guest_identity=identity, owner_proof_sha256_lf=source_sha256(west.PROOF),
                        source_sha256_lf=sources(), scope=SCOPE, layouts={},
                        b_elf_sha256=sha(companion.GUEST), b_build_sha256_lf=source_sha256(companion.BUILD),
                        b_dock_trial_sha256_lf=source_sha256(west.B_STATION))
        run_prefix = "apron-" + secrets.token_hex(8)
        with west.program(target, companion.GUEST, evidence["b_elf_sha256"]) as b_remote:
            for name, spec in specs.items():
                elf, build = builds[name]
                rid = run_prefix + "-" + name
                wrong = west.registration(specs["existing" if name == "baseline" else "baseline"])
                require(wrong != west.registration(spec), "Layouts share a controller registration")
                with west.program(target, elf, build["elf_sha256"]) as remote:
                    probe = subprocess.run(target.ssh(f"exec {remote} crossed-register {wrong}"),
                                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
                    require(probe.returncode == 6 and not probe.stdout, "Mismatched register was accepted")
                    rows, session = west.capture(target, remote, b_remote, rid, "clear", spec)
                area = folder / name
                area.mkdir()
                dest = area / "clear.jsonl.gz"
                packet_log = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
                dest.write_bytes(gzip.compress(packet_log.encode("ascii"), mtime=0))
                evidence["layouts"][name] = dict(run_id=rid, spec=spec, pt1_build=build,
                    sessions={"clear": session}, journals={"clear": dict(file=dest.name, sha256=sha(dest), ticks=len(rows))},
                    crossed_registration=dict(attempted_registration=wrong, exit_code=probe.returncode,
                                              stdout=probe.stdout))
        evidence["ended_utc"] = utc()
        save(folder / "native.json", evidence)
        save(folder / "report.json", review(folder))
        folder.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--owner-config", type=Path, help="Pinned private configuration for a fresh guest run")
    mode.add_argument("--check", action="store_true", help="Reconstruct decisions and motion offline")
    parser.add_argument("--out", type=Path, default=RESULT)
    parser.add_argument("--negative", action="store_true")
    args = parser.parse_args()
    if args.check:
        from runtime.check_west_apron_comparison import negatives, review
        report = review(args.out)
        require(report == read(args.out / "report.json"), "Stored comparison differs from journals")
        if args.negative:
            negatives(args.out)
    else:
        require(not args.negative, "--negative requires --check")
        acquire(args.out, args.owner_config)
        report = read(args.out / "report.json")
    for name, row in report["layouts"].items():
        print(f"{name}: {row['duration_s']:.2f} simulated seconds, {row['gear_changes']} reversals")


if __name__ == "__main__":
    main()
