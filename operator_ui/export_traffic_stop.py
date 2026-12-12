"""Create one self-contained Shift F viewer with no guest or GPU dependencies."""
import argparse
import base64
import json
from pathlib import Path

from operator_ui.traffic_stop import records
from operator_ui.traffic_stop_optics import photographs

STATIC = Path(__file__).resolve().parent / "static"
PAGE = "submission/Traffic-Stop.html"


def inline(source):
    return json.dumps(source, separators=(",", ":"), ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")


def render():
    trace = records()
    atlas = {name: base64.b64encode(image).decode("ascii") for name, image in photographs(trace).items()}

    def read(extension):
        return (STATIC/("traffic_stop." + extension)).read_text(encoding="utf-8")

    return (read("html").replace("@@STYLE@@", read("css")).replace("@@SCRIPT@@", read("js"))
            .replace("@@TRACE@@", inline(trace)).replace("@@IMAGES@@", inline(atlas)).encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/traffic-stop/Traffic-Stop.html"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = render()
    if args.check:
        if not args.output.is_file() or data != args.output.read_bytes():
            parser.exit(1, "Regenerate the portable traffic stop from the registered observations\n")
    else:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_bytes(data)
    print(f"{args.output} {len(data):,} bytes")


if __name__ == "__main__":
    main()
