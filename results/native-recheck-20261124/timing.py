"""Summarize the three clock domains from the retained route traces and LW2 packets."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def distribution(values):
    values = sorted(values)
    if not values:
        raise ValueError("No observations for a requested distribution")
    return " / ".join(f"{values[math.ceil(q * len(values)) - 1]:.1f}" for q in (0.5, 0.95, 0.99))


def summarize(folder):
    mission = json.loads((folder / "mission.json").read_bytes())
    with (folder / mission["trace"]).open(newline="") as f:
        trace = list(csv.DictReader(f))
    states, commands = {}, {}
    with gzip.open(folder / mission["wire_capture"]["file"], "rt", newline="") as f:
        for packet in csv.DictReader(f):
            fields = packet["datagram_ascii"].split()
            if fields[0] != "LW2" or fields[2] != mission["run_id"]:
                raise ValueError("Wire schema or run ID mismatch")
            if fields[1] == "S" and packet["direction"] == "tx":
                states[int(fields[3])] = (int(fields[4]), int(fields[8]))
            elif fields[1] == "C" and packet["direction"] == "rx":
                commands[int(fields[3])] = (int(fields[4]), int(fields[5]), int(fields[6]))
    positive_age = []
    for row in trace:
        if float(row["target_mps"]) <= 0:
            continue
        source_seq, source_tick, _ = commands[int(row["command_seq"])]
        logged_tick, ceil_sensor_age_ms = states[source_seq]
        if source_seq != int(row["source_seq"]) or source_tick != logged_tick:
            raise ValueError("Trace applied a command with mismatched state identity")
        ttl, remaining = mission["command_ttl_ms"], float(row["lease_remaining_ms"])
        if not 0 < remaining <= ttl or ceil_sensor_age_ms < 0:
            raise ValueError("Positive target lacks a current source lease")
        positive_age.append(ceil_sensor_age_ms + ttl - remaining)
    control_ms = mission["control_period_s"] * 1000
    ticks = [int(row["tick"]) for row in trace]
    sim = [float(row["time_s"]) for row in trace]
    wall = [float(row["host_elapsed_s"]) for row in trace]
    if any(b != a + 1 for a, b in zip(ticks, ticks[1:])):
        raise ValueError("Missing active control sample tick")
    if any(not math.isclose((b - a) * 1000, control_ms, abs_tol=1e-6) for a, b in zip(sim, sim[1:])):
        raise ValueError("Unexpected simulation sample spacing")
    gaps = [1000 * (b - a) for a, b in zip(wall, wall[1:])]
    if min(gaps) <= 0:
        raise ValueError("Non-monotonic host sample clock")
    sequences = sorted(commands)
    periods = [commands[b][2] - commands[a][2] for a, b in zip(sequences, sequences[1:]) if b == a + 1]
    if min(periods) < 0:
        raise ValueError("Non-monotonic producer timestamp")
    sim_span, wall_span = sim[-1] - sim[0], wall[-1] - wall[0]
    return (
        f"| [{folder.name}]({folder.name}/native.json) | {sim_span:.2f} / {wall_span:.3f} | "
        f"{sim_span / wall_span:.3f} | {len(gaps)} | {sum(v > control_ms for v in gaps)} / "
        f"{sum(v > 2 * control_ms for v in gaps)} | {distribution(gaps)} | {len(positive_age)} | "
        f"{distribution(positive_age)} | {len(periods)} | {distribution(periods)} |"
    )


def report():
    campaign = ROOT / "route01"
    trials = json.loads((campaign / "campaign.json").read_bytes())["trials"]
    lines = [
        "# Native route timing",
        "",
        "Each interval starts at the first active trace row after settling and ends at the last row. "
        "The host requests at most 1.00 simulated second per wall second, sleeping before each 2 ms physics step. "
        "The control sample period is 20 simulated ms. All percentiles below use nearest rank.",
        "",
        "| Trial | Sim / host span (s) | Achieved sim/host | Host intervals n | Host gaps >20 / >40 ms | Host gap p50 / p95 / p99 (ms) | Positive targets n | Source-age upper bound p50 / p95 / p99 (ms) | Guest pairs n | Guest period p50 / p95 / p99 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    lines.extend(summarize(campaign / row["directory"]) for row in trials)
    lines.extend([
        "",
        "Host gap counts describe the time between recorded active control samples with consecutive simulation ticks. "
        "The trace has one host timestamp for each group of ten physics steps. Individual 2 ms step overruns, skipped "
        "wall-clock deadline counts and GPU rendering times cannot be recovered from this capture.",
        "",
        "For every positive applied speed target, the trace command ID identifies the received LW2 command and the "
        "originating state sequence/tick. The host stamps observation and send on its own monotonic clock. It writes the "
        "ceiling of observation-to-send age to the state packet, and sets the actuator deadline to host send time plus "
        "100 ms. The reported source-age upper bound sums that ceiling and the consumed lease at the recorded actuator "
        "evaluation. The bound differs from the host observation-to-evaluation interval by less than 1 ms up to "
        "floating-point precision. It excludes startup, zero-speed commands and physical actuator response after the "
        "sample. It measures the controller's observed state age in this simulation.",
        "",
        "Guest periods use the QNX elapsed-ms field on received commands with consecutive sequence IDs; packet transit "
        "and host polling do not enter that subtraction. These are virtual-guest observations. The achieved rate uses "
        "the duration of two same-run spans, each measured within its own domain. The bridge never synchronizes "
        "absolute host, simulation and QNX timestamps in this calculation.",
        "",
        "The retained waveforms also show the lease expiring under actual producer loss. "
        "[Host fault trace](raised_offset_adaptive_producer-loss/trace.csv) · "
        "[Native fault and timing receipt](raised_offset_adaptive_producer-loss/native.json)",
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the derived Markdown table")
    args = parser.parse_args()
    result = report()
    dest = ROOT / "route01" / "timing.md"
    if args.write:
        dest.write_bytes(result.encode("utf8"))
    elif dest.read_bytes() != result.encode("utf8"):
        raise SystemExit("Published timing table differs from the native trial records")
    else:
        print("Verified the timing table against all 10 native trial traces.")
