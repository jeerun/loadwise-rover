"""Make one small placement-picker strip from the reviewed factory photographs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from scripts.check_review_master import tools_for

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "operator_ui/static"
STRIP = FOLDER / "workcell_surfaces.jpg"
RECEIPT = FOLDER / "workcell_surfaces.json"
SOURCES = ["pallet-rack/slots/F-N2-L3-B5/entry.jpg", "pallet-rack/slots/F-N1-L1-B2/placed.jpg",
           "handoff-conveyor/handoff.jpg", "factory-square/rail-film/shuttle.jpg"]


def manifest():
    files = [ROOT / "results/endurance-review" / name for name in SOURCES]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def read_strip():
    receipt = json.loads(RECEIPT.read_bytes())
    strip = STRIP.read_bytes()
    if receipt != {"sources": manifest(), "strip_sha256": hashlib.sha256(strip).hexdigest()}:
        raise ValueError("Regenerate the factory placement photographs")
    return strip


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check:
        sources = manifest()
        cmd = [tools_for(None)[0], "-v", "error", "-y"]
        for name in sources:
            cmd.extend(["-i", str(ROOT / name)])
        filters = [f"[{i}:v]scale=260:150:force_original_aspect_ratio=increase,crop=260:150,setsar=1[p{i}]"
                   for i in range(len(sources))]
        filters.append("[p0][p1][p2][p3]hstack=inputs=4")
        subprocess.run(cmd + ["-filter_complex", ";".join(filters), "-frames:v", "1", "-q:v", "4", str(STRIP)],
                       check=True)
        RECEIPT.write_text(json.dumps({"sources": sources, "strip_sha256": hashlib.sha256(STRIP.read_bytes()).hexdigest()},
                                      indent=2) + "\n", encoding="utf-8")
    print(f"{len(read_strip()):,} bytes · four registered workcell photographs")
