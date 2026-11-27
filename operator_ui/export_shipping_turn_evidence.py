"""Build the offline Shipping F wheel-load and QNX evidence desk."""
import argparse
import hashlib
from pathlib import Path

from operator_ui.shipping_turn_evidence import BASE, CASES, build_evidence, encode


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "submission/Shipping-Turn-Evidence.html"
TEMPLATE = ROOT / "operator_ui/static/shipping_turn_evidence.html"


def render():
    template = TEMPLATE.read_text(encoding="utf-8")
    marker = "@@TURN_EVIDENCE_JSON@@"
    if template.count(marker) != 1:
        raise ValueError("Expected one measured-data attachment in the turn evidence desk")
    data = encode(build_evidence()).decode("utf-8").replace("<", "\\u003c")
    return template.replace(marker, data).encode("utf-8")


def sources():
    """Public downloads. Keep command journals and poses individually addressable."""
    repeat = BASE / "recheck-20261127"
    paths = [BASE / name for name in ("plan.json", "report.json", "commissioning/native-replay.json")]
    paths.append(repeat / "report.json")
    trials = [(BASE / case, mode) for case, (mode, _, _) in CASES.items()]
    trials.extend((repeat / case, "HOST_DIRECT") for case in ("direct-low", "direct-high", "direct-high-fine"))
    for folder, authority in trials:
        names = ["trial.json", "world.sdf", "trace.csv", "poses.json.gz"]
        names.extend(["native.json", "wire.json.gz"] if authority == "QNX" else ["controller.json"])
        paths.extend(folder / name for name in names)
    downloads = ROOT / "results/endurance-review/shipping-loaded-turn/downloads"
    paths.extend(downloads / filename for filename in ("contacts.tar.xz", "actuation.tar.xz"))
    return {path.relative_to(ROOT).as_posix(): path.read_bytes() for path in paths}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    page = render()
    if args.check:
        if PAGE.read_bytes() != page:
            parser.exit(1, "Regenerate Shipping-Turn-Evidence.html from the registered records\n")
    else:
        PAGE.write_bytes(page)
    print(PAGE.name, len(page), "bytes", hashlib.sha256(page).hexdigest())
