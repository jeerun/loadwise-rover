"""Plot the high-bay truck's recorded retreat, lowering and wheel contact."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOT = "F-N2-L3-B5"
RAW = ROOT / "results/endurance-v2/shipping-pallet-matrix" / SLOT
PHOTO = ROOT / "results/endurance-review/pallet-rack/slots" / SLOT


def draw():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import gridspec

    trial = json.loads((RAW / "trial.json").read_bytes())
    shutter = json.loads((PHOTO / "camera.json").read_bytes())
    frame = shutter["photos"]["carry"]
    trace_file = RAW / "trace.csv"
    photo = PHOTO / "carry.jpg"
    assert shutter["run_id"] == trial["run_id"]
    assert hashlib.sha256(photo.read_bytes()).hexdigest() == frame["sha256"]
    assert hashlib.sha256(trace_file.read_bytes()).hexdigest() == trial["files"]["trace.csv"]
    with trace_file.open(newline="") as stream:
        data = list(csv.DictReader(stream))
    end = next(i for i, row in enumerate(data) if row["phase"] == "PARKED")
    data = data[:end+1]
    retreat = [row for row in data if row["phase"] == "RETRACT"]
    assert any(int(row["seq"]) == frame["seq"] for row in retreat)
    start_s, end_s = (float(retreat[index]["time_s"]) for index in (0, -1))
    support = sum(int(row["wheel_mask"]) == 15 for row in retreat)
    peak_speed = max(abs(float(row["forward_mps"])) for row in retreat)
    time = [float(row["time_s"]) for row in data]
    style = dict(ink="#162825", muted="#455b56", paper="#f7f7f0", accent="#cd632b", green="#296d5e")
    fig = plt.figure(figsize=(15, 8.6), dpi=140, facecolor=style["paper"])
    fig.text(.05, .922, "Does the truck stay planted?", fontsize=33, weight="bold", color=style["ink"])
    fig.text(.052, .875, "Shipping F   /   North rack 2   /   Tier 3   /   Bay 5", fontsize=13, color=style["muted"])
    grid = gridspec.GridSpec(3, 1, left=.55, right=.956, top=.77, bottom=.19,
                             hspace=.48, height_ratios=[1.2, 1.2, .63])
    image = fig.add_axes([.05, .383, .455, .394])
    image.imshow(plt.imread(photo))
    image.set_axis_off()
    fig.text(.05, .337, f"Loaded retreat at {frame['time_s']:.2f} s", fontsize=18,
             color=style["ink"], weight="bold")
    fig.text(.05, .283, f"Peak speed during loaded retreat    {peak_speed:.3f} m/s", fontsize=14, color=style["ink"])
    fig.text(.05, .237, f"Four-wheel contact    {support} of {len(retreat)} retreat samples",
             fontsize=14, color=style["ink"])
    fig.text(.05, .179, "12 kg carton on a 4 kg pallet; level floor, straight approach.",
             fontsize=11, color=style["muted"])
    signals = [
        ("Fork carriage travel  (m)", [float(row["mast_m"]) for row in data], [0, 1.4, 2.8]),
        ("Signed truck speed  (m/s)", [float(row["forward_mps"]) for row in data], [-.16, 0, .16]),
        ("Wheels reporting floor contact", [int(row["wheel_mask"]).bit_count() for row in data], [0, 2, 4]),
    ]
    for i, (label, values, ticks) in enumerate(signals):
        ax = fig.add_subplot(grid[i], facecolor=style["paper"])
        ax.axvspan(start_s, end_s, color=style["accent"], alpha=.13, linewidth=0)
        ax.axvline(frame["time_s"], color=style["accent"], linewidth=1.0)
        ax.plot(time, values, color=style["green"], lw=1.8)
        ax.set(xlim=(0, time[-1]), yticks=ticks)
        if i == 2:
            ax.set_ylim(-.3, 4.4)
            ax.set_xlabel("Simulation time  (s)", loc="right", fontsize=10)
        else:
            ax.tick_params(labelbottom=False)
        ax.set_title(label, loc="left", fontsize=12, weight="bold", color=style["ink"])
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#b6c6bc")
        ax.tick_params(length=0, pad=5, labelsize=9, colors=style["muted"])
        ax.yaxis.grid(True, color="#cfd8ce", linewidth=.7)
        ax.set_axisbelow(True)
    fig.text(.55, .826, "Shaded interval = loaded retreat     |     Vertical line = photograph",
             fontsize=10, color=style["muted"])
    fig.text(.05, .071, "QNX guest commands and Gazebo measurements at 50 Hz. Wheel counts use the preceding 70 ms of contacts.",
             fontsize=10, color=style["muted"])
    fig.text(.05, .039, trial["run_id"], family="monospace", fontsize=9, color=style["muted"])
    fig.savefig(PHOTO / "stability.png", metadata={"Software": "LoadWise Rover"})
    plt.close(fig)


if __name__ == "__main__":
    draw()
