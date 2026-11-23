"""Build and exercise the project with a GNU-compatible host C++17 compiler."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WIN = os.name == "nt"
TOOLCHAIN = "llvm-mingw-20261117-ucrt-x86_64"


def compiler():
    if os.environ.get("CXX"):
        return os.environ["CXX"]
    if WIN:
        pinned = Path(os.environ["LOCALAPPDATA"]) / "LoadWise/toolchains" / TOOLCHAIN / "bin/clang++.exe"
        if pinned.is_file():
            return str(pinned)
    return shutil.which("g++") or shutil.which("clang++")


def run(argv, **kwargs):
    print("+", subprocess.list2cmdline([str(a) for a in argv]), flush=True)
    return subprocess.run(argv, cwd=ROOT, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preflight", "build", "test"])
    args = parser.parse_args()
    cxx = compiler()
    if not cxx:
        parser.exit(1, "Install a C++17 compiler or set CXX to its executable.\n")
    run([cxx, "--version"])
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    suffix = ".exe" if WIN else ""
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Iinclude"]
    if WIN:
        flags.append("-static")
    if args.action == "preflight":
        smoke = build / "preflight.cpp"
        smoke.write_text('#include <iostream>\nint main(){std::cout << "C++17 host ready\\n";}\n')
        program = build / ("preflight" + suffix)
        run([cxx, *flags, smoke, "-o", program])
        run([program])
        run(["git", "--version"])
        print(json.dumps({"system": platform.platform(), "machine": platform.machine(),
                          "python": platform.python_version(), "venv": sys.prefix != sys.base_prefix,
                          "free_GiB": round(shutil.disk_usage(build).free / 2**30, 1),
                          "qpp_on_path": shutil.which("q++") is not None, "gz_on_path": shutil.which("gz") is not None}))
        return
    targets = {"governor_cli": ["src/governor.cpp", "src/governor_cli.cpp"],
               "governor_tests": ["src/governor.cpp", "tests/governor_tests.cpp"],
               "route_governor": ["src/route_governor.cpp"]}
    for target, sources in targets.items():
        run([cxx, *flags, *sources, "-o", build / (target + suffix)])
    if args.action == "test":
        run([build / ("governor_tests" + suffix)])
        run([sys.executable, "-m", "unittest", "discover", "-s", "bench/tests", "-v"])
        run([sys.executable, "-m", "unittest", "discover", "-s", "sim", "-p", "test_route.py", "-v"])


if __name__ == "__main__":
    main()
