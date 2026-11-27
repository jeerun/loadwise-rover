"""Build and attest the paired drive/mast program for the continuous mobile workcell."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from gazebo_bridge.twin_mobile_world import PLAN, ROOT, plan, sha, world
from runtime.shipping_pick import require
from scripts.host import compiler
from scripts.provenance import source_sha256
from sim.parameters import SPEC

SOURCE = Path(__file__).with_suffix(".cpp")


def paths(native):
    folder = ROOT / "build" / ("twin-mobile-pick-qnx" if native else "twin-mobile-pick-host")
    return folder, folder / ("twin_mobile_pick" if native or os.name != "nt" else "twin_mobile_pick.exe")


def registration():
    p = plan()
    models = [world(step, offset) for step in p["physics_steps_s"] for offset in (False, True)]
    hashes = [sha(model) for model in models]
    require(len(set(hashes)) == len(hashes), "Duplicate mobile workcell registrations")
    properties = set()
    for model in models:
        scene = ET.fromstring(model).find("world")
        for bay in ("a", "b"):
            truck = scene.find(f"model[@name='forklift_{bay}']")
            load = scene.find(f"model[@name='pallet_{bay}']")
            lift_limit = truck.find("joint[@name='lift']/axis/limit")
            properties.add((
                sum(float(link.findtext("inertial/mass")) for link in truck.findall("link")),
                float(truck.findtext("link[@name='fork']/inertial/mass")),
                float(load.findtext("link[@name='load']/inertial/mass")),
                float(lift_limit.findtext("upper")), float(lift_limit.findtext("effort"))))
    require(len(properties) == 1, "Paired trucks do not share the same actuator and mass assumptions")
    truck, fork, load, travel, effort = properties.pop()
    require(load == p["palletized_mass_kg"] and effort == p["max_effort_n"]
            and all(0. < v < travel for v in p["height_m"]), "Invalid registered payload or mast envelope")
    fields = dict(period=p["control_s"], start_x=p["start_x_m"], pick_x=p["pick_x_m"],
                  pallet_x0=p["pallet_x_m"], setdown_x=p["setdown_x_m"], park_x=p["park_x_m"],
                  gravity=SPEC["gravity_mps2"], mast_limit=effort, mast_travel=travel, truck_mass=truck,
                  fork_mass=fork, payload_mass=load, drive_limit=SPEC["drive_force_n"], brake_limit=SPEC["brake_force_n"])
    header = "#include <array>\n#include <string_view>\n"
    header += f"constexpr std::array<std::string_view,{len(hashes)}> worlds={{" + ",".join(map(json.dumps, hashes)) + "};\n"
    for key, value in fields.items():
        header += f"constexpr double {key}={value:.17g};\n"
    for key, pair in (("lane_y", p["lanes_y_m"]), ("lift_height", p["height_m"])):
        header += f"constexpr double {key}[2]={{" + ",".join(format(v, ".17g") for v in pair) + "};\n"
    header += f"constexpr int samples={round(p['duration_s']/p['control_s'])};\n"
    return header.encode("ascii"), hashes


def identity(header, hashes):
    return dict(source_sha256_lf=source_sha256(SOURCE), plan_sha256=sha(PLAN.read_bytes()),
                world_hashes=hashes, header_sha256=sha(header))


def build(native, override=None):
    folder, binary = paths(native)
    folder.mkdir(parents=True, exist_ok=True)
    header, hashes = registration()
    (folder / "twin_mobile_registration.inc").write_bytes(header)
    cc = override or (shutil.which("q++") if native else compiler())
    require(cc, "Initialize QNX SDP or specify the host C++ compiler")
    flags = (["-Vgcc_ntox86_64", "-D_QNX_SOURCE"] if native else ["-static"]) + [
        "-O2", "-std=c++17", "-Wall", "-Wextra", "-ffp-contract=off", "-I" + folder.relative_to(ROOT).as_posix(),
        SOURCE.relative_to(ROOT).as_posix(), "-o", binary.relative_to(ROOT).as_posix()]
    subprocess.run([str(cc), *flags], cwd=ROOT, check=True, timeout=90)
    proof = dict(target="QNX x86_64" if native else "host", elf_sha256=sha(binary.read_bytes()),
                 compiler=subprocess.check_output([str(cc), "--version"], text=True).splitlines()[0], flags=flags,
                 **identity(header, hashes))
    (folder / "build.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    print(proof["target"], proof["elf_sha256"], len(hashes), "paired mobile worlds")


@contextmanager
def controller(owner, run, digest):
    from runtime.check_scout_arm import PROOF
    from runtime.scout_qnx import Session, deploy
    from runtime.takeover_qnx import live_target
    require(re.fullmatch("[a-z0-9-]{1,80}", run), "Invalid mobile workcell run identity")
    folder, binary = paths(bool(owner))
    header, hashes = registration()
    proof = json.loads((folder / "build.json").read_bytes())
    require(digest in hashes and all(proof[k] == v for k, v in identity(header, hashes).items())
            and proof["elf_sha256"] == sha(binary.read_bytes()), "Rebuild against the registered mobile workcell")
    record = dict(schema="loadwise-twin-mobile-pick/controller-1", mode="QNX" if owner else "HOST",
                  run_id=run, world_sha256=digest, build=proof)
    if owner:
        target, _ = live_target(owner, PROOF)
        deployed, receipt = deploy(target, binary, proof["elf_sha256"])
        def launch(model):
            return target.ssh(f"exec {deployed} {run} {model}")
        record.update(guest_identity=target.proof["guest_identity"], guest_elf_sha256=receipt,
                      proof_sha256=sha(PROOF.read_bytes()))
    else:
        def launch(model):
            return [str(binary), run, model]
    wrong = subprocess.run(launch("0"*64), input=b"", capture_output=True, timeout=8)
    require(wrong.returncode == 6 and not wrong.stdout, "Unknown workcell accepted")
    record["wrong_world_exit"] = wrong.returncode
    # The first lane is valid. A non-binary B contact must suppress the whole paired command.
    spec = plan()
    rejected = f"LWTM1 {run} {digest} 1 {spec['control_s']} "
    for index, y in enumerate(spec["lanes_y_m"]):
        rejected += f"{spec['start_x_m']} {y} 0 0 0 0 {spec['pallet_x_m']} {y} 0 0 0 {1 if index == 0 else 2} "
    bad_pair = subprocess.run(launch(digest), input=(rejected.rstrip()+"\n").encode("ascii"),
                              capture_output=True, timeout=8)
    lines = bad_pair.stdout.decode("ascii").splitlines()
    require(bad_pair.returncode == 3 and len(lines) == 1 and
            lines[0].split()[:4] == ["LWTM1", "READY", run, digest], "Malformed B observed a partial command")
    record["invalid_pair_exit"] = bad_pair.returncode
    with subprocess.Popen(launch(digest), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            session = Session(proc, None)
            ready = session.receive().split()
            require(len(ready) == 5 and ready[:4] == ["LWTM1", "READY", run, digest]
                    and (not owner or int(ready[4]) > 1), "Unexpected mobile workcell process")
            record.update(ready=" ".join(ready), pid=int(ready[4]))
            yield session, record
            proc.stdin.close()
            end = session.receive()
            p = plan()
            require(end == f"LWTM1 END {run} {round(p['duration_s']/p['control_s'])}" and proc.wait(timeout=8) == 0,
                    "Incomplete mobile workcell session")
            record.update(end=end, status="complete")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=8)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qnx", action="store_true")
    cli.add_argument("--compiler")
    args = cli.parse_args()
    build(args.qnx, args.compiler)
