"""Build the next LWFC build: the registered sources with the files of runtime/lwfc/next/overlay/ laid over them.

    python runtime/lwfc/next/build_next.py --list                      # the overlay against the registered sources
    python runtime/lwfc/next/build_next.py --host                      # host build and tests of the overlaid tree
    python runtime/lwfc/next/build_next.py --qnx-target gcc_ntox86_64  # inside the QNX SDP environment (q++)

The repository's own LWFC sources (include/lwfc, runtime/lwfc/lwfc_*.cpp, runtime/lwfc/build_lwfc.py) are those of the
registered build: the registered runs, the Factory Control page, the policy floor's test and the film record bind
them byte for byte, so they do not change. The next build is made beside them. This script copies the files the
build reads into build/lwfc-next/tree/, copies every file of the overlay over its namesake there, and runs that
tree's runtime/lwfc/build_lwfc.py with the arguments given, so each program is still built by one q++ command from
its one .cpp with -Iinclude, and the build receipt names the sources by their usual paths.

Outputs (under build/, never committed):
  build/lwfc-next/tree/                   the assembled tree
  build/lwfc-next/host/build.json         receipt of the host build and its tests (--host)
  build/gcc_ntox86_64/lwfc-next/          the five ELFs and build.json (--qnx-target); give this folder to
                                          runtime/lwfc/run_shift.py as --bundle

Nothing here runs on a guest. An ELF becomes QNX evidence only when a run deploys it and keeps its receipt.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = Path(__file__).resolve().parent / "overlay"
TREE = ROOT / "build/lwfc-next/tree"
# What runtime/lwfc/build_lwfc.py reads: the headers, the programs and tools beside it, the tests, and the inputs of
# the site model and of the dispatch fixture. A folder is copied whole; "*" copies the files directly inside one.
INPUTS = ("include/lwfc", "runtime/lwfc/*", "tests/lwfc", "results/endurance-v2/square-dispatch",
          "operator_ui/static/square_fleet_dispatch.js", "sim/square_equipment.json")


def lf_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def overlay_files():
    """Repository paths that the overlay replaces, each of which must be a file of the registered tree."""
    names = sorted(p.relative_to(OVERLAY).as_posix() for p in OVERLAY.rglob("*") if p.is_file())
    missing = [name for name in names if not (ROOT / name).is_file()]
    if missing:
        raise SystemExit("build_next: the overlay holds files without a namesake in the tree: " + ", ".join(missing))
    if not names:
        raise SystemExit("build_next: the overlay is empty")
    return names


def assemble():
    """build/lwfc-next/tree/: the inputs of the build, then the overlay over them. Returns the overlaid paths."""
    names = overlay_files()
    if TREE.exists():
        shutil.rmtree(TREE)
    for item in INPUTS:
        if item.endswith("/*"):
            source = ROOT / item[:-2]
            (TREE / item[:-2]).mkdir(parents=True, exist_ok=True)
            for path in sorted(source.iterdir()):
                if path.is_file():
                    shutil.copyfile(path, TREE / item[:-2] / path.name)
        elif (ROOT / item).is_dir():
            shutil.copytree(ROOT / item, TREE / item)
        else:
            (TREE / item).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / item, TREE / item)
    for name in names:
        if not (TREE / name).is_file():
            raise SystemExit("build_next: %s is overlaid but is no input of the build" % name)
        shutil.copyfile(OVERLAY / name, TREE / name)
    return names


def listing():
    for name in overlay_files():
        print("%s  registered %s  next %s" % (name, lf_sha256(ROOT / name)[:12], lf_sha256(OVERLAY / name)[:12]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true", help="print the overlaid files with the digests of both versions")
    mode.add_argument("--host", action="store_true", help="host build and tests of the overlaid tree")
    mode.add_argument("--qnx-target", choices=["gcc_ntox86_64"], help="cross-compile the overlaid tree with q++")
    args = parser.parse_args()
    if args.list:
        listing()
        return 0
    names = assemble()
    print("build_next: %d overlaid files in %s" % (len(names), TREE.relative_to(ROOT).as_posix()), flush=True)
    forwarded = ["--host"] if args.host else ["--qnx-target", args.qnx_target]
    # The assembled build_lwfc.py puts its own tree first on sys.path. Modules outside the copied inputs, which
    # gen_model.py imports for the site model (runtime.square_dispatch and what it imports), come from the repository.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH", "")])),
               PYTHONDONTWRITEBYTECODE="1")
    code = subprocess.run([sys.executable, str(TREE / "runtime/lwfc/build_lwfc.py"), *forwarded], cwd=TREE, env=env).returncode
    if code:
        return code
    if args.host:
        out = ROOT / "build/lwfc-next/host"
        out.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TREE / "build/lwfc-host/build.json", out / "build.json")
    else:
        out = ROOT / "build" / args.qnx_target / "lwfc-next"
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(TREE / "build" / args.qnx_target / "lwfc", out)
    print("build_next: receipt " + (out / "build.json").relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
