"""Add the registered pallet workcell to the existing five-vehicle dispatch map."""
import argparse
import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "submission/Fleet-Dispatch.html"
PAGE = ROOT / "submission/Pallet-Fleet.html"
SCRIPT = ROOT / "operator_ui/static/pallet_fleet.js"


def render():
    original = BASE.read_bytes()
    if original.count(b"</body>") != 1 or b'id="palletFleetEdition"' in original:
        raise ValueError("Expected the original fleet dispatch map with one body")
    source = hashlib.sha256(original).hexdigest().encode("ascii")
    code = SCRIPT.read_text(encoding="utf-8").encode("utf-8")
    block = b'<script id="palletFleetEdition" data-fleet-sha256="' + source + b'">\n' + code + b'\n</script>\n'
    return original.replace(b"</body>", block + b"</body>")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = render()
    if args.check:
        if PAGE.read_bytes() != data:
            raise SystemExit("Regenerate submission/Pallet-Fleet.html")
    else:
        PAGE.write_bytes(data)
    print(PAGE.name, len(data), "bytes", hashlib.sha256(data).hexdigest())
