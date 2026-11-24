"""Make an offline 3D viewer of the scout runs in which QNX issued the commands.

The recordings are those of results/scout-balanced: the scout with guided hands and balance weights.
Two courses: the loaded fall, backward and forward, with levers and with wheels only, at solver steps
of 1 and 2 ms, and the whole factory transfer with specimens of 2, 4 and 8 g at 1 ms.
"""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_scout_floor import STATIC, recovery_catalog

STUDY = ROOT / "results/scout-balanced"
OUTPUT = ROOT / "submission/Scout-QNX.html"
SCRIPTS = ("scout_live_scene", "scout_floor_art", "scout_floor_scene", "scout_floor_recording", "scout_floor")
FALLS = {"back": "backward", "front": "forward"}
RESPONSES = {"lever": "levers", "wheels": "wheels only"}
MASSES_G = (2, 4, 8)
FIRST = "recovery-back-lever-1ms"
COURSES = ("recovery", "handling")
PHASES = {"grasp": "Grip", "lift": "Lift", "transfer": "Carry", "lower": "Lower", "release": "Release", "withdraw": "Withdraw", "settle": "Settle"}
# Courses that this page does not hold are disabled by the viewer. Leave them out of the list as well.
STYLE = ("#floorCourse option:disabled{display:none}#handlingOutcome{margin:8px 0 0;font-size:12px;max-width:570px}"
         "#qnxNote{margin:0;padding:6px 13px;background:#e2efe4;border:1px solid #a5afa1;border-top:0;color:#22604a;font:600 12px/1.4 Consolas,monospace}"
         "@media(max-width:650px){#qnxNote{padding:5px 7px;font-size:10px}}")


# The viewer sources are shared with the sealed factory page and stay as they are. This page changes them in three
# named places while it is built: the recording it opens on, and the two below.
# The shared viewer prints a recording's end result for the fall course only. This page prints it for a transfer too.
READINGS = '<dd id="effort">—</dd></div></dl></div>'
OUTCOME_PLACE = '<dd id="effort">—</dd></div></dl><p id="handlingOutcome"></p></div>'
SCALE_LINE = 'No scale reading";'
OUTCOME_LINE = '$("handlingOutcome").textContent=sceneInfo?.result?.summary??"";'
# With the hands at a fixture the camera pivots between the pads, beside the fixture's support and stand-off. Those
# then block every boom the shared camera guard tries, and the camera ends up millimetres from its pivot, inside the
# scout. This page then keeps the requested bearing and looks past that one fixture. Every other solid still
# shortens the boom.
CAMERA_GUARD = 'if(delta!==candidates[0])adjustment="alternate";'
CAMERA_PAST = ('else if(Math.hypot(...delta)<.025){const fixture=raw.obstacle.split("/")[0];'
               'delta=cap(wish,firstHit(pivot,wish,boxes.filter(b=>b.id.split("/")[0]!==fixture),radius));adjustment="past "+fixture;}')


def swap(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError("The factory viewer template changed near: " + old[:60])
    return text.replace(old, new)


def page(catalog, guest, replies):
    """The standalone viewer around a catalog of falls, recovery-<fall>-<response>-<step>ms, and transfers, handling-<mass>g."""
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
                "The recovery course adds two hinged levers to that same chassis. Here both courses use one vehicle: each hand slide has its "
                "guide, one lift column on the right with a cross-arm to both hands, a tail on each reach rail and a rod on each grip pad, "
                "and two weights inside the shell balance the column. The hands slide and do not turn, so they stay square to the body through a fall.")
    text = swap(text, "The controller runs on the simulation host.",
                f"A native process on the {target} {guest['processor']} guest issued every wheel torque and "
                "lever reference in these recordings. The hand and hinge servos, the travel schedule and the physics ran on the simulation host.")
    text = swap(text, READINGS, OUTCOME_PLACE)
    text = swap(text, '<div class="controls">',
                f'<p id="qnxNote">{target} issued every wheel torque and lever reference in this recording · '
                f'{" or ".join(f"{count:,}" for count in sorted(replies))} replies, each equal to the host law</p><div class="controls">')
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
        if script == "scout_floor_scene":
            source = swap(source, CAMERA_GUARD, CAMERA_GUARD + CAMERA_PAST)
        if script == "scout_floor":
            source = swap(source, SCALE_LINE, SCALE_LINE + OUTCOME_LINE)
        text = swap(text, f'<script src="{script}.js"></script>', "<script>" + source + "</script>")
    if "<script src=" in text or 'href="scout_floor.css"' in text or FIRST not in catalog:
        raise ValueError("Unbundled asset or missing first recording in the offline viewer")
    return text.encode()


def native(folder, run, item_id):
    """The receipt of one native trial, checked against the audit row that describes it."""
    receipt = json.loads((folder / "native.json").read_bytes())
    if (receipt["status"] != "completed" or not receipt["session_id"] == item_id == run["session_id"]
            or not run["native_replies"] == run["replies_equal_to_host_law"] == run["host_replay_replies"] == receipt["samples"]
            or receipt["guest_identity"]["system"] != "QNX" or run["events"] != receipt["events"]):
        raise ValueError("Recording is not a complete, fully matched native trial: " + folder.relative_to(STUDY).as_posix())
    return receipt


