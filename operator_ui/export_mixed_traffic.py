"""Export the shared crossing as a standalone offline operator page."""
import argparse
import json
from pathlib import Path
from operator_ui.court_materials import read_textures


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui" / "static"
VENDOR = ROOT / "operator_ui" / "vendor" / "three-r160"
PAGE = ROOT / "submission" / "Mixed-Traffic.html"


def render():
    site = json.loads((ROOT / "sim" / "factory_square.json").read_bytes())
    sources = {
        "CSS": (STATIC / "mixed_traffic.css").read_text(encoding="utf-8"),
        "LAYOUT": json.dumps({"site": site, "materials": read_textures()}, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c"),
        "ENGINE": ("/*\n" + (VENDOR / "LICENSE").read_text(encoding="utf-8") + "\n*/\n"
                   + (VENDOR / "three.min.js").read_text(encoding="utf-8")),
        "MODEL": (STATIC / "mixed_traffic_model.js").read_text(encoding="utf-8"),
        "SCENE": (STATIC / "mixed_traffic_scene.js").read_text(encoding="utf-8"),
        "CONTROLS": (STATIC / "mixed_traffic.js").read_text(encoding="utf-8"),
    }
    page = (STATIC / "mixed_traffic.html").read_text(encoding="utf-8")
    for key, value in sources.items():
        token = f"@@{key}@@"
        if page.count(token) != 1:
            raise ValueError(f"Expected one {token} in the crossing page")
        page = page.replace(token, value)
    return page.encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PAGE)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = render()
    if args.check:
        if not args.out.exists() or args.out.read_bytes() != result:
            raise SystemExit(f"Regenerate {args.out} with python -m operator_ui.export_mixed_traffic")
        print(f"PASS {args.out.name}, {len(result):,} bytes")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(result)
        print(f"Wrote {args.out} ({len(result):,} bytes)")
