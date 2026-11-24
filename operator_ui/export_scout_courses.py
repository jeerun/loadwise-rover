"""Make an offline 3D viewer of the scout's floor courses: the four recorded drives that use no hands.

The recordings and their scenes are taken unchanged from the catalog of the sealed factory page,
submission/Scout-Factory.html: the factory survey, the cable and ramp, and the two trolley crossings.
That page also holds the pick-and-place and fall recordings of the earlier hands. This one leaves them
out. The scout with guided hands is shown by the QNX replay page.
"""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_scout_floor import RESULTS, STATIC

SOURCE = ROOT / "submission/Scout-Factory.html"
OUTPUT = ROOT / "submission/Scout-Floor.html"
DRIVES = ("dispatch", "terrain", "crossing", "straight")
SCRIPTS = ("scout_live_scene", "scout_floor_art", "scout_floor_scene", "scout_floor_recording", "scout_floor")
# Courses that this page does not hold are disabled by the viewer. Leave them out of the list, with the shortcut to one of them.
STYLE = "#floorCourse option:disabled{display:none}#handlingShortcut{display:none!important}"


def swap(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError("The factory viewer template changed near: " + old[:60])
    return text.replace(old, new)


def drives():
    """The four driving recordings exactly as the factory page carries them, checked against the recording index."""
    index = json.loads((RESULTS / "factory-recordings.json").read_bytes())
    block = re.search(r'<script type="application/json" id="factory-recordings">(.*?)</script>', SOURCE.read_text(encoding="utf-8"), re.S)
    if block is None:
        raise ValueError("The factory page carries no recordings")
    sealed = json.loads(block.group(1))
    catalog = {}
    for key in DRIVES:
        item, record = sealed[key], index[key]
        raw = gzip.decompress(base64.b64decode(item["frames_gzip"]))
        rows = [json.loads(line) for line in raw.splitlines()]
        if (hashlib.sha256(raw).hexdigest() != record["journal_sha256"] or item["scene"]["world_sha256"] != record["world_sha256"]
                or any(row["case"] != key or row["session_id"] != record["run_id"] for row in rows)
                or any(link["name"].startswith(("pad_", "forearm_", "carriage_")) for link in item["scene"]["links"])):
            raise ValueError("The factory page's recording differs from the index, or it shows hands: " + key)
        catalog[key] = {"scene": dict(item["scene"], scenarios=list(DRIVES)), "frames_gzip": item["frames_gzip"]}
    return catalog


def render():
    text = (STATIC / "scout_floor.html").read_text(encoding="utf-8")
    text = swap(text, "<title>Machine aisle · LoadWise Rover</title>", "<title>Scout floor courses · LoadWise Rover</title>")
    text = swap(text, "<span>Factory drive</span>", "<span>Floor courses</span>")
    text = swap(text, "Gazebo supplies the chassis, wheels, machine housings and moving mechanism poses. The handling course includes two lifting wrists, "
                      "a loose specimen and two fixed supports. The recovery course adds two hinged levers to that same chassis.",
                "Gazebo supplies the chassis, wheels, machine housings and trolley poses. These four drives use the scout without its hands.")
    css = (STATIC / "scout_floor.css").read_text(encoding="utf-8")
    text = swap(text, '<link rel="stylesheet" href="scout_floor.css">', f"<style>{css}{STYLE}</style>")
    entries = json.dumps(drives(), separators=(",", ":")).replace("<", "\\u003c")
    text = swap(text, '<script src="scout_live_scene.js">',
                '<script type="application/json" id="factory-recordings">' + entries + '</script><script src="scout_live_scene.js">')
    for script in SCRIPTS:
        source = (STATIC / (script + ".js")).read_text(encoding="utf-8")
        if script == "scout_floor_recording":
            # The shared loader opens on a fall recording. This page holds none and opens on the factory survey.
            source = swap(source, '"recovery-lever-1ms"', json.dumps(DRIVES[0]), 2)
        text = swap(text, f'<script src="{script}.js"></script>', "<script>" + source + "</script>")
    if "<script src=" in text or 'href="scout_floor.css"' in text:
        raise ValueError("Unbundled asset in the offline viewer")
    return text.encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    data = render()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != data:
            raise SystemExit("Regenerate the scout floor courses: python operator_ui/export_scout_courses.py")
    else:
        OUTPUT.write_bytes(data)
    print(f"{OUTPUT.name}  {len(data)} bytes  {hashlib.sha256(data).hexdigest()}")
