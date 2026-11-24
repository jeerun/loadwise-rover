"""Compile the route network service from canonical parameters and shared governor logic."""
import argparse
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.host import compiler, run
from sim.parameters import PROFILES, parameters


def build_route_service(cxx, folder, suffix, flags, links, check_host, model_id=None):
    folder = Path(folder)
    (ROOT/folder).mkdir(parents=True, exist_ok=True)
    rows = []
    for name in PROFILES:
        p = parameters(name, model_id=model_id)
        values = (*p["com_m"], *p["support_half_m"], p["mass_kg"], p["friction_mu"],
                  p["drive_force_n"], p["brake_force_n"])
        rows.append('    {"' + name + '", ' + ", ".join(format(v, ".17g") for v in values) + '},')
    header = ("// Generated from the selected parameter model by route_net/build.py\n"
              "constexpr Profile profiles[] = {\n" + "\n".join(rows) + "\n};\n")
    (ROOT/folder/"route_profiles.inc").write_text(header, encoding="ascii")
    checks_source = "route_net/checks.cpp"
    if model_id:
        from sim.endurance import model_sha256
        digest = model_sha256()
        (ROOT/folder/"endurance_config.inc").write_text(
            f'constexpr const char* model_id = "{model_id}";\nconstexpr const char* model_digest = "{digest}";\n',
            encoding="ascii")
        flags = [*flags, "-DLOADWISE_ENDURANCE"]
        checks_source = "route_net/endurance_checks.cpp"
    run([cxx, *flags, "-DLOADWISE_ROUTE", "-I" + str(folder), "runtime/governord.cpp",
         *links, "-o", folder / ("route_governord" + suffix)])
    checks = folder / ("route_checks" + suffix)
    run([cxx, *flags, "-I" + str(folder), checks_source, "-o", checks])
    if check_host:
        run([checks])
        run([sys.executable, "-m", "unittest", "route_net.test_client"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx-target", choices=("gcc_ntox86_64", "gcc_ntoaarch64le"))
    parser.add_argument("--model", choices=["endurance-v2"], help="Build the identified LW3 route service")
    args = parser.parse_args()
    target = args.qnx_target
    cxx = shutil.which("q++") if target else compiler()
    if not cxx:
        parser.error("missing selected compiler")
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Iinclude"]
    links = []
    suffix = ""
    if target:
        flags += ["-V" + target, "-D_QNX_SOURCE"]
        links = ["-lsocket"]
    elif os.name == "nt":
        flags.append("-static")
        links = ["-lws2_32"]
        suffix = ".exe"
    build_route_service(cxx, Path("build") / (args.model or "") / (target or ""), suffix, flags, links, not target, args.model)


if __name__ == "__main__":
    main()