def transfer(mass, run):
    """One QNX-commanded transfer at 1 ms as a recording of the handling course."""
    trial = STUDY / "native" / "place" / f"{mass}g-1ms" / "motion"
    meta = json.loads((trial / "combined.json").read_bytes())

    def checked(filename):
        data = (trial / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != meta["artifact_sha256"][filename]:
            raise ValueError(f"Changed transfer artifact {mass}g/{filename}")
        return data
    scene, receipt, archive = json.loads(checked("geometry.json")), json.loads(checked("receipt.json")), checked("frames.ndjson.gz")
    raw = gzip.decompress(archive)
    rows = [json.loads(line) for line in raw.splitlines()]
    links = [link["name"] for link in scene["links"]]
    if (meta["course"] != "place" or meta["mass_g"] != mass or meta["step_s"] != .001 or meta["status"] != "complete"
            or len(rows) != receipt["physical_samples"] or hashlib.sha256(raw).hexdigest() != receipt["artifact_sha256"]["frames.ndjson"]
            or hashlib.sha256(checked("world.sdf")).hexdigest() != scene["world_sha256"]
            or rows[-1]["time_s"] != receipt["horizon_s"] or rows[0]["time_s"] != .01
            or any(row["session_id"] != meta["session_id"] or set(row["links"]) != set(links) or row["case"] != "handling" for row in rows)
            or any(b["time_s"] <= a["time_s"] for a, b in zip(rows, rows[1:]))):
        raise ValueError(f"Incomplete or discontinuous transfer recording {mass}g")
    first = {}
    for row in rows:
        first.setdefault(row["phase"], row["time_s"])
    markers = [{"label": title, "time_s": first[phase]} for phase, title in PHASES.items() if phase in first]
    at = lambda t: next(row["time_s"] for row in rows if row["time_s"] >= t)
    if run["first_receiver_contact_s"] is not None:
        markers.append({"label": "On the receiver", "time_s": at(run["first_receiver_contact_s"]), "event_s": run["first_receiver_contact_s"]})
    if run["first_specimen_floor_contact_s"] is not None:
        markers.append({"label": "Specimen hits floor", "time_s": at(run["first_specimen_floor_contact_s"]), "event_s": run["first_specimen_floor_contact_s"]})
    markers.sort(key=lambda event: event["time_s"])
    past = run["specimen_past_receiver_centre_m"]*1000
    verdict = (f"End result · The specimen rests on the receiving support, {past:.1f} mm past its centre." if run["deposited"]
               else f"End result · The specimen was released {past:.1f} mm past the centre of the receiving support and rests on the {run['specimen_rests_on']}.")
    return {"scene": scene, "frames_gzip": base64.b64encode(archive).decode("ascii"), "phase_markers": markers,
            "result": {"summary": verdict, "run_id": meta["session_id"], "deposited": run["deposited"], "specimen_rests_on": run["specimen_rests_on"],
                       "journal_sha256": hashlib.sha256(raw).hexdigest()}}


def recordings():
    audit = json.loads((STUDY / "audit.json").read_bytes())
    catalog, replies, guests = {}, set(), set()

    def add(key, item, folder, run):
        receipt = native(folder, run, item["result"]["run_id"])
        guest = receipt["guest_identity"]
        guests.add((guest["system"], guest["release"], guest["processor"]))
        replies.add(run["native_replies"])
        item["scene"]["scenarios"] = list(COURSES)
        item["result"].update(decision_producer=f"{guest['system']} {guest['release']} {guest['processor']} scout governor",
                              native_replies=run["native_replies"], guest_binary_sha256=run["guest_binary_sha256"])
        item["result"]["summary"] += f" QNX issued all {run['native_replies']:,} wheel and lever commands of this run."
        catalog[key] = item
        return guest

    for fall in FALLS:
        for key, item in recovery_catalog(STUDY / "native" / "fall" / fall, "motion").items():
            name = key.removeprefix("recovery-")
            run = audit["fall"][f"fall-{fall}-{name}"]["qnx"]
            if (run["recovered"] != (item["result"]["recovered_s"] is not None) or run["events"]["recovered_s"] != item["result"]["recovered_s"]
                    or run["specimen_first_floor_contact_s"] != item["result"]["first_specimen_floor_s"]):
                raise ValueError(f"The fall recording differs from its audit: {fall}/{name}")
            item["result"].update(fall=fall, rest_pitch_deg=run["rest_pitch_deg"], arm_first_floor_contact_s=run["arm_first_floor_contact_s"])
            if run["arm_first_floor_contact_s"] is not None:
                item["result"]["summary"] += (f" The hands met the floor at {run['arm_first_floor_contact_s']:.2f} s and the specimen came within "
                                              f"{run['lowest_specimen_bottom_after_disturbance_m']*1000:.1f} mm of it.")
            guest = add(f"recovery-{fall}-{name}", item, STUDY / "native" / "fall" / fall / name, run)
    for mass in MASSES_G:
        run = audit["place"][f"place-{mass}g-1ms"]["qnx"]
        add(f"handling-{mass}g", transfer(mass, run), STUDY / "native" / "place" / f"{mass}g-1ms", run)
    expected = {f"recovery-{fall}-{response}-{step}ms" for fall in FALLS for response in RESPONSES for step in (1, 2)} | {f"handling-{mass}g" for mass in MASSES_G}
    if set(catalog) != expected or len(guests) != 1:
        raise ValueError("Eight falls and three transfers from one guest are required")
    return catalog, guest, replies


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
