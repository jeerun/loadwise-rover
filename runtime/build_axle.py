"""Build the separate LWAXLE1 fixture using a host compiler or a sourced QNX SDP."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx-target", choices=["gcc_ntox86_64", "gcc_ntoaarch64le"])
    args = parser.parse_args()
    cxx = shutil.which("q++") if args.qnx_target else compiler()
    if not cxx:
        parser.error("Source the installed SDP or bootstrap the host compiler.")
    directory = ROOT / "build" / (args.qnx_target or "axle-host")
    directory.mkdir(exist_ok=True, parents=True)
    source = ROOT / "runtime/axle_reference.cpp"
    output = directory / ("axle_reference.exe" if sys.platform == "win32" and not args.qnx_target else "axle_reference")
    flags = ["-std=c++17", "-O2", "-Wall", "-Wextra"]
    if args.qnx_target:
        flags.insert(0, "-V" + args.qnx_target)
    elif sys.platform == "win32":
        flags.append("-static")
    argv = [str(cxx), *flags, str(source.relative_to(ROOT)), "-o", str(output.relative_to(ROOT))]
    subprocess.run(argv, cwd=ROOT, check=True)
    receipt = dict(compiler=Path(cxx).name, compiler_version=subprocess.check_output([cxx,"--version"], text=True).splitlines()[0],
                   flags=flags, target=args.qnx_target or "host", source_lf_sha256=source_sha256(source),
                   binary_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
    (directory / "axle-build.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt,indent=2))
    if not args.qnx_target:
        from check_axle import exercise
        print(json.dumps(exercise([str(output)])))


if __name__ == "__main__":
    main()
