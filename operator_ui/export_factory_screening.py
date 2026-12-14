"""Produce one local screening page for the private Factory Relay cut."""
import argparse
import json
from pathlib import Path

from scripts.check_factory_relay_cut import BASE, MOVIE, SITE, captions, inputs, read, require, verify
from scripts.check_reach_short import digest, sha


PLAYER = "Start-Here.html"
STILLS = {
    "Judge/LoadWise-Factory-Relay-Cover.jpg": "d9331860e11328540aba5f652918c0df19e7fd0016b709d36373c4e6c5350870",
    "Judge/LoadWise-Rover.png": "429521f4384fab848742f92629eb1f8ed91529128676e278f058f2a793557acd",
}
# First frames in the chapter table / six verified cut spans.
POINTS = (
    (0, None, "Dispatch five robots"),
    (3, None, "Stop one forklift"),
    (6, None, "A pallet out of line"),
    (8, "rack", "Would it tip?"),
    (8, "hold", "Wait for QNX clearance"),
    (8, "board", "Hand the box to PT1"),
    (13, None, "Lose the traffic manager"),
    (15, None, "Inspect the failed check"),
)


def render(record):
    require(record["file"] == MOVIE+".mp4" and digest(record["sha256"]) and
            isinstance(record["bytes"], int) and record["bytes"] > 0, "Missing upload identity")
    mix = inputs()
    spans = read(BASE/"spans.json")
    marks = {}
    index = mix["chapters"][8][0]
    for shot in spans:
        marks[shot["key"]] = index
        index += shot["frames"]
    require(index == mix["chapters"][9][0], "Wrong edit boundaries")
    scenes = []
    for chapter, key, title in POINTS:
        frame = marks[key] if key else mix["chapters"][chapter][0]
        scenes.append([frame, title])
    require([r[0] for r in scenes] == sorted({r[0] for r in scenes}), "Duplicate or unordered chapter")
    data = dict(scenes=scenes, chapters=mix["chapters"], frames=mix["frames"], fps=mix["fps"],
                bytes=record["bytes"], sha=record["sha256"],
                cues=list(captions(BASE/(MOVIE+".srt"))))
    template = Path(__file__).with_name("static")/"factory_screening.html"
    source = template.read_text(encoding="utf8")
    for token, value in [("@MOVIE@", MOVIE), ("@MAP@", SITE),
                         ("@SCREENING@", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c"))]:
        require(token in source, "Unbound screening template")
        source = source.replace(token, value)
    return source.encode("utf8")


def confirm(folder):
    report = read(BASE/"verified.json")
    verify(report, inputs(), folder/"Judge")
    for name, expected in STILLS.items():
        require(sha(folder/name) == expected, f"Unexpected cover or link {name}")
    for filename in (
        "Open-Delivery.html", "Open-Lift-Review.html", "LoadWise-Wheel-Loads.html",
        "Open-Tire-Camera.html", "Screens/To-West.jpg", "Screens/Twin-stop.jpg",
        "Screens/Recorded-Pick.jpg", "Screens/Tire-Camera.jpg",
    ):
        require((folder/filename).is_file(), f"Missing companion {filename}")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    target = args.folder/PLAYER
    content = render(confirm(args.folder))
    if args.check:
        require(target.read_bytes() == content, "Different player")
    else:
        with target.open("xb") as out:
            out.write(content)
    print("PASS", PLAYER, len(content), "bytes, eight scene links, 52 captions and private media")
