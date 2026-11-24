"""Make an offline 3D viewer of the eight falls in which QNX issued the scout's commands.

The recordings are those of results/scout-arm: the scout whose hand slides have guide members, pushed
backward and forward, with its levers and with wheels only, at solver steps of 1 and 2 ms.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_scout_floor import STATIC, recovery_catalog

STUDY = ROOT / "results/scout-arm"
OUTPUT = ROOT / "submission/Scout-QNX.html"
SCRIPTS = ("scout_live_scene", "scout_floor_art", "scout_floor_scene", "scout_floor_recording", "scout_floor")
FALLS = {"back": "backward", "front": "forward"}
RESPONSES = {"lever": "levers", "wheels": "wheels only"}
FIRST = "recovery-back-lever-1ms"
# This page holds one course. Its selector and the shortcut to the handling course would lead nowhere.
STYLE = ("label:has(#floorCourse),#handlingShortcut{display:none!important}"
         "#qnxNote{margin:0;padding:6px 13px;background:#e2efe4;border:1px solid #a5afa1;border-top:0;color:#22604a;font:600 12px/1.4 Consolas,monospace}"
         "@media(max-width:650px){#qnxNote{padding:5px 7px;font-size:10px}}")


def swap(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError("The factory viewer template changed near: " + old[:60])
    return text.replace(old, new)


def page(catalog, guest, replies):
    """The standalone viewer around a catalog keyed recovery-<fall>-<response>-<step>ms."""
    target = f"{guest['system']} {guest['release']}"
    text = (STATIC / "scout_floor.html").read_text(encoding="utf-8")
    text = swap(text, "<title>Machine aisle · LoadWise Rover</title>", "<title>Scout on QNX commands · LoadWise Rover</title>")
    text = swap(text, "<span>Factory drive</span>", "<span>QNX replay</span>")
    # The viewer builds a recording's name from this field and the step, so the fall direction rides in its value.
    options = "".join(f'<option value="{fall}-{response}">Falls {FALLS[fall]} · {RESPONSES[response]}</option>'
                      for response in RESPONSES for fall in FALLS)
    text = swap(text, 'hidden>Response <select id="recoveryPolicy"><option value="lever">Wheel + lever control</option><option value="wheels">Wheels only</option></select>',
                f'hidden>Fall <select id="recoveryPolicy">{options}</select>')
    text = swap(text, "The recovery course adds two hinged levers to that same chassis.",
                "The recovery course adds two hinged levers to that same chassis. Here each hand slide also has its guide: one lift column "
                "on the right with a cross-arm to both hands, a tail on each reach rail and a rod on each grip pad. The hands slide and do "
                "not turn, so they stay square to the body through a fall.")
    text = swap(text, "The controller runs on the simulation host.",
                f"A native process on the {target} {guest['processor']} guest issued every wheel torque and "
                "lever reference in these recordings. The hand and hinge servos, the travel schedule and the physics ran on the simulation host.")
    text = swap(text, '<div class="controls">',
                f'<p id="qnxNote">{target} issued every wheel torque and lever reference in this recording · '
                f'{replies:,} replies, each equal to the host law</p><div class="controls">')
    css = (STATIC / "scout_floor.css").read_text(encoding="utf-8")
    text = swap(text, '<link rel="stylesheet" href="scout_floor.css">', f"<style>{css}{STYLE}</style>")
    entries = json.dumps(catalog, separators=(",", ":")).replace("<", "\\u003c")
    text = swap(text, '<script src="scout_live_scene.js">',
                '<script type="application/json" id="factory-recordings">' + entries + '</script><script src="scout_live_scene.js">')
    for script in SCRIPTS:
        source = (STATIC / (script + ".js")).read_text(encoding="utf-8")
        if script == "scout_floor_recording":
            # The shared loader opens on the run of the earlier study. This page has no run of that name.
            source = swap(source, '"recovery-lever-1ms"', json.dumps(FIRST), 2)
        text = swap(text, f'<script src="{script}.js"></script>', "<script>" + source + "</script>")
    if "<script src=" in text or 'href="scout_floor.css"' in text or FIRST not in catalog:
        raise ValueError("Unbundled asset or missing first recording in the offline viewer")
    return text.encode()


def recordings():
    audit = json.loads((STUDY / "audit.json").read_bytes())
    catalog, replies, guests = {}, set(), set()
    for fall in FALLS:
        for key, item in recovery_catalog(STUDY / "native" / fall, "motion").items():
            name = key.removeprefix("recovery-")
            run = audit["cells"][f"{fall}-{name}"]["qnx"]
            receipt = json.loads((STUDY / "native" / fall / name / "native.json").read_bytes())
            if (receipt["status"] != "completed" or not receipt["session_id"] == item["result"]["run_id"] == run["session_id"]
                    or not run["native_replies"] == run["replies_equal_to_host_law"] == run["host_replay_replies"] == receipt["samples"]
                    or receipt["guest_identity"]["system"] != "QNX" or run["events"]["recovered_s"] != item["result"]["recovered_s"]
                    or receipt["direction"] != fall or run["recovered"] != (item["result"]["recovered_s"] is not None)
                    or run["specimen_first_floor_contact_s"] != item["result"]["first_specimen_floor_s"]):
                raise ValueError(f"Recording is not a complete, fully matched native trial: {fall}/{name}")
            replies.add(run["native_replies"])
            guest = receipt["guest_identity"]
            guests.add((guest["system"], guest["release"], guest["processor"]))
            item["scene"]["scenarios"] = ["recovery"]
            item["result"].update(decision_producer=f"{guest['system']} {guest['release']} {guest['processor']} scout governor",
                                  native_replies=run["native_replies"], guest_binary_sha256=run["guest_binary_sha256"], fall=fall,
                                  rest_pitch_deg=run["rest_pitch_deg"], arm_first_floor_contact_s=run["arm_first_floor_contact_s"])
            summary = item["result"]["summary"]
            if run["arm_first_floor_contact_s"] is not None:
                summary += (f" The hands met the floor at {run['arm_first_floor_contact_s']:.2f} s and the specimen came within "
                            f"{run['lowest_specimen_bottom_after_disturbance_m']*1000:.1f} mm of it.")
            item["result"]["summary"] = summary + f" QNX issued all {run['native_replies']:,} wheel and lever commands of this run."
            catalog[f"recovery-{fall}-{name}"] = item
    if (set(catalog) != {f"recovery-{fall}-{response}-{step}ms" for fall in FALLS for response in RESPONSES for step in (1, 2)}
            or len(replies) != 1 or len(guests) != 1):
        raise ValueError("Eight native recordings from one guest with the same number of replies are required")
    return catalog, guest, replies.pop()


def render():
    return page(*recordings())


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
