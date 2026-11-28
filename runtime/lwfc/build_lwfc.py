"""Build and test the portable LWFC core.

--host builds build/lwfc-host/test_lwfc and build/lwfc-host/lwfc_host with the host C++17 compiler (CXX, else the
pinned llvm-mingw g++ on Windows, else g++/clang++ on PATH), writes the archived square-dispatch fixture, runs the
tests and records build/lwfc-host/build.json. Host builds are development and CI evidence only, never QNX evidence.
--qnx-target is reserved for the QNX process build (not implemented in this module yet).
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import gen_model  # noqa: E402

OUT = ROOT / "build/lwfc-host"
STUDY = ROOT / "results/endurance-v2/square-dispatch"
TOOLCHAIN = "llvm-mingw-20261117-ucrt-x86_64"
HEADERS = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "include/lwfc").glob("*") if p.is_file())
TEST_SOURCES = ["tests/lwfc/test_lwfc.cpp", "tests/lwfc/plant_sim.hpp"]
HOST_SOURCES = ["runtime/lwfc/lwfc_host.cpp"]
TOOLS = ["runtime/lwfc/gen_model.py", "runtime/lwfc/build_lwfc.py"]
WIN = os.name == "nt"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lf_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def host_compiler():
    if os.environ.get("CXX"):
        return os.environ["CXX"]
    if WIN:
        pinned = Path(os.environ.get("LOCALAPPDATA", "")) / "LoadWise/toolchains" / TOOLCHAIN / "bin/g++.exe"
        if pinned.is_file():
            return str(pinned)
    return shutil.which("g++") or shutil.which("clang++")


def fixture(path):
    """Archived requests and replies of square-dispatch-4f26b7cb870805aa, checked against the study's own digests."""
    native = json.loads((STUDY / "native.json").read_text(encoding="utf-8"))
    for name in ("requests.json", "wire.json.gz", "site.json"):
        if sha256(STUDY / name) != native["files"][name]:
            raise SystemExit("build_lwfc: %s does not match the digest in native.json" % name)
    wire = json.loads(gzip.decompress((STUDY / "wire.json.gz").read_bytes()))
    lines = ["# LWFC fixture from results/endurance-v2/square-dispatch (generated; do not commit)",
             "# requests.json %s wire.json.gz %s site.json %s" % tuple(native["files"][k] for k in ("requests.json", "wire.json.gz", "site.json")),
             "RUN " + native["run_id"]]
    for w in wire:
        lines += ["REQ " + w["request"], "REP " + w["command"].rsplit(" ", 1)[0]]  # drop the guest timing field
    path.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=sha256(path), replies=len(wire), run_id=native["run_id"],
                source_sha256={k: native["files"][k] for k in ("requests.json", "wire.json.gz", "site.json")})


def run(argv, **kw):
    print("+", subprocess.list2cmdline([str(a) for a in argv]), flush=True)
    return subprocess.run([str(a) for a in argv], **kw)


def build_host():
    cxx = host_compiler()
    if not cxx:
        raise SystemExit("build_lwfc: no C++17 compiler; set CXX")
    current = gen_model.generate()
    if gen_model.OUT.read_bytes().replace(b"\r\n", b"\n") != current:
        raise SystemExit("build_lwfc: include/lwfc/site_model.inc is not current; run runtime/lwfc/gen_model.py")
    OUT.mkdir(parents=True, exist_ok=True)
    fx = fixture(OUT / "square_dispatch_fixture.txt")
    exe = ".exe" if WIN else ""
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-ffp-contract=off", "-Iinclude", "-Itests"]
    link = ["-static"] if WIN else []
    outputs = {"test_lwfc" + exe: TEST_SOURCES[0], "lwfc_host" + exe: HOST_SOURCES[0]}
    for binary, source in outputs.items():
        libs = ["-lws2_32"] if WIN and binary.startswith("lwfc_host") else []
        r = run([cxx, *flags, source, "-o", (OUT / binary).relative_to(ROOT).as_posix(), *link, *libs], cwd=ROOT)
        if r.returncode:
            raise SystemExit("build_lwfc: compile failed for %s" % source)
    test = run([OUT / ("test_lwfc" + exe), OUT / "square_dispatch_fixture.txt"], cwd=OUT, capture_output=True, text=True)
    sys.stdout.write(test.stdout)
    sys.stderr.write(test.stderr)
    summary = [l for l in test.stdout.splitlines() if l.startswith(("PASSED", "FAILED"))]
    version = subprocess.check_output([cxx, "--version"], text=True).splitlines()[0].strip()
    receipt = dict(schema="loadwise-lwfc-host-build/1", target="host", platform=sys.platform,
                   note="Host build of the portable LWFC core and the host stand-in; not QNX evidence.",
                   compiler=Path(cxx).name, compiler_version=version, flags=flags, link=link,
                   site_model=dict(path="include/lwfc/site_model.inc", sha256_lf=lf_sha256(gen_model.OUT),
                                   site_sha256=lf_sha256(gen_model.SITE)),
                   source_sha256_lf={name: lf_sha256(ROOT / name) for name in HEADERS + TEST_SOURCES + HOST_SOURCES + TOOLS},
                   output_sha256={name: sha256(OUT / name) for name in outputs}, fixture=fx,
                   test=dict(command=["test_lwfc" + exe, "square_dispatch_fixture.txt"], exit_code=test.returncode,
                             summary=summary[-1] if summary else None))
    (OUT / "build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("receipt", (OUT / "build.json").relative_to(ROOT).as_posix())
    if test.returncode:
        raise SystemExit("build_lwfc: tests failed (exit %d)" % test.returncode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true", help="build and test on this host")
    parser.add_argument("--qnx-target", choices=["gcc_ntox86_64"], help="QNX process build (not implemented yet)")
    args = parser.parse_args()
    if args.qnx_target:
        raise SystemExit("build_lwfc: TODO(lwfc-qnx): the QNX build of lwfc_super, lwfc_traffic, lwfc_cell, lwfc_gw and "
                         "lwfc_statusd is not implemented in this module yet")
    if not args.host:
        parser.error("select --host or --qnx-target")
    build_host()


if __name__ == "__main__":
    main()
