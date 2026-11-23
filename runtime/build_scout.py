"""Build the LWSCOUT1 scout governor with a host compiler or a sourced QNX SDP."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.host import compiler
from scripts.provenance import source_sha256

SOURCES = ("runtime/scout_balance.cpp", "include/loadwise/scout_balance.hpp")
# QNX only. The governor publishes through the status header; the two tools are the status resource
# manager and the probe that reads it and loads the target.
SERVICE_SOURCES = (*SOURCES, "include/loadwise/scout_status.hpp", "runtime/scout_statusd.cpp", "runtime/scout_probe.cpp")
TOOLS = {"scout_statusd": ["-lslog2"], "scout_probe": []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx-target", choices=["gcc_ntox86_64", "gcc_ntoaarch64le"])
    args = parser.parse_args()
    cxx = shutil.which("q++") if args.qnx_target else compiler()
    if not cxx:
        parser.error("Source the installed SDP or bootstrap the host compiler.")
    directory = ROOT / "build" / (args.qnx_target or "scout-host")
    directory.mkdir(exist_ok=True, parents=True)
    output = directory / ("scout_balance.exe" if sys.platform == "win32" and not args.qnx_target else "scout_balance")
    # No fused multiply-add: every product and sum must round exactly as the host reference does.
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Iinclude", "-ffp-contract=off"]
    if args.qnx_target:
        flags = ["-V" + args.qnx_target, "-D_QNX_SOURCE", *flags]
    elif sys.platform == "win32":
        flags.append("-static")
    commands = [[str(cxx), *flags, SOURCES[0], "-o", str(output.relative_to(ROOT)), *(["-lslog2"] if args.qnx_target else [])]]
    if args.qnx_target:
        commands += [[str(cxx), *flags, f"runtime/{name}.cpp", "-o", str((directory / name).relative_to(ROOT)), *libraries]
                     for name, libraries in TOOLS.items()]
    for argv in commands:
        print("+", subprocess.list2cmdline(argv), flush=True)
        subprocess.run(argv, cwd=ROOT, check=True)
    receipt = dict(compiler=Path(cxx).name, compiler_version=subprocess.check_output([cxx, "--version"], text=True).splitlines()[0].strip(),
                   flags=flags, target=args.qnx_target or "host", source_lf_sha256={name: source_sha256(ROOT / name) for name in SOURCES},
                   binary_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
    if args.qnx_target:
        receipt.update(libraries=["slog2"], service_source_lf_sha256={name: source_sha256(ROOT / name) for name in SERVICE_SOURCES},
                       tools_sha256={name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in TOOLS})
    (directory / "scout-build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    if not args.qnx_target:
        from runtime.check_scout_qnx import exercise, local_runner
        print(json.dumps(exercise(local_runner(output))))


if __name__ == "__main__":
    main()
