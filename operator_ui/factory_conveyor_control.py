"""Prepare the two registered Production B observations for the browser line control."""
import csv
import gzip
import json
from pathlib import Path

from operator_ui.export_freight_loading import digest, require

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/endurance-v2/shelf"


def _trial(case, audit, review):
    folder = ARCHIVE / case
    source = json.loads((folder / "trial.json").read_bytes())
    receipt = json.loads((folder / "receipt.json").read_bytes())
    run = source["run_id"]
    require(source["receiver"] == "conveyor" and run == receipt["run_id"] == audit["run_id"] == review["run_id"],
            "Crossed Production B recordings")
    require(digest(folder / "trial.json") == audit["physical_sha256"] == review["trial_sha256"]
            and digest(folder / "receipt.json") == audit["native_sha256"]
            and digest(folder / "trace.csv") == source["files"]["trace.csv"]
            and digest(folder / "exchange.ndjson.gz") == receipt["exchange_sha256"]
            and receipt["execution"] == "LIVE QNX", "Unregistered conveyor evidence")
    states, samples = [], []
    last_state = None
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as trace, gzip.open(
            folder / "exchange.ndjson.gz", "rt", encoding="utf-8") as wire:
        for i, (row, packet) in enumerate(zip(csv.DictReader(trace), wire, strict=True), start=1):
            record = json.loads(packet)
            reply = record["reply"].split()
            pusher, belt = row["permit"] == "True", row["belt_permit"] == "True"
            phase, reason = row["phase"], row["reason"]
            require(i == int(row["seq"]) == record["seq"] and reply[:4] == ["LWHANDOFF1","C",run,str(i)]
                    and (reply[6], reply[7], reply[9], reply[10]) ==
                    (phase, str(int(pusher)), reason, str(int(belt))), "Physical trace disagrees with QNX reply")
            state = [phase, reason, pusher, belt, row["receiver_contact"] == "True", row["retained"] == "True"]
            if state not in states:
                states.append(state)
            t = float(row["time_s"])
            # Keep all discrete changes, measured positions every 0.2 s and the first completed sample.
            complete = audit["first_complete_s"]
            if complete is None or t <= complete + 1e-8:
                if state != last_state or (i - 1) % 10 == 0 and case == "conveyor":
                    samples.append([round(t, 2), i, round(float(row["progress_m"]) * 1000), states.index(state)])
            last_state = state
    require(i == receipt["samples"] == audit["joined_decisions"], "Missing conveyor transactions")
    if case == "occupied":
        require(all(s[:4] == ["WAIT", "SHELF_OCCUPIED", False, False] for s in states)
                and not review["transferred"], "Occupied conveyor did not hold")
    else:
        require(states[samples[-1][3]][:2] == ["COMPLETE", "OUTBOUND_RECEIVED"]
                and review["transferred"], "Outfeed completion missing")
    return dict(run_id=run, arrival_run_id=receipt["arrival_run_id"], mass_kg=source["instantiated"]["free_case_kg"],
                states=states, samples=samples, decision_count=i,
                complete_s=round(audit["first_complete_s"], 2) if audit["first_complete_s"] is not None else None,
                trace_sha256=source["files"]["trace.csv"], wire_sha256=receipt["exchange_sha256"])


def conveyor_record():
    equipment = json.loads((ROOT / "sim/square_equipment.json").read_bytes())["equipment"]
    station = next(p for p in equipment if p["id"] == "sorter_b" and p["department"] == "B")
    audit = json.loads((ARCHIVE / "native-audit.json").read_bytes())["trials"]
    review = json.loads((ARCHIVE / "review.json").read_bytes())["records"]
    return dict(equipment=station, trial={label: _trial(case, audit[case], review[case])
                                         for label, case in (("clear", "conveyor"), ("occupied", "occupied"))})
