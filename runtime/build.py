"""Compile the UDP governor and protocol checks, or cross-build the QNX proof bundle."""
import argparse
from pathlib import Path
import os
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.host import compiler, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx-target", choices=["gcc_ntox86_64", "gcc_ntoaarch64le"],
                        help="explicit installed q++ target from the sourced SDP environment")
    args = parser.parse_args()
    qnx = args.qnx_target
    cxx = shutil.which("q++") if qnx else compiler()
    if not cxx:
        parser.error("source the installed SDP environment for q++, or run host bootstrap for the host C++ compiler")
    build = Path("build") / qnx if qnx else Path("build")
    (ROOT/build).mkdir(exist_ok=True, parents=True)
    suffix = ".exe" if os.name == "nt" and not qnx else ""
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Iinclude"]
    links = []
    targets = {"governord": ["runtime/governord.cpp", "src/governor.cpp"],
               "protocol_checks": ["runtime/protocol_checks.cpp", "src/governor.cpp"]}
    run([cxx, "--version"])
    if qnx:
        flags += ["-V" + qnx, "-D_QNX_SOURCE"]
        links = ["-lsocket"]
        targets.update(hello_qnx=["runtime/hello_qnx.cpp"], reply_probe=["runtime/reply_probe.cpp"],
                       route_governor=["src/route_governor.cpp"],
                       governor_cli=["src/governor_cli.cpp", "src/governor.cpp"])
        shutil.copyfile(ROOT / "runtime/route_cases.txt", ROOT / build / "route_cases.txt")
        # Deliberately terminate the child before readiness in a separate target-only fixture.
        run([cxx, *flags, "-DLOADWISE_TEST_RECEIVER_STARTUP_EXIT", *targets["governord"], *links,
             "-o", build / "receiver_startup_probe"])
        script = (ROOT / "runtime/receiver_supervision_test.sh").read_bytes()
        (ROOT / build / "receiver_supervision_test.sh").write_bytes(script.replace(b"\r\n", b"\n"))
    elif os.name == "nt":
        flags.append("-static")
        links = ["-lws2_32"]
    for name, sources in targets.items():
        run([cxx, *flags, *sources, *(links if name == "governord" else []), "-o", build / (name + suffix)])
    from route_net.build import build_route_service
    build_route_service(cxx, build, suffix, flags, links, not qnx)
    if not qnx:
        run([build / ("protocol_checks" + suffix)])


if __name__ == "__main__":
    main()
