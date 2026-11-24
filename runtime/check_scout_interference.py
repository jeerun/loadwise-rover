"""Read, summarise and verify the scout interference study from its raw guest records.

Every figure in audit.json is recomputed here from the text each run printed on the QNX target.
`--check` needs only Python: it reparses the raw records, recomputes every run summary and the audit,
and compares them with the stored files.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results/scout-interference"
CONDITIONS = ("quiet", "tick-timer", "clients-below", "clients-equal", "observer-loss", "governor-stall", "spin-below")
BLOCKS = 3
SOURCE_TRIAL = "lever-1ms"
PERIOD_NS = 10_000_000
STALL_TICK = 1000
# Thresholds registered in plan.json before the first run of the series.
COMMAND_LATE_NS = 1_000_000      # a command ready more than 1 ms after its release
PERIOD_OVERRUN_NS = PERIOD_NS    # a command not ready before the next release


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def session(trial=SOURCE_TRIAL):
    """The recorded requests of one native trial, as the guest input, and the replies the guest gave then."""
    folder = ROOT / "results/scout-native" / trial
    receipt = json.loads((folder / "native.json").read_bytes())
    with gzip.open(folder / "exchange.jsonl.gz", "rt", encoding="ascii") as stream:
        rows = [json.loads(line) for line in stream]
    text = receipt["configuration"]["request"] + "\n" + "".join(row["request"] + "\n" for row in rows)
    return text.encode("ascii"), [row["reply"] for row in rows]


def sections(text):
    result, name = {}, None
    for line in text.splitlines():
        if line.startswith("===== ") and line.endswith(" ====="):
            name = line[6:-6]
            result[name] = []
        elif name is not None:
            result[name].append(line)
    return result


def fields(line):
    return dict(item.split("=", 1) for item in line.split(" ")[1:] if "=" in item)


def rank(values, q):
    """Nearest-rank percentile of a sorted list."""
    return values[max(0, math.ceil(q * len(values)) - 1)]


def spread(values):
    ordered = sorted(values)
    return dict(min=ordered[0], p50=rank(ordered, .5), p90=rank(ordered, .9), p99=rank(ordered, .99), max=ordered[-1],
                mean=round(statistics.fmean(ordered), 1))


def summarise(text, expected):
    """One run, from the text the guest script printed. Raises if the record is not a complete run."""
    part = sections(text)
    if "end" not in part or "replay" not in part:
        raise ValueError("Incomplete guest record")
    replay = part["replay"]
    replies = [line for line in replay if line.startswith("LWSCMD1 ")]
    ack = fields(next(line for line in replay if line.startswith("LWSACK1 ")))
    fail = [line.split(" ") for line in replay if line.startswith("LWSFAIL1 ")]
    stat = [fields(line) for line in replay if line.startswith("LWSTAT1 ")]
    pace = fields(next(line for line in replay if line.startswith("LWSRT1 ")))
    ticks = [[int(value) for value in line.split(" ")[1:]] for line in replay if line.startswith("LWSTICK1 ")]
    if [row[0] for row in ticks] != list(range(1, len(ticks) + 1)) or len(ticks) != len(replies) or int(pace["ticks"]) != len(ticks):
        raise ValueError("Tick timing does not cover the replies one for one")
    first_difference = next((i + 1 for i, (a, b) in enumerate(zip(replies, expected)) if a != b), None)
    late, ipc, response = ([row[i] for row in ticks] for i in (1, 2, 3))
    first_release = int(pace["first_release_ns"])
    result = dict(
        exit_code=int(part["exit"][0]), governor_process=int(ack["governor"]), intake_process=int(ack["intake"]),
        reply_timeout_ms=int(ack["reply_timeout_ms"]), replies=len(replies), recorded_replies=len(expected),
        replies_equal_to_recorded=first_difference is None, first_different_tick=first_difference,
        all_recorded_requests_answered=len(replies) == len(expected) and first_difference is None,
        timer=pace["timer"], period_ns=int(pace["period_ns"]), clock_resolution_ns=int(pace["clock_resolution_ns"]),
        first_release_ns=first_release,
        wake_late_ns=spread(late), message_passing_ns=spread(ipc), command_ready_ns=spread(response),
        commands_later_than_1ms=sum(value > COMMAND_LATE_NS for value in response),
        commands_after_next_release=sum(value > PERIOD_OVERRUN_NS for value in response),
        message_passing_over_1ms=sum(value > COMMAND_LATE_NS for value in ipc))
    if stat:
        result["guest_summary"] = stat[0]
    if fail:
        zero = fail[0][4]
        result["fail_safe"] = dict(tick=int(fail[0][1]), error=fail[0][2], elapsed_ms=int(fail[0][3]),
                                   wheel_torque_bits=zero, zero_torque=zero == "0" * 16)
    # The load, placed among the control ticks by the clock both share.
    load = [fields(line) | dict(kind=line.split(" ")[1]) for line in part.get("load", []) if line.startswith("LWLOAD1 ")]
    if load:
        item = load[0]
        start, end = int(item["start_ns"]), int(item["end_ns"])
        inside = [row for row in ticks if start <= first_release + (row[0] - 1) * PERIOD_NS <= end]
        outside = [row for row in ticks if not start <= first_release + (row[0] - 1) * PERIOD_NS <= end]
        record = {key: int(value) for key, value in item.items() if key not in ("kind",)}
        record.update(kind=item["kind"], duration_ms=round((end - start) / 1e6, 1), releases_during_load=len(inside),
                      commands_after_next_release_during_load=sum(row[3] > PERIOD_OVERRUN_NS for row in inside),
                      commands_after_next_release_outside_load=sum(row[3] > PERIOD_OVERRUN_NS for row in outside),
                      longest_wake_late_during_load_ns=max((row[1] for row in inside), default=0))
        result["load"] = record
    result["observer_loss"] = [line for line in part.get("load", []) if line.startswith(("killed ", "restarted "))]
    # The status device as other processes saw it.
    device = part.get("device", [])
    result["device"] = dict(listed=bool(device) and device[0].startswith("nr--r--r--") and device[0].endswith("/dev/loadwise/scout"),
                            observer_user=[int(value) for value in device[-1].split()[2:4]] if len(device) >= 3 else None)
    during = [fields(line) for line in part.get("during", []) if line.startswith("LWSSTATUS1 ")]
    after = [fields(line) for line in part.get("after", []) if line.startswith("LWSSTATUS1 ")]
    keep = ("device", "state", "governor_running", "governor", "decisions", "tick", "phase", "copy")
    result["status_during"] = {key: during[0][key] for key in keep if key in during[0]} if during else None
    result["status_after"] = {key: after[0][key] for key in keep if key in after[0]} if after else None
    result["device_removed_at_stop"] = any("No such file" in line for line in part.get("stop", []))
    rows = [line.split() for line in part.get("pidin", []) if "scout_" in line]
    result["threads_at_snapshot"] = [dict(name=row[2], priority=row[3], state=row[4]) for row in rows]
    log = part.get("log", [])
    result["log"] = dict(
        phase_changes=[line.rsplit("  ", 1)[-1].strip() for line in log if " -> " in line],
        intake_timeouts=[line.rsplit("  ", 1)[-1].strip() for line in log if "silent for" in line],
        observers=[line.rsplit("  ", 1)[-1].strip() for line in log if "serves /dev/loadwise/scout" in line],
        lines=len(log))
    return result


def ticks_csv(text):
    replay = sections(text)["replay"]
    rows = [line.split(" ")[1:] for line in replay if line.startswith("LWSTICK1 ")]
    return ("tick,wake_late_ns,message_passing_ns,command_ready_ns\n" + "".join(",".join(row) + "\n" for row in rows)).encode("ascii")


def packed(data):
    """Deterministic gzip, so the digest depends on the content alone."""
    return gzip.compress(data, compresslevel=9, mtime=0)


def run_folder(block, condition):
    return STUDY / "runs" / f"block{block}-{condition}"


def verified_run(folder, expected, session_digest, plan_digest):
    record = json.loads((folder / "run.json").read_bytes())
    if folder.name != f"block{record['block']}-{record['condition']}" or record["session_sha256"] != session_digest or record["plan_sha256"] != plan_digest:
        raise ValueError(f"Trial label, replay input or registered plan differs: {folder.name}")
    if record["artifact_sha256"] != {name: sha(folder / name) for name in ("guest.txt.gz", "ticks.csv.gz")}:
        raise ValueError(f"Stored digest differs: {folder.name}")
    text = gzip.decompress((folder / "guest.txt.gz").read_bytes()).decode("utf-8")
    if record["summary"] != summarise(text, expected):
        raise ValueError(f"Stored summary differs from the raw record: {folder.name}")
    if gzip.decompress((folder / "ticks.csv.gz").read_bytes()) != ticks_csv(text):
        raise ValueError(f"Tick table differs from the raw record: {folder.name}")
    return record, text


def inspect_run(name):
    folder = STUDY / "runs" / name
    requests, expected = session()
    record, text = verified_run(folder, expected, hashlib.sha256(requests).hexdigest(), sha(STUDY / "plan.json"))
    part = sections(text)
    guest = record["guest_identity"]
    print(f"RECORDED QNX {guest['release']} {guest['processor']} | {name} | {record['started_utc']}")
    print("Verified guest transcript and tick table against run.json and the recorded requests.")
    for label in ("device", "during", "load", "after", "log"):
        print(f"\n===== {label} =====")
        print("\n".join(part[label]))
    print("\n===== intake =====")
    for line in part["replay"]:
        if line.startswith(("LWSACK1 ", "LWSFAIL1 ")):
            print(line)
    summary = record["summary"]
    print(f"Replies {summary['replies']}/{len(expected)}, emitted replies equal to the reference "
          f"{summary['replies_equal_to_recorded']}, exit {summary['exit_code']}, "
          f"commands after next release {summary['commands_after_next_release']}")


def median(values):
    return statistics.median(values)


def log_ms(line):
    """Time of day of one slog2info line, in milliseconds. The guest stamps each line with its own wall clock."""
    hours, minutes, seconds = line.split()[2].split(":")
    return (int(hours) * 60 + int(minutes)) * 60000 + round(float(seconds) * 1000)


def overruns(text):
    """Where in the run the commands that missed their period lie. For observer-loss, also relative to the absence of the device."""
    part = sections(text)
    late = [int(line.split(" ")[1]) for line in part["replay"] if line.startswith("LWSTICK1 ") and int(line.split(" ")[4]) > PERIOD_OVERRUN_NS]
    result = dict(count=len(late), first_tick=min(late, default=None), last_tick=max(late, default=None))
    restarts = [line for line in part.get("log", []) if "serves /dev/loadwise/scout" in line]
    anchor = next((line for line in part.get("log", []) if "tick 1700: " in line), None)
    if len(restarts) == 2 and anchor:
        # The governor logged tick 1700 just after answering it, and ticks are 10 ms apart on the same guest.
        gap = (log_ms(restarts[1]) - log_ms(anchor) + 43_200_000) % 86_400_000 - 43_200_000
        back = 1700 + round(gap / 10)
        gone = back - 500   # The script starts the new server five seconds after the kill.
        result.update(device_absent_ticks=[gone, back], inside_absence=sum(gone - 10 <= tick <= back + 10 for tick in late),
                      outside_absence=sum(not gone - 10 <= tick <= back + 10 for tick in late))
    return result


def audit():
    plan = json.loads((STUDY / "plan.json").read_bytes())
    requests, expected = session()
    session_digest = hashlib.sha256(requests).hexdigest()
    plan_digest = sha(STUDY / "plan.json")
    runs, by_condition = {}, {}
    for block in range(1, BLOCKS + 1):
        for condition in CONDITIONS:
            folder = run_folder(block, condition)
            record, text = verified_run(folder, expected, session_digest, plan_digest)
            if record["started_utc"] <= plan["registered_utc"]:
                raise ValueError(f"Run precedes the registration: {folder.name}")
            runs[folder.name] = record
            by_condition.setdefault(condition, []).append(record["summary"] | dict(overruns=overruns(text)))
    builds = {json.dumps(record["build"], sort_keys=True) for record in runs.values()}
    guests = {json.dumps(record["guest_identity"], sort_keys=True) for record in runs.values()}
    if len(builds) != 1 or len(guests) != 1:
        raise ValueError("The series mixes builds or targets")
    table = {}
    for condition, items in by_condition.items():
        row = dict(runs=len(items), replies=[item["replies"] for item in items],
                   every_reply_equal_to_recorded=all(item["replies_equal_to_recorded"] for item in items),
                   every_recorded_request_answered=all(item["all_recorded_requests_answered"] for item in items),
                   exit_codes=[item["exit_code"] for item in items], timer=sorted({item["timer"] for item in items}))
        for key in ("wake_late_ns", "message_passing_ns", "command_ready_ns"):
            row[key] = {stat: [item[key][stat] for item in items] for stat in ("p50", "p99", "max")}
            row[key]["median_of_p50"] = median(row[key]["p50"])
            row[key]["median_of_p99"] = median(row[key]["p99"])
            row[key]["largest"] = max(row[key]["max"])
        row["commands_later_than_1ms"] = [item["commands_later_than_1ms"] for item in items]
        row["commands_after_next_release"] = [item["commands_after_next_release"] for item in items]
        row["where_commands_overran"] = [item["overruns"] for item in items]
        loads = [item["load"] for item in items if "load" in item]
        if loads and loads[0]["kind"] == "read":
            row["status_reads"] = dict(
                total=sum(load["reads"] for load in loads), consistent=sum(load["consistent"] for load in loads),
                torn=sum(load["torn"] for load in loads), writer_inside_a_write=sum(load["mid_write"] for load in loads),
                failed_opens=sum(load["open_failures"] for load in loads), failed_requests=sum(load["read_failures"] for load in loads),
                counter_went_backwards=sum(load["backwards"] for load in loads), per_run=[load["reads"] for load in loads],
                client_priority=sorted({load["priority"] for load in loads}))
        if loads and loads[0]["kind"] == "hog":
            row["spin"] = dict(duration_ms=[load["duration_ms"] for load in loads], priority=sorted({load["priority"] for load in loads}),
                               releases_during_load=[load["releases_during_load"] for load in loads],
                               commands_after_next_release_during_load=[load["commands_after_next_release_during_load"] for load in loads],
                               commands_after_next_release_outside_load=[load["commands_after_next_release_outside_load"] for load in loads],
                               longest_wake_late_during_load_ms=[round(load["longest_wake_late_during_load_ns"] / 1e6, 1) for load in loads])
        fails = [item.get("fail_safe") for item in items]
        if any(fails):
            row["fail_safe"] = fails
        row["observer_user"] = [list(user) for user in sorted({tuple(item["device"]["observer_user"] or ()) for item in items})]
        row["observer_priority_at_snapshot"] = [next((thread["priority"] for thread in item["threads_at_snapshot"]
                                                      if thread["name"] == "scout_statusd"), None) for item in items]
        table[condition] = row
    return dict(schema="loadwise-scout-interference-audit/1", plan_sha256=sha(STUDY / "plan.json"),
                registered_utc=plan["registered_utc"], source_trial=SOURCE_TRIAL, recorded_requests=len(expected),
                runs=len(runs), blocks=BLOCKS, build=json.loads(builds.pop()), guest_identity=json.loads(guests.pop()),
                thresholds=dict(command_late_ns=COMMAND_LATE_NS, period_overrun_ns=PERIOD_OVERRUN_NS),
                first_run_utc=min(record["started_utc"] for record in runs.values()),
                last_run_utc=max(record["finished_utc"] for record in runs.values()),
                run_order=[name for name, _ in sorted(runs.items(), key=lambda item: item[1]["order"])],
                conditions=table)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Recompute everything and compare with the stored audit")
    parser.add_argument("--write", action="store_true", help="Write audit.json from the stored runs")
    parser.add_argument("--session", type=Path, help="Write the replayed input (one configuration line and the recorded requests) and stop")
    parser.add_argument("--inspect", choices=[run_folder(block, condition).name for block in range(1, BLOCKS + 1)
                                               for condition in CONDITIONS], metavar="blockN-CONDITION",
                        help="Verify one recording and print its status, fault and intake evidence")
    args = parser.parse_args()
    if args.inspect:
        if args.check or args.write or args.session:
            parser.error("--inspect reads one recording and must be used on its own")
        inspect_run(args.inspect)
        return
    if args.session:
        args.session.write_bytes(session()[0])
        print(f"{args.session}: {len(session()[1]):,} recorded requests of results/scout-native/{SOURCE_TRIAL}")
        return
    result = audit()
    path = STUDY / "audit.json"
    if args.write:
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    elif args.check and json.loads(path.read_bytes()) != json.loads(json.dumps(result)):
        sys.exit("The stored audit differs from the raw records: python runtime/check_scout_interference.py --write")
    for condition, row in result["conditions"].items():
        ready = row["command_ready_ns"]
        print(f"{condition:15s} runs {row['runs']}  replies {row['replies']}  equal {row['every_reply_equal_to_recorded']}  "
              f"command ready p50 {ready['median_of_p50'] / 1e6:.3f} ms  p99 {ready['median_of_p99'] / 1e6:.3f} ms  "
              f"largest {ready['largest'] / 1e6:.1f} ms")


if __name__ == "__main__":
    main()
