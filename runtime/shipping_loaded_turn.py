"""Build and run the world-registered reach-truck turn governor on the host or QNX."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_loaded_turn_world import world
from runtime.shipping_pick import digest, require
from scripts.host import compiler
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__file__).with_suffix(".cpp")
PLAN = ROOT / "results/endurance-v2/shipping-loaded-turn/plan.json"
WORLD_SOURCE = ROOT / "gazebo_bridge/shipping_loaded_turn_world.py"


def paths(native):
    folder = ROOT / "build" / ("shipping-loaded-turn-qnx" if native else "shipping-loaded-turn-host")
    return folder, folder / ("loaded_turn.exe" if os.name == "nt" and not native else "loaded_turn")


def registration():
    plan = json.loads(PLAN.read_bytes())
    models = []
    mast_limits = set()
    for height, stroke in plan["initial_mast_stroke_m"].items():
        for step in (plan["physics_step_s"], plan["repeat_step_s"]):
            sdf = world(height, step)
            robot = ET.fromstring(sdf).find("world/model[@name='rover']")
            offset = float(robot.findtext("link[@name='fork']/pose").split()[2])
            require(abs(offset - stroke) < 1e-9, "Disagreement between registered initial lift and fork geometry")
            upper = float(robot.findtext("joint[@name='lift']/axis/limit/upper"))
            mast_limits.add(round(upper + offset, 6))
            models.append(dict(height=height, stroke_m=stroke, step_s=step, world_sha256=digest(sdf)))
    require(len({m["world_sha256"] for m in models}) == len(models) == 4 and len(mast_limits) == 1,
            "Expected four distinct worlds using the same mast")
    table = ",\n".join(f'{{"{m["world_sha256"]}",{m["stroke_m"]:.17g}}}' for m in models)
    period = plan["controller_step_s"]
    count = round(plan["end_s"] / period)
    require(abs(count * period - plan["end_s"]) < 1e-9, "Nonintegral control horizon")
    values = dict(period=period, travel_height=plan["initial_mast_stroke_m"]["low"],
                  max_speed=plan["requested_speed_mps"], max_curve=plan["requested_left_curvature_per_m"],
                  mast_limit=mast_limits.pop())
    header = ("#include <array>\nstruct Registration {const char *digest; double height;};\n"
              f"constexpr std::array<Registration,4> models = {{{{\n{table}\n}}}};\n"
              + "".join(f"constexpr double {key} = {value:.17g};\n" for key, value in values.items())
              + f"constexpr unsigned total_samples = {count};\n")
    identity = dict(registrations=models, samples=count, header_sha256=digest(header.encode("ascii")),
                    plan_sha256_lf=source_sha256(PLAN), source_sha256_lf=source_sha256(SOURCE),
                    world_source_sha256_lf=source_sha256(WORLD_SOURCE))
    return header, identity


def build(native=False, override=None):
    folder, binary = paths(native)
    folder.mkdir(parents=True, exist_ok=True)
    header, identity = registration()
    (folder / "loaded_turn_models.inc").write_bytes(header.encode("ascii"))
    cc = override or (shutil.which("q++") if native else compiler())
    require(cc, "Initialize the QNX SDP or select a host compiler")
    target_flags = ["-Vgcc_ntox86_64", "-D_QNX_SOURCE"] if native else ["-static"]
    flags = target_flags + ["-std=c++17", "-O2", "-Wall", "-Wextra", "-ffp-contract=off",
                          "-I" + folder.relative_to(ROOT).as_posix(), SOURCE.relative_to(ROOT).as_posix(),
                          "-o", binary.relative_to(ROOT).as_posix()]
    subprocess.run([cc, *flags], cwd=ROOT, check=True, timeout=90)
    version = subprocess.check_output([cc, "--version"], text=True).splitlines()[0]
    facts = dict(target="QNX x86_64" if native else "host", compiler=version, flags=flags,
                 elf_sha256=digest(binary.read_bytes()), **identity)
    (folder / "build.json").write_text(json.dumps(facts, indent=2) + "\n", encoding="utf-8")
    print(facts["target"], facts["elf_sha256"], "four registered loaded-turn worlds")


def launch_context(owner, run, world_sha):
    from runtime.check_scout_arm import PROOF
    from runtime.scout_qnx import deploy
    from runtime.takeover_qnx import live_target

    require(re.fullmatch(r"[a-z0-9-]{1,80}", run), "Invalid turn trial run ID")
    folder, binary = paths(bool(owner))
    built = json.loads((folder / "build.json").read_bytes())
    _, current = registration()
    require(all(built.get(key) == value for key, value in current.items())
            and built["elf_sha256"] == digest(binary.read_bytes()), "Rebuild against current registered worlds and policy")
    require(world_sha in {r["world_sha256"] for r in built["registrations"]}, "Unregistered loaded-turn world")
    identity = dict(schema="loadwise-loaded-turn-controller/1", mode="QNX" if owner else "HOST",
                    run_id=run, world_sha256=world_sha, build=built)
    if owner:
        target, _ = live_target(Path(owner), PROOF)
        program, installed = deploy(target, binary, built["elf_sha256"])
        def launch(signature):
            # Only registered digests and our all-zero negative probe reach this entry point.
            require(re.fullmatch("[a-f0-9]{64}", signature), "Invalid world digest")
            return target.ssh(f"exec {program} {run} {signature}")
        identity.update(guest_identity=target.proof["guest_identity"], guest_elf_sha256=installed,
                        proof_sha256=digest(PROOF.read_bytes()))
    else:
        def launch(signature):
            return [str(binary), run, signature]
    wrong = subprocess.run(launch("0" * 64), input=b"", capture_output=True, timeout=10)
    require(wrong.returncode == 6 and not wrong.stdout, "Binary admitted unknown world")
    identity["wrong_world_exit"] = wrong.returncode
    return launch, identity


@contextmanager
def controller(owner, run, world_sha, expected_samples=None):
    from runtime.scout_qnx import Session
    launch, receipt = launch_context(owner, run, world_sha)
    expected = receipt["build"]["samples"] if expected_samples is None else expected_samples
    with subprocess.Popen(launch(world_sha), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        try:
            session = Session(process, None)
            ready = session.receive().split()
            require(len(ready) == 5 and ready[:4] == ["LWLT1", "READY", run, world_sha]
                    and (not owner or int(ready[4]) > 1), "Wrong loaded-turn controller")
            receipt.update(ready=" ".join(ready), pid=int(ready[4]))
            yield session, receipt
            process.stdin.close()
            end = session.receive()
            require(end == f"LWLT1 END {run} {expected}" and process.wait(timeout=6) == 0,
                    "Incomplete loaded-turn controller session")
            receipt.update(end=end, status="complete")
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=6)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qnx", action="store_true")
    cli.add_argument("--compiler")
    args = cli.parse_args()
    build(args.qnx, args.compiler)
