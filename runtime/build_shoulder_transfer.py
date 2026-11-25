"""Build a portable or QNX transfer governor bound to the complete two-stand world."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from gazebo_bridge.scout_shoulder_control import derive_plant
from scripts.host import ROOT, compiler
from scripts.provenance import source_sha256
from sim.shoulder_transfer import MODEL, PLAN, world_sdf


ENTRY = "runtime/shoulder_transfer.cpp"
SOURCES = ("runtime/build_shoulder_transfer.py", ENTRY, "include/loadwise/scout_balance.hpp",
           "sim/shoulder_transfer.py", "sim/scout_shoulder_v2.py", "sim/scout_industrial_pickup.py",
           "gazebo_bridge/scout_shoulder_control.py", "gazebo_bridge/industrial_control.py")


def folder(qnx):
    return ROOT / "build" / ("shoulder-transfer-qnx" if qnx else "shoulder-transfer-host")


def binary(bundle, qnx):
    return bundle / ("shoulder_transfer.exe" if sys.platform == "win32" and not qnx else "shoulder_transfer")


def registration():
    world = world_sdf(.001)
    plant = derive_plant(world)
    return dict(model=MODEL, world_sha256=hashlib.sha256(world).hexdigest(),
                plan_sha256=hashlib.sha256(json.dumps(PLAN, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                wheel_gains=plant.config[:4], per_wheel_limit_nm=plant.config[4], step_s=.001, lease_ms=60,
                release_height_tolerance_m=.012)


def header(r):
    def numbers(values):
        return ", ".join(format(v, ".17g") for v in values)
    params = {"gain":r["wheel_gains"], "travel":PLAN["wheel_travel_s"], "withdrawal":PLAN["withdrawal_s"],
              "lift":PLAN["lift_schedule_s"], "grip":PLAN["grip_schedule_s"]}
    values = {"max_torque":r["per_wheel_limit_nm"], "distance":PLAN["station_spacing_m"],
              "retreat":PLAN["withdrawal_m"], "max_degrees":PLAN["max_pitch_deg"],
              "clearance":PLAN["minimum_transport_clearance_m"], "receiver":PLAN["receiver_center_x_m"],
              "receiver_span":PLAN["receiver_axial_tolerance_m"], "release_height":r["release_height_tolerance_m"]}
    lines = ['constexpr const char* '+k+'="'+r[k]+'";' for k in ("model","world_sha256","plan_sha256")]
    lines.extend("constexpr double "+k+"[]={"+numbers(v)+"};" for k,v in params.items())
    lines.extend("constexpr double "+k+"="+numbers([v])+";" for k,v in values.items())
    lines.append(f'constexpr int lease={r["lease_ms"]}, last_tick={round(PLAN["duration_s"]*100)};')
    return ("namespace spec {\n"+"\n".join(lines)+"\n}\n").encode("ascii")


def build(qnx):
    dest = folder(qnx)
    dest.mkdir(parents=True, exist_ok=True)
    reg = registration()
    generated = header(reg)
    (dest/"transfer_spec.inc").write_bytes(generated)
    cc = shutil.which("q++") if qnx else compiler()
    if not cc:
        raise SystemExit("Set up the target SDP or C++17 host compiler first.")
    flags = ["-std=c++17","-O2","-Wall","-Wextra","-ffp-contract=off","-Iinclude","-I"+dest.relative_to(ROOT).as_posix()]
    if qnx:
        flags = ["-Vgcc_ntox86_64","-D_QNX_SOURCE",*flags]
    elif sys.platform == "win32":
        flags.append("-static")
    exe = binary(dest,qnx)
    subprocess.run([cc,*flags,ENTRY,"-o",exe.relative_to(ROOT).as_posix()],cwd=ROOT,check=True)
    record = dict(target="gcc_ntox86_64" if qnx else "host", compiler=Path(cc).name,
                  version=subprocess.check_output([cc,"--version"],text=True).splitlines()[0], flags=flags,
                  registration=reg, source_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},
                  generated_header_sha256=hashlib.sha256(generated).hexdigest(),
                  binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
    (dest/"transfer-build.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf8",newline="\n")
    print(record["target"],record["binary_sha256"])


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx",action="store_true")
    build(parser.parse_args().qnx)
