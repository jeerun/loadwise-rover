"""Build and test LWFC: the portable core on the host, and the QNX process set with the QNX SDP 8.0 q++.

--host builds build/lwfc-host/test_lwfc, build/lwfc-host/test_lwfc_qnx and build/lwfc-host/lwfc_host with the host
C++17 compiler (CXX, else the pinned llvm-mingw g++ on Windows, else g++/clang++ on PATH), writes the archived
square-dispatch fixture, runs both tests and records build/lwfc-host/build.json. Host builds are development and CI
evidence only, never QNX evidence.

--replay-core DIR builds build/lwfc-host-<name of DIR>/lwfc_host from runtime/lwfc/lwfc_host.cpp against a frozen copy of
an earlier portable core (DIR/lwfc/, the files directly in include/lwfc/ of the commit that ran), so check_lwfc.py can
replay journals that core wrote (results/lwfc/replay-cores/README.md). Only that one tool is built; nothing is tested.

--qnx-target gcc_ntox86_64 cross-compiles lwfc_super, lwfc_traffic, lwfc_cell, lwfc_gw and lwfc_statusd into
build/gcc_ntox86_64/lwfc/ with q++ from a sourced SDP (run it inside qnxsdp-env.bat / qnxsdp-env.sh), fails on any
compiler warning, checks that every output is an x86-64 ELF, and records build/gcc_ntox86_64/lwfc/build.json (q++
version, flags, libraries, source LF SHA-256s, ELF SHA-256s). It runs nothing: the ELFs are evidence only once they
have been copied to the guest, their digests compared there, and run.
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
from runtime.lwfc import contract, gen_model  # noqa: E402

OUT = ROOT / "build/lwfc-host"
STUDY = ROOT / "results/endurance-v2/square-dispatch"
TOOLCHAIN = "llvm-mingw-20261117-ucrt-x86_64"
HEADERS = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "include/lwfc").glob("*") if p.is_file())
QNX_HEADERS = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "include/lwfc/qnx").glob("*") if p.is_file())
TEST_SOURCES = ["tests/lwfc/test_lwfc.cpp", "tests/lwfc/plant_sim.hpp", "tests/lwfc/test_lwfc_qnx.cpp", "tests/lwfc/split_core.hpp"]
HOST_SOURCES = ["runtime/lwfc/lwfc_host.cpp"]
TOOLS = ["runtime/lwfc/gen_model.py", "runtime/lwfc/build_lwfc.py", "runtime/lwfc/contract.py"]
# The QNX process set: binary -> (source, libraries). lwfc_cell is one binary for the three cells (law by argv).
QNX_PROCESSES = {
    "lwfc_super": ("runtime/lwfc/lwfc_super.cpp", ["-lsecpol", "-lslog2"]),  # libsecpol: typed spawn (LWFC_TYPED_SPAWN=1)
    "lwfc_traffic": ("runtime/lwfc/lwfc_traffic.cpp", ["-lslog2"]),
    "lwfc_cell": ("runtime/lwfc/lwfc_cell.cpp", ["-lslog2"]),
    "lwfc_gw": ("runtime/lwfc/lwfc_gw.cpp", ["-lsocket", "-lslog2"]),
    "lwfc_statusd": ("runtime/lwfc/lwfc_statusd.cpp", ["-lslog2"]),
}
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


def check_site_model():
    current = gen_model.generate()
    if gen_model.OUT.read_bytes().replace(b"\r\n", b"\n") != current:
        raise SystemExit("build_lwfc: include/lwfc/site_model.inc is not current; run runtime/lwfc/gen_model.py")


def build_host():
    cxx = host_compiler()
    if not cxx:
        raise SystemExit("build_lwfc: no C++17 compiler; set CXX")
    check_site_model()
    OUT.mkdir(parents=True, exist_ok=True)
    fx = fixture(OUT / "square_dispatch_fixture.txt")
    exe = ".exe" if WIN else ""
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-ffp-contract=off", "-Iinclude", "-Itests"]
    link = ["-static"] if WIN else []
    outputs = {"test_lwfc" + exe: TEST_SOURCES[0], "test_lwfc_qnx" + exe: "tests/lwfc/test_lwfc_qnx.cpp",
               "lwfc_host" + exe: HOST_SOURCES[0]}
    for binary, source in outputs.items():
        libs = ["-lws2_32"] if WIN and binary.startswith("lwfc_host") else []
        r = run([cxx, *flags, source, "-o", (OUT / binary).relative_to(ROOT).as_posix(), *link, *libs], cwd=ROOT)
        if r.returncode:
            raise SystemExit("build_lwfc: compile failed for %s" % source)
    tests = {}
    for name, argv in (("test_lwfc", [OUT / ("test_lwfc" + exe), OUT / "square_dispatch_fixture.txt"]),
                       ("test_lwfc_qnx", [OUT / ("test_lwfc_qnx" + exe)])):
        test = run(argv, cwd=OUT, capture_output=True, text=True)
        sys.stdout.write(test.stdout)
        sys.stderr.write(test.stderr)
        summary = [l for l in test.stdout.splitlines() if l.startswith(("PASSED", "FAILED"))]
        tests[name] = dict(command=[Path(a).name for a in argv], exit_code=test.returncode, summary=summary[-1] if summary else None)
    version = subprocess.check_output([cxx, "--version"], text=True).splitlines()[0].strip()
    receipt = dict(schema="loadwise-lwfc-host-build/2", target="host", platform=sys.platform,
                   note="Host build of the portable LWFC core, the portable logic of the QNX processes and the host "
                        "stand-in; simulated time in the tests; not QNX evidence.",
                   compiler=Path(cxx).name, compiler_version=version, flags=flags, link=link,
                   site_model=dict(path="include/lwfc/site_model.inc", sha256_lf=lf_sha256(gen_model.OUT),
                                   site_sha256=lf_sha256(gen_model.SITE)),
                   source_sha256_lf={name: lf_sha256(ROOT / name)
                                     for name in HEADERS + QNX_HEADERS + TEST_SOURCES + HOST_SOURCES + TOOLS},
                   output_sha256={name: sha256(OUT / name) for name in outputs}, fixture=fx,
                   test=tests["test_lwfc"], test_qnx_logic=tests["test_lwfc_qnx"])
    (OUT / "build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("receipt", (OUT / "build.json").relative_to(ROOT).as_posix())
    failed = {k: v["exit_code"] for k, v in tests.items() if v["exit_code"]}
    if failed:
        raise SystemExit("build_lwfc: tests failed %s" % failed)


def build_replay(core_dir):
    """lwfc_host against a frozen earlier core: DIR/lwfc/ only (no -Iinclude), so a file missing from the copy fails the
    compile instead of falling back to the current core. build.json records the copy's LF digests under the
    include/lwfc/ names that check_lwfc.py's replay provenance compares with a run's recorded core."""
    cxx = host_compiler()
    if not cxx:
        raise SystemExit("build_lwfc: no C++17 compiler; set CXX")
    core = Path(core_dir).resolve()
    files = sorted(p for p in (core / "lwfc").glob("*") if p.is_file())
    if not files:
        raise SystemExit("build_lwfc: %s/lwfc/ holds no core files" % core_dir)
    out = ROOT / "build" / ("lwfc-host-" + core.name)
    out.mkdir(parents=True, exist_ok=True)
    exe = ".exe" if WIN else ""
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-ffp-contract=off", "-I" + core.relative_to(ROOT).as_posix()]
    link = ["-static"] if WIN else []
    libs = ["-lws2_32"] if WIN else []
    binary = out / ("lwfc_host" + exe)
    r = run([cxx, *flags, HOST_SOURCES[0], "-o", binary.relative_to(ROOT).as_posix(), *link, *libs], cwd=ROOT)
    if r.returncode:
        raise SystemExit("build_lwfc: compile failed for %s against %s" % (HOST_SOURCES[0], core_dir))
    version = subprocess.check_output([cxx, "--version"], text=True).splitlines()[0].strip()
    sources = {"include/lwfc/" + p.name: lf_sha256(p) for p in files}
    sources[HOST_SOURCES[0]] = lf_sha256(ROOT / HOST_SOURCES[0])
    receipt = dict(schema="loadwise-lwfc-host-build/2", target="host-replay", platform=sys.platform,
                   note="Host replay tool built against a frozen earlier portable core (" + core.relative_to(ROOT).as_posix() +
                        "/lwfc/), to replay journals that core wrote; not QNX evidence.",
                   core=core.relative_to(ROOT).as_posix(), compiler=Path(cxx).name, compiler_version=version, flags=flags,
                   link=link, source_sha256_lf=sources, output_sha256={binary.name: sha256(binary)})
    (out / "build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("receipt", (out / "build.json").relative_to(ROOT).as_posix())


def elf_x86_64(path):
    head = Path(path).read_bytes()[:20]
    # ELF magic, 64-bit class, little endian, e_machine 62 (EM_X86_64)
    return head[:4] == b"\x7fELF" and head[4] == 2 and head[5] == 1 and int.from_bytes(head[18:20], "little") == 62


def build_qnx(target):
    qxx = shutil.which("q++")
    if not qxx or not os.environ.get("QNX_TARGET"):
        raise SystemExit("build_lwfc: q++ is not on PATH; run inside the QNX SDP environment (qnxsdp-env.bat or "
                         "qnxsdp-env.sh) so q++ and QNX_TARGET are set")
    check_site_model()
    out = ROOT / "build" / target / "lwfc"
    out.mkdir(parents=True, exist_ok=True)
    flags = ["-V" + target, "-D_QNX_SOURCE", "-std=c++17", "-O2", "-Wall", "-Wextra", "-ffp-contract=off", "-Iinclude"]
    commands, warnings = {}, {}
    for binary, (source, libs) in QNX_PROCESSES.items():
        target_path = out / binary
        if target_path.exists():
            target_path.unlink()
        argv = ["q++", *flags, source, "-o", target_path.relative_to(ROOT).as_posix(), *libs]
        print("+", subprocess.list2cmdline(argv), flush=True)
        r = subprocess.run([qxx, *argv[1:]], cwd=ROOT, capture_output=True, text=True)
        text = (r.stdout or "") + (r.stderr or "")
        sys.stdout.write(text)
        warnings[binary] = [l for l in text.splitlines() if "warning:" in l]
        if r.returncode or not target_path.is_file():
            raise SystemExit("build_lwfc: q++ failed for %s (exit %d)" % (source, r.returncode))
        if not elf_x86_64(target_path):
            raise SystemExit("build_lwfc: %s is not an x86-64 ELF" % binary)
        commands[binary] = argv
    count = sum(len(v) for v in warnings.values())
    if count:
        raise SystemExit("build_lwfc: %d compiler warning(s); the QNX build must be warning-free" % count)
    version = subprocess.run([qxx, "--version"], capture_output=True, text=True).stdout.strip().replace("\t", " ")
    sources = [s for s, _ in QNX_PROCESSES.values()]
    receipt = dict(
        schema="loadwise-lwfc-qnx-build/1", target=target, platform=sys.platform,
        note="Cross-compiled with the QNX SDP 8.0 q++ on the build host; nothing was run. These ELFs become QNX evidence "
             "only after they are copied to the guest, their SHA-256 compared there and the set started by lwfc_super.",
        compiler="q++", compiler_version=" ".join(version.split()), flags=flags,
        libraries={b: libs for b, (_, libs) in QNX_PROCESSES.items()}, commands=commands,
        warnings=count,
        site_model=dict(path="include/lwfc/site_model.inc", sha256_lf=lf_sha256(gen_model.OUT),
                        site_sha256=lf_sha256(gen_model.SITE)),
        source_sha256_lf={name: lf_sha256(ROOT / name) for name in HEADERS + QNX_HEADERS + sources + TOOLS},
        elf_sha256={b: sha256(out / b) for b in QNX_PROCESSES},
        elf_bytes={b: (out / b).stat().st_size for b in QNX_PROCESSES},
        guest_layout=dict(folder=contract.REMOTE_DIR.format(run="<run>") + "/",
                          start="lwfc_super " + (contract.SUPER_ARGS + " " + contract.SUPER_BIND_ARGS).format(
                              run="<run>", dir=contract.REMOTE_DIR.format(run="<run>"), port=contract.UDP_PORT, bind="<guest address>"),
                          journal=contract.REMOTE_DIR.format(run="<run>") + "/" + contract.JOURNAL))
    (out / "build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    for b in QNX_PROCESSES:
        print("%-14s %s" % (b, receipt["elf_sha256"][b]))
    print("receipt", (out / "build.json").relative_to(ROOT).as_posix())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true", help="build and test on this host")
    parser.add_argument("--qnx-target", choices=["gcc_ntox86_64"],
                        help="cross-compile the QNX process set with q++ (inside the SDP environment)")
    parser.add_argument("--replay-core", metavar="DIR",
                        help="build only lwfc_host against the frozen core DIR/lwfc/ into build/lwfc-host-<name of DIR>/")
    args = parser.parse_args()
    if not args.host and not args.qnx_target and not args.replay_core:
        parser.error("select --host, --replay-core or --qnx-target")
    if args.host:
        build_host()
    if args.replay_core:
        build_replay(args.replay_core)
    if args.qnx_target:
        build_qnx(args.qnx_target)


if __name__ == "__main__":
    main()
