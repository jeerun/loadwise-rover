"""Render the two clock domains of the recorded native producer termination."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results/qnx-route-observer"
INK = "#173334"
TEAL = "#087a78"
RUST = "#a64721"
MUTED = "#4b6464"


def read_series(folder):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    for name in ("trace.csv", "threads.csv", "mission.json"):
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != receipt["artifacts"][name]:
            raise ValueError(f"Capture digest differs from the native receipt for {name}")
    mission = json.loads((folder / "mission.json").read_bytes())
    if mission["run_id"] != receipt["run_id"] or mission["scenario"] != "producer-loss":
        raise ValueError("Expected one producer-loss capture with matching run IDs")
    with (folder / "trace.csv").open(newline="") as stream:
        motion = list(csv.DictReader(stream))
    with (folder / "threads.csv").open(newline="") as stream:
        threads = list(csv.DictReader(stream))
    return mission, motion, threads


def render(output):
    mission, motion, threads = read_series(STUDY / "trials/producer-loss")
    event, = mission["termination"]
    stop_request = event["active_sim_ms"] / 1000
    expiry = next(float(r["time_s"]) for r in motion
                  if float(r["time_s"]) >= stop_request and r["reason"] == "HOST_EXPIRED")
    origin = int(threads[0]["guest_start_ns"])
    fig, (plant, cpu) = plt.subplots(1, 2, figsize=(14, 6.6), gridspec_kw={"width_ratios": [1.15, 1]})
    fig.subplots_adjust(left=.07, right=.97, top=.72, bottom=.215, wspace=.25)
    fig.text(.07, .94, "When the QNX governor exits", fontsize=25, color=INK, weight="bold")
    fig.text(.07, .883, "Raised, offset 30 kg load   /   QNX 8.0.0 x86-64   /   Gazebo Harmonic", fontsize=12, color=MUTED)
    for ax in (plant, cpu):
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color("#a8b8b7")
        ax.grid(axis="y", color="#dae2e0", linewidth=.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED)
        ax.xaxis.label.set_color(INK)
        ax.yaxis.label.set_color(INK)
    plant.set_title("Rover speed", loc="left", color=INK, weight="bold", pad=14)
    time = [float(r["time_s"]) for r in motion]
    speed = [float(r["speed_mps"]) for r in motion]
    plant.axvspan(expiry, time[-1], color="#f6e8df")
    plant.plot(time, speed, color=TEAL, lw=2.8, label="Measured in Gazebo", zorder=3)
    plant.scatter([stop_request], [event["speed_mps"]], color=INK, marker="D", s=40, zorder=4)
    plant.annotate(f"SIGTERM requested\n{event['speed_mps']:.2f} m/s", (stop_request, event["speed_mps"]),
                   xytext=(11, 15), textcoords="offset points", fontsize=9, color=INK)
    plant.text(expiry + .13, .38, "Host brake active", fontsize=9, color=RUST)
    plant.set(xlabel="Simulation time (s)", ylabel="Body speed (m/s)", ylim=(-.12, max(speed) * 1.2),
              xlim=(0, time[-1] + .04))
    plant.legend(loc="upper left", frameon=False, fontsize=9)

    cpu.set_title("Work on the guest", loc="left", color=INK, weight="bold", pad=14)
    def guest_seconds(row):
        return (int(row["guest_start_ns"]) - origin) / 1e9
    held = [guest_seconds(r) for r in threads if r["role"] == "receiver" and r["state"] == "STOPPED"]
    cpu.axvspan(min(held), max(held), color="#e0ebeb")
    cpu.text((min(held) + max(held)) / 2, .97, "Receiver\nheld", transform=cpu.get_xaxis_transform(),
             ha="center", va="top", fontsize=9, color=MUTED)
    for role, color, style in [("governor", TEAL, "-"), ("receiver", RUST, "--")]:
        samples = [r for r in threads if r["role"] == role and r["thread_cpu_ns"]]
        first = int(samples[0]["thread_cpu_ns"])
        cpu.plot([guest_seconds(r) for r in samples], [(int(r["thread_cpu_ns"]) - first) / 1e6 for r in samples],
                 color=color, linestyle=style, lw=2.3, label=role.capitalize())
    gone = [guest_seconds(r) for r in threads if r["state"] == "UNAVAILABLE"]
    cpu.axvline(min(gone), color=INK, ls=":", lw=1.5)
    cpu.text(min(gone) - .3, .97, "Threads exited", transform=cpu.get_xaxis_transform(),
             ha="right", va="top", fontsize=9, color=INK)
    cpu.set(xlabel="Guest monotonic time since first sample (s)", ylabel="Thread CPU time since first sample (ms)")
    cpu.legend(loc="center left", frameon=False, fontsize=9)
    fig.text(.07, .088, f"Host lease expired {mission['expiry_after_stop_request_ms']:.1f} ms after the termination request "
             "(host monotonic clock). The rover was already slowing under its last native command.", fontsize=10, color=INK)
    fig.text(.07, .042, f"Run {mission['run_id']}   •   Each plot uses its own clock origin.   •   Raw sources: trace.csv and threads.csv",
             fontsize=9, color=MUTED)
    fig.savefig(output, dpi=145, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=STUDY / "timeline.png")
    render(parser.parse_args().output)
