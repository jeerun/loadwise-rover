"""Compare measured wheel reactions with the high-start QNX mast and motion records."""
import argparse
from bisect import bisect_right
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from gazebo_bridge.check_shipping_loaded_turn import wheel_packets


def read_run(folder, authority, height):
    trial = json.loads((folder / "trial.json").read_bytes())
    if (trial["mode"], trial["height"], trial["step_s"]) != (authority, height, 0.001):
        raise ValueError(f"{folder}: expected the primary {authority} run starting {height}")
    files = ["trace.csv", "contact-packets.json.gz"]
    if authority == "QNX":
        files.extend(["wire.json.gz", "native.json"])
        native = json.loads((folder / "native.json").read_bytes())
        if native["run_id"] != trial["run_id"] or native["world_sha256"] != trial["world_sha256"]:
            raise ValueError("Native transcript belongs to another run or world")
    for name in files:
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != trial["files"][name]:
            raise ValueError(f"{folder}: changed {name}")
    with (folder / "trace.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    return rows, trial["run_id"]


def inside_by_heading(folder, rows):
    """Average actual left tire reaction over 5-degree bins of the first ascent in yaw."""
    times = [float(row["time_s"]) for row in rows]
    yaw = [math.degrees(float(row["yaw_delta_rad"])) for row in rows]
    bins = [[] for _ in range(18)]
    reactions, _ = wheel_packets(folder)
    for t, wheels in reactions:
        i = bisect_right(times, t) - 1
        if i < 0 or i + 1 >= len(times) or len(wheels) != 4:
            continue
        if float(rows[i]["approved_curvature_inv_m"]) <= 0 or float(rows[i]["approved_speed_mps"]) <= 0:
            continue
        fraction = (t - times[i]) / (times[i+1] - times[i])
        angle = yaw[i] + fraction * (yaw[i+1] - yaw[i])
        if 0 <= angle < 90:
            bins[int(angle // 5)].append(wheels["fl"] + wheels["rl"])
    limits = [next((times[i] for i, value in enumerate(yaw) if value >= edge), None) for edge in (15, 60)]
    mean_inside = None
    if None not in limits:
        left = [w["fl"] + w["rl"] for t, w in reactions
                if len(w) == 4 and limits[0] - 1e-9 <= t <= limits[1] + 1e-9]
        if left:
            mean_inside = mean(left)
    return [mean(values) if values else math.nan for values in bins], mean_inside


def draw(low, high, protected, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"low": "#00796c", "high": "#bf541f", "ink": "#172c32", "muted": "#496167"}
    fig = plt.figure(figsize=(13, 7.1), dpi=150, facecolor="white")
    fig.text(.07, .919, "Carrying a pallet through a left turn", fontsize=27, color=colors["ink"], weight="bold")
    fig.text(.07, .86, "12 kg carton on a 4 kg pallet   /   Level floor   /   Requested speed 0.65 m/s, radius 1.5 m",
             color=colors["muted"], fontsize=12)
    grid = fig.add_gridspec(2, 2, left=.075, right=.963, top=.70, bottom=.255, hspace=.57, wspace=.32)
    force = fig.add_subplot(grid[:, 0])
    stroke = fig.add_subplot(grid[0, 1])
    speed = fig.add_subplot(grid[1, 1], sharex=stroke)
    fig.text(.075, .76, "Load on the two inside tires", color=colors["ink"], weight="bold", fontsize=16)
    fig.text(.578, .76, "High-start turn governed by QNX", color=colors["ink"], weight="bold", fontsize=16)
    force.axvspan(15, 60, color="#edf3f0")
    bins = list(range(18))
    run_ids = []
    for folder, height, label in ((low, "low", "Travel height"), (high, "high", "Shelf height")):
        rows, run_id = read_run(folder, "HOST_DIRECT", height)
        run_ids.append(run_id)
        profile, inside_mean = inside_by_heading(folder, rows)
        caption = label if inside_mean is None else f"{label} · {inside_mean:.0f} N mean"
        force.plot([5*i+2.5 for i in bins], profile, color=colors[height], marker=".", label=caption, lw=2)
    force.set(xlabel="Measured change in heading (°)", ylabel="Vertical reaction (N)", xlim=(0, 90),
              xticks=[0, 15, 30, 45, 60, 75, 90])
    force.legend(loc="best", frameon=False)
    rows, run_id = read_run(protected, "QNX", "high")
    run_ids.append(run_id)
    t = [float(r["time_s"]) for r in rows]
    stroke.plot(t, [float(r["mast_m"]) for r in rows], color=colors["high"], lw=2)
    stroke.set(ylabel="Fork travel (m)", ylim=(0, 3))
    speed.plot(t, [float(r["approved_speed_mps"]) for r in rows], "--", lw=1.5, color="#626f75", label="QNX setpoint")
    speed.plot(t, [float(r["forward_mps"]) for r in rows], lw=2, color=colors["low"], label="Measured")
    speed.set(ylabel="Speed (m/s)", xlabel="Simulation time (s)", xlim=(0,t[-1]))
    speed.legend(loc="best", frameon=False, fontsize=8)
    admit = next((float(r["time_s"]) for r in rows if float(r["approved_curvature_inv_m"])>0
                  and float(r["approved_speed_mps"])>0), None)
    if admit is not None:
        for ax in (stroke, speed):
            ax.axvline(admit, color="#54635d", lw=1, ls=":")
        stroke.text(admit+.3, 2.35, f"First turn grant\n{admit:.2f} s", color=colors["muted"], fontsize=9)
    for ax in (force, stroke, speed):
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color("#b4c1bf")
        ax.tick_params(colors=colors["muted"], labelsize=9)
        ax.grid(axis="y", color="#dbe3e0", lw=.6)
    fig.text(.075, .143, "Left: separate host comparisons at fixed working heights. Points average complete four-tire solver readings in 5° bins.",
             color=colors["muted"], fontsize=10)
    fig.text(.075, .101, "Shading marks the registered 15°–60° comparison. Right: recorded QNX approval and Gazebo motion in a separate run.",
             color=colors["muted"], fontsize=10)
    fig.text(.075, .04, "   /   ".join(run_ids), fontsize=7.5, family="monospace", color=colors["muted"])
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, metadata={"Software": "LoadWise Rover"})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("low_direct", type=Path)
    parser.add_argument("high_direct", type=Path)
    parser.add_argument("high_governed", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    draw(args.low_direct, args.high_direct, args.high_governed, args.output)
