"""Make an offline 3D viewer of the four fall-and-recovery runs in which QNX issued the scout's commands."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_scout_floor import STATIC, recovery_catalog

STUDY = ROOT / "results/scout-native"
OUTPUT = ROOT / "submission/Scout-QNX.html"
SCRIPTS = ("scout_live_scene", "scout_floor_art", "scout_floor_scene", "scout_floor_recording", "scout_floor")
# This page holds one course. Its selector and the shortcut to the handling course would lead nowhere.
STYLE = ("label:has(#floorCourse),#handlingShortcut{display:none!important}"
         "#qnxNote{margin:0;padding:6px 13px;background:#e2efe4;border:1px solid #a5afa1;border-top:0;color:#22604a;font:600 12px/1.4 Consolas,monospace}"
         "@media(max-width:650px){#qnxNote{padding:5px 7px;font-size:10px}}")


def swap(text, old, new):
    if text.count(old) != 1:
        raise ValueError("The factory viewer template changed near: " + old[:60])
    return text.replace(old, new)


def render():
    audit = json.loads((STUDY / "audit.json").read_bytes())
    catalog = recovery_catalog(STUDY, "motion")
    replies, guests = set(), set()
    for key, item in catalog.items():
        name = key.removeprefix("recovery-")
        run = audit["runs"][name]
        receipt = json.loads((STUDY / name / "native.json").read_bytes())
        if (receipt["status"] != "completed" or not receipt["session_id"] == item["result"]["run_id"] == run["session_id"]
                or not run["native_replies"] == run["replies_equal_to_host_law"] == run["host_replay_replies"] == receipt["samples"]
                or receipt["guest_identity"]["system"] != "QNX" or run["events"]["recovered_s"] != item["result"]["recovered_s"]):
            raise ValueError("Recording is not a complete, fully matched native trial: " + name)
        replies.add(run["native_replies"])
        guest = receipt["guest_identity"]
        guests.add((guest["system"], guest["release"], guest["processor"]))
        item["scene"]["scenarios"] = ["recovery"]
        item["result"].update(decision_producer=f"{guest['system']} {guest['release']} {guest['processor']} scout governor",
                              native_replies=run["native_replies"], guest_binary_sha256=run["guest_binary_sha256"])
        item["result"]["summary"] += f" QNX issued all {run['native_replies']:,} wheel and lever commands of this run."
    if (set(catalog) != {f"recovery-{policy}-{step}ms" for policy in ("lever", "wheels") for step in (1, 2)}
            or len(replies) != 1 or len(guests) != 1):
        raise ValueError("Four native recordings from one guest with the same number of replies are required")
    text = (STATIC / "scout_floor.html").read_text(encoding="utf-8")
    text = swap(text, "<title>Machine aisle · LoadWise Rover</title>", "<title>Scout on QNX commands · LoadWise Rover</title>")
    text = swap(text, "<span>Factory drive</span>", "<span>QNX replay</span>")
    text = swap(text, "The controller runs on the simulation host.",
                f"A native process on the {guest['system']} {guest['release']} {guest['processor']} guest issued every wheel torque and "
                "lever reference in these recordings. The hand and hinge servos, the travel schedule and the physics ran on the simulation host.")
    text = swap(text, '<div class="controls">',
                f'<p id="qnxNote">{guest["system"]} {guest["release"]} issued every wheel torque and lever reference in this recording · '
                f'{replies.pop():,} replies, each equal to the host law</p><div class="controls">')
    css = (STATIC / "scout_floor.css").read_text(encoding="utf-8")
    text = swap(text, '<link rel="stylesheet" href="scout_floor.css">', f"<style>{css}{STYLE}</style>")
    entries = json.dumps(catalog, separators=(",", ":")).replace("<", "\\u003c")
    text = swap(text, '<script src="scout_live_scene.js">',
                '<script type="application/json" id="factory-recordings">' + entries + '</script><script src="scout_live_scene.js">')
    for script in SCRIPTS:
        text = swap(text, f'<script src="{script}.js"></script>', "<script>" + (STATIC / (script + ".js")).read_text(encoding="utf-8") + "</script>")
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
            raise SystemExit("Regenerate the QNX scout viewer: python operator_ui/export_scout_native.py")
    else:
        OUTPUT.write_bytes(data)
    print(f"{OUTPUT.name}  {len(data)} bytes  {hashlib.sha256(data).hexdigest()}")
