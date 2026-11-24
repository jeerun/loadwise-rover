"""Read the native decision behind a frame in the matched Gazebo turn replays."""

from bisect import bisect_right
import csv
from functools import lru_cache
import json
import math
from pathlib import Path

from operator_ui.rack_records import read_packets, read_samples
from operator_ui.target_records import route_proof

RESULTS = Path(__file__).resolve().parents[1] / "results"


@lru_cache(maxsize=2)
def _timeline(policy):
    if policy not in ("nominal", "adaptive"):
        raise ValueError("The matched camera pair contains adaptive and nominal trajectories")
    folder = RESULTS / "robot_motion" / ("raised_offset_" + policy)
    mission = json.loads((folder / "mission.json").read_bytes())
    proof = route_proof(RESULTS, folder, mission)
    if not proof or mission["policy"] != policy or mission["profile"] != "raised_offset":
        raise ValueError("Source run lacks a matching verified QNX binary and physical trace")
    # Reuse the operator replay's independent packet, command, clock and terminal checks.
    read_samples(folder, mission)
    states, commands = read_packets(folder / "packets.csv.gz", mission)
    times, decisions = [], []
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            sample_time = float(row["time_s"])
            active = row["reason"] not in ("HOST_EXPIRED", "HOST_REARM")
            decision = dict(run_id=mission["run_id"], sample_time_s=sample_time,
                            authority="QNX" if active else "HOST", reason=row["reason"],
                            steer_reason=row["steer_reason"], sequence=0, source_seq=0,
                            source_tick=0, approved_speed_mps=0.0,
                            requested_speed_mps=float(row["nominal_mps"]),
                            applied_target_mps=float(row["target_mps"]),
                            curvature_1pm=float(row["curvature_1pm"]),
                            observed_speed_mps=float(row["speed_mps"]))
            if active:
                packet = commands[int(row["command_seq"])]
                state = states[int(packet[4])]
                if not 0 < float(row["lease_remaining_ms"]) <= float(packet[7]):
                    raise ValueError("Applied native command has no valid host lease")
                if float(packet[14]) != float(row["accel_command_mps2"]):
                    raise ValueError("Applied acceleration differs from the QNX command")
                decision.update(sequence=int(packet[3]), source_seq=int(packet[4]),
                                source_tick=int(packet[5]), approved_speed_mps=float(packet[8]),
                                requested_speed_mps=float(state[16]))
            times.append(sample_time)
            decisions.append(decision)
    return times, decisions


def for_frame(policy, seconds):
    """Return the decision in effect at the requested simulation time, before or at that frame."""
    times, decisions = _timeline(policy)
    if not math.isfinite(seconds) or not times[0] <= seconds <= times[-1]:
        raise ValueError(f"Frame time is outside {policy} recording ({times[0]}–{times[-1]} s)")
    index = bisect_right(times, seconds) - 1
    return decisions[index].copy()
