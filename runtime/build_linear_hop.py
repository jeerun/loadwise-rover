"""Build and qualify the industrial linear-foot Scout's native wheel controller."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from gazebo_bridge import industrial_linear_hop as hop
from runtime import build_industrial_scout as shared
from runtime.check_scout_qnx import SOURCES, config_line, local_runner, parse_command, sample_line
from scripts.host import compiler
from scripts.provenance import source_sha256

ROOT = shared.ROOT
SOURCES = tuple(dict.fromkeys((*SOURCES, *shared.EXTRA, "runtime/build_linear_hop.py",
                              "gazebo_bridge/industrial_linear_hop.py")))
IDS = ["--plant", hop.MODEL, shared.robot_sha256(hop.world(.001))]


def bundle(qnx):
    return ROOT / "build" / ("linear-hop-qnx" if qnx else "linear-hop-host")


def executable(qnx):
    return bundle(qnx) / ("scout_balance.exe" if sys.platform == "win32" and not qnx else "scout_balance")


def header():
    template = shared.header()
    line = b"out_.wheel_torque_nm = torque;"
    if template.count(line) != 1:
        raise ValueError("Inspect upstream output ownership before building the foot module")
    return template.replace(line, b"out_.wheel_torque_nm = in.wheel_gap > 0.002 ? 0.0 : torque;")


def fixtures(invoke):
    identity = invoke(IDS + ["--identify"], b"")
    if identity.returncode or identity.stdout.decode().strip() != "LWPLANT1 " + " ".join(IDS[1:]):
        raise ValueError("The binary lacks the assembled plant identity")
    invalid = {}
    for name, args in (("no_identity", []), ("other_robot", ["--plant", hop.base.MODEL, IDS[2]]),
                       ("other_digest", IDS[:2] + ["0" * 64])):
        result = invoke(args, b"")
        if result.returncode != 6 or result.stdout:
            raise ValueError("Unregistered plant was admitted")
        invalid[name] = result.returncode
    cfg = hop.derive_plant(hop.world(.001, True)).config
    requests = [config_line("wheels", cfg)]
    for i, gap in enumerate((0., .002, .002001), 1):
        requests.append(sample_line(i, [i*.01, 0., 0., .02, 0., 0., 0., .02, .1, .1, gap, 0., 0.]))
    result = invoke(IDS, ("\n".join(requests) + "\n").encode("ascii"))
    if result.returncode:
        raise ValueError("Commissioning contact-threshold fixture failed")
    torques = [parse_command(s)["wheel_torque_nm"] for s in result.stdout.decode().splitlines()[1:4]]
    if not 0 < abs(torques[0]) <= 24. or torques[0] != torques[1] or torques[2] != 0.:
        raise ValueError("The model-bound wheel output failed the contact-threshold fixture")
    return dict(identity=identity.stdout.decode().strip(), refused=invalid, wheel_nm_for_0_2_2p001_mm=torques,
                torque_ceiling=shared.operator_check(lambda args, data: invoke(IDS + args, data)))


def build(qnx):
    target = executable(qnx)
    includes = bundle(qnx)/"include"
    (includes/"loadwise").mkdir(exist_ok=True, parents=True)
    (includes/"loadwise/scout_balance.hpp").write_bytes(header())
    (includes/"industrial_scout_identity.inc").write_bytes(
        (f'constexpr const char* industrial_model_id = "{IDS[1]}";\n'
         f'constexpr const char* industrial_model_digest = "{IDS[2]}";\n').encode("ascii"))
    cc = shutil.which("q++") if qnx else compiler()
    if not cc:
        raise ValueError("Source the QNX SDP or configure the host C++ compiler")
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-ffp-contract=off",
             "-I"+includes.relative_to(ROOT).as_posix(), "-Iinclude"]
    if qnx:
        flags = ["-Vgcc_ntox86_64", "-D_QNX_SOURCE", *flags]
    elif sys.platform == "win32":
        flags.append("-static")
    subprocess.run([cc, *flags, shared.ENTRY, "-o", target.relative_to(ROOT).as_posix(),
                    *(["-lslog2"] if qnx else [])], cwd=ROOT, check=True)
    rec = dict(model=IDS[1], robot_sha256=IDS[2], compiler=Path(cc).name, flags=flags,
               target="gcc_ntox86_64" if qnx else "host",
               compiler_version=subprocess.check_output([cc,"--version"], text=True).splitlines()[0],
               binary_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
               header_sha256=hashlib.sha256(header()).hexdigest(),
               sources_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES})
    if not qnx:
        rec["fixtures"] = fixtures(local_runner(target))
    (bundle(qnx)/"build.json").write_text(json.dumps(rec,indent=2)+"\n",encoding="utf8",newline="\n")
    print(rec["target"], rec["binary_sha256"])


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx",action="store_true")
    build(parser.parse_args().qnx)
