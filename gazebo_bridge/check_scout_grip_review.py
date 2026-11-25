"""Rebuild the grip/lift review from solver poses, contacts and independent host and QNX repeats."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.scout_grip_record import SOURCE, load_grip, require
from runtime.check_scout_balanced import summarise_place, verify_native
from scripts.evidence_compare import check_record

REVIEW = ROOT / "results/scout-grip-review"
MEASURES = ("session_id","mass_g","step_s","registered_lift","minimum_lift_rise_m","minimum_lift_clearance_m",
            "lift_bilateral_fraction","carry_bilateral_fraction","through_door_while_holding","physical_deposit",
            "specimen_rests_on","net_specimen_transfer_m","last_source_contact_s","first_receiver_contact_s",
            "hands_withdrawn_and_at_rest","peak_specimen_speed_mps","fully_qualified")


def measured(folder):
    result = summarise_place(folder)
    return {key:result[key] for key in MEASURES}


def build():
    data = load_grip()
    rows, links = data["frames"], data["links"]
    native = measured(ROOT / SOURCE / "motion")
    for key in MEASURES:
        check_record(data["summary"][key],native[key])
    # Use real display frame IDs, including the initial frame at 0.01 s.
    phases = (("approach",2.0),("both pads contact",3.60),("rising",5.0),("held above source",6.0),
              ("carry through aisle",15.0),("opening above receiver",33.60),("first rendered deposit",33.64),
              ("resting on receiver",38.40))
    cues = []
    for label, instant in phases:
        index, frame = min(enumerate(rows),key=lambda item:abs(item[1][0]-instant))
        time, seq, poses, gap, pitch, contacts, left, right = frame
        require(abs(time-instant)<1e-8,"Missing real review frame")
        pads=[poses[links.index(name)][:3] for name in ("pad_l","pad_r")]
        cues.append(dict(label=label,display_index=index,sequence=seq,physics_time_s=time,native_tick=round(time/.01),
                         specimen_xyz_m=poses[links.index("specimen")][:3],bottom_above_top_mm=gap,
                         pad_origins_apart_mm=1000*math.dist(*pads),contacts=contacts,pitch_deg=pitch,
                         wheel_torque_nm=[left,right]))
    require(cues[0]["contacts"]==4 and cues[3]["contacts"]==3 and cues[-1]["contacts"]==8,
            "The displayed start, lift and deposited frame lack their actual support contacts")
    fine = measured(ROOT / SOURCE.parent / "2g-1ms/motion")
    heavier = measured(ROOT / SOURCE.parent / "8g-2ms/motion")
    host_folder = REVIEW / "host-repeat"
    fresh = measured(host_folder)
    archive = json.loads((host_folder / "combined.json").read_bytes())
    for name, expected in archive["artifact_sha256"].items():
        require(hashlib.sha256((host_folder/name).read_bytes()).hexdigest()==expected,"Changed fresh repeat: "+name)
    require(archive["native_ticks"]==0 and archive["step_s"]==native["step_s"],
            "The independent host repeat has the wrong control mode or timestep")
    require(fresh["session_id"]!=native["session_id"] and fresh["mass_g"]==native["mass_g"],
            "The host repeat must be a separate instance of the same load")
    require(archive["artifact_sha256"]["world.sdf"]==data["summary"]["world_sha256"],"Changed repeat geometry")
    outcomes=("registered_lift","through_door_while_holding","physical_deposit","hands_withdrawn_and_at_rest",
              "fully_qualified","specimen_rests_on")
    require(all(fresh[key]==native[key] for key in outcomes),"Independent solver replay changed the outcome")
    native_folder = REVIEW / "repeat-native"
    repeat = measured(native_folder / "motion")
    repeat_native = json.loads((native_folder / "native.json").read_bytes())
    replay = verify_native(native_folder)
    require(len({repeat["session_id"], fresh["session_id"], native["session_id"]})==3,
            "The fresh host and QNX repeats must have distinct sessions")
    require(repeat_native["artifact_sha256"]["motion/world.sdf"]==data["summary"]["world_sha256"] and
            replay["guest_binary_sha256"]==data["native"]["binary_sha256"] and
            replay["native_replies"]==replay["host_replay_replies"]==data["native"]["commands"],
            "Model, binary or native control ticks differ between repeat and source")
    require(all(repeat[key]==native[key] for key in outcomes),"The independent native repeat changed the result")
    specimen=next(link for link in data["geometry"]["links"] if link["name"]=="specimen")
    size=next(v["size"] for v in specimen["visuals"] if v["type"]=="box" and v["name"]=="loose")
    return dict(schema="loadwise-scout-grip-review/1",source=SOURCE.as_posix(),run_id=data["run_id"],
                links=links,display_frames=len(rows),native=data["native"],specimen_size_m=size,
                events_s=data["events"],source_sha256=data["source_sha256"],cues=cues,
                contact_bits={"left pad":1,"right pad":2,"source table":4,"receiver":8},
                selected_native=native,finer_native=fine,heavier_native=heavier,
                native_repeat=dict(source=native_folder.relative_to(ROOT).as_posix(),record=repeat,
                                   receipt_sha256=hashlib.sha256((native_folder/"native.json").read_bytes()).hexdigest(),
                                   replay=replay,command_journal_sha256=repeat_native["artifact_sha256"]["exchange.jsonl.gz"],
                                   lift_clearance_difference_m=repeat["minimum_lift_clearance_m"]-native["minimum_lift_clearance_m"],
                                   transfer_difference_m=repeat["net_specimen_transfer_m"]-native["net_specimen_transfer_m"]),
                host_repeat=dict(source="results/scout-grip-review/host-repeat",record=fresh,
                                 companion_sha256=hashlib.sha256((host_folder/"combined.json").read_bytes()).hexdigest(),
                                 lift_clearance_difference_m=fresh["minimum_lift_clearance_m"]-native["minimum_lift_clearance_m"],
                                 transfer_difference_m=fresh["net_specimen_transfer_m"]-native["net_specimen_transfer_m"]))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write",action="store_true",help="Refresh the review after verifying all source evidence.")
    args=cli.parse_args()
    result=build()
    path=REVIEW/"physics.json"
    if args.write:path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    else:check_record(json.loads(path.read_bytes()),result)
    print(f"PASS {len(result['cues'])} lift cues, {result['display_frames']} original frames, "
          f"{result['native']['commands']} original and {result['native_repeat']['replay']['native_replies']} repeated "
          "QNX replies, 1 ms comparison, 8 g control and fresh host physics.")
