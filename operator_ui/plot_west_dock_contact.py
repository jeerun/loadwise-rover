"""Plot the West staging geometry beside measured transfer motion and runner contacts."""
import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

from gazebo_bridge.crossing_contacts import decode
from runtime import west_dock_intake
from sim import west_dock_interface as dock


ROOT = Path(__file__).resolve().parents[1]
TRIAL = ROOT / "results/endurance-v2/west-setdown-contact/primary"
OUTPUT = dock.REPORT.parent / "contact.png"
INK, MUTED, LINE = "#19333c", "#47606a", "#b7c6c4"
TEAL, ORANGE, PURPLE = "#046b6a", "#a65319", "#734d70"
RUNNERS = ("left", "center", "right")


def observations(folder):
    trial = json.loads((folder / "trial.json").read_bytes())
    for name in ("trace.csv", "contact-packets.json.gz"):
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != trial["files"][name]:
            raise ValueError("Registered trial input changed: " + name)
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
        trace = list(csv.DictReader(stream))
    times = {runner: set() for runner in RUNNERS}
    with gzip.open(folder / "contact-packets.json.gz", "rt", encoding="ascii") as stream:
        for packet in json.load(stream):
            for row in decode(base64.b64decode(packet)):
                pair = {row["collision1"]["name"], row["collision2"]["name"]}
                if row["points"] and "lift::deck::solid" in pair:
                    for runner in RUNNERS:
                        if "freight::pallet::runner_" + runner in pair:
                            times[runner].add(row["sim_s"])
    return trial, trace, times


def draw_plan(ax, registration, feeder, world):
    from matplotlib.patches import Rectangle

    geometry = registration["geometry"]
    sx, sy = geometry["staged_pallet_center_xy_m"]
    tx, ty = geometry["setdown_pallet_center_xy_m"]
    base_y = geometry["staging_xy_yaw_rad"][1]
    ax.set_aspect("equal", adjustable="box")
    # Plot north to the right, west up. Distances along either axis have the same scale.
    def footprint(x_bounds, y_bounds, **options):
        ax.add_patch(Rectangle((y_bounds[0] - sy, sx - x_bounds[1]),
                               y_bounds[1] - y_bounds[0], x_bounds[1] - x_bounds[0], **options))

    deck = dock.bounds(world, "lift", "deck")
    pusher = dock.bounds(world, "lift", "pusher")
    footprint(*deck[:2], facecolor="#e4ebe9", edgecolor=INK, linewidth=1.1)
    footprint(*pusher[:2], facecolor=PURPLE, edgecolor=PURPLE)
    board = dock.bounds(world, "freight", "pallet", "top_board")
    footprint(*board[:2], facecolor="#b8dbd2", edgecolor=TEAL, linewidth=1.6)
    footprint(board[0], (board[1][0] - (ty-sy), board[1][1] - (ty-sy)),
              facecolor="#fae6ce", edgecolor=ORANGE, linewidth=1.4)
    car = feeder["vehicle"]
    footprint((sx-car["width_m"]/2, sx+car["width_m"]/2),
              (base_y-car["length_m"]/2, base_y+car["length_m"]/2),
              facecolor="none", edgecolor=MUTED, linewidth=1.1, linestyle="--")
    fork = car["fork"]
    heel = base_y + fork["heel_x_m"]
    for cy in fork["center_y_m"]:
        cx = sx - cy
        footprint((cx-fork["width_m"]/2, cx+fork["width_m"]/2),
                  (heel, heel + fork["length_m"]), facecolor=ORANGE, edgecolor="none", alpha=.5)
    for x, y, tone in ((sx, sy, ORANGE), (tx, ty, TEAL)):
        ax.plot(y-sy, sx-x, "o", color=tone, markersize=5)
    dst = ty-sy
    dimension_y = -.90
    for x in (0, dst):
        ax.plot([x, x], [-.62, dimension_y-.04], color=LINE, lw=.8)
    ax.annotate("", (0, dimension_y), (dst, dimension_y),
                arrowprops={"arrowstyle": "<->", "color": INK, "shrinkA": 0, "shrinkB": 0, "lw": 1.1})
    ax.text(dst/2, dimension_y-.07, f"{dst:.3f} m between pallet centers", ha="center", va="top",
            weight="bold", color=INK, fontsize=10)
    gap = 1000 * geometry["board_side_to_parked_pusher_m"]
    ax.annotate(f"{gap:.0f} mm to parked pusher", (dst+.15, sx-pusher[0][1]),
                (dst-.10, 1.01), ha="center", fontsize=10, color=PURPLE,
                arrowprops={"arrowstyle": "-", "color": PURPLE, "lw": 1})
    ax.text(-.20, .71, "PALLET AT STAGING", color=ORANGE, weight="bold", fontsize=9, ha="center")
    ax.text(dst+.02, -.18, "ON DECK", color=TEAL, weight="bold", fontsize=10, ha="center")
    ax.text(-.99, .02, "PT1", ha="center", color=MUTED, weight="bold", fontsize=11)
    ax.set_xlim(-1.38, dst+.85)
    ax.set_ylim(-1.21, 1.13)
    ax.axis("off")


def draw_telemetry(ax, contacts_ax, trace, touches):
    t = [float(row["t_s"]) for row in trace]
    drive = [float(row["drive_m"]) for row in trace]
    y = [float(row["pallet_y"]) for row in trace]
    ax.plot(t, [p-y[0] for p in y], color=TEAL, lw=2.4, label="Free pallet")
    ax.plot(t, drive, color=ORANGE, ls="--", lw=1.8, label="Fork carriage")
    ax.axhline(0, lw=.8, color=LINE, zorder=0)
    ax.set_ylabel("Advance from start (m)")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.tick_params(labelbottom=False)
    for index, runner in enumerate(RUNNERS):
        times = sorted(touches[runner])
        contacts_ax.plot(times, [2-index]*len(times), "|", markersize=9, color=TEAL, alpha=.85)
    contacts_ax.set_title("Runner contact with lift deck", loc="left", fontsize=10, weight="bold", pad=5)
    contacts_ax.set(yticks=[2, 1, 0], yticklabels=["Left", "Center", "Right"], ylim=(-.5, 2.5),
                    xlabel="Gazebo time (s)")
    for plot in (ax, contacts_ax):
        plot.set_xlim(t[0], t[-1])
        plot.grid(axis="x", color="#dce4e1", lw=.65, zorder=0)
        plot.tick_params(length=0, labelsize=9, pad=5)
        for location in ("left", "top", "right"):
            plot.spines[location].set_visible(False)
        plot.spines["bottom"].set_color(LINE)


def render():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    registration = dock.registration()
    intake = json.loads(west_dock_intake.RESULT.read_bytes())
    west_dock_intake.check(intake)
    _, feeder, world, _ = dock.inputs()
    trial, trace, touches = observations(TRIAL)
    if trial["carton_id"] != registration["carton_id"] or trial["gross_kg"] != registration["gross_order_kg"]:
        raise ValueError("Setdown trial and layout registration describe different orders")
    geometry = registration["geometry"]
    if (trial["authority"] != "HOST FIXTURE" or trial["schema"] != "loadwise-west-setdown/1"
            or trial["target_deck_xy_m"] != geometry["setdown_pallet_center_xy_m"]
            or not math.isclose(trial["advance_m"], geometry["additional_straight_travel_m"], abs_tol=1e-8)):
        raise ValueError("Setdown bench geometry or control authority differs from the floor plan")
    with plt.rc_context({"font.family":"DejaVu Sans", "text.color":INK, "axes.labelcolor":MUTED,
                         "xtick.color":MUTED, "ytick.color":MUTED}):
        fig = plt.figure(figsize=(13, 7.4), facecolor="white")
        fig.text(.05, .93, "From staging to the West lift", fontsize=25, weight="bold")
        fig.text(.05, .88, f'Shipping F   /   {trial["carton_id"]}   /   {trial["gross_kg"]:g} kg gross',
                 fontsize=12, color=MUTED)
        fig.text(.05, .776, "Position before setdown", fontsize=15, weight="bold")
        fig.text(.555, .776, "Measured transfer", fontsize=15, weight="bold")
        fig.text(.05, .735, "Registered floor plan   ·   north to the right", fontsize=10, color=MUTED)
        fig.text(.555, .735, "Force-driven guide   ·   parked deck   ·   free pallet", fontsize=10, color=MUTED)
        plan = fig.add_axes([.046, .275, .445, .432])
        draw_plan(plan, registration, feeder, world)
        ax = fig.add_axes([.565, .45, .395, .239])
        contact = fig.add_axes([.565, .215, .395, .13])
        draw_telemetry(ax, contact, trace, touches)
        fig.text(.05, .122, "Dashed outline shows the staged vehicle envelope. Ticks report recorded solver contacts.",
                 fontsize=10)
        fig.text(.05, .087, f'Gazebo Sim 8 / DART  ·  {trial["step_s"]*1000:g} ms solver step  ·  {trial["run_id"]}'
                 "  ·  The guided bench starts from a separately aligned pose.", color=MUTED, fontsize=9)
        sample = intake["cases"]["arriving_pt1"]
        action, reason = sample["stdout"][1].split()[-2:]
        gross = intake["sources"]["arriving_gross_kg"]
        fig.text(.05, .035, f"Separate QNX intake test   /   {gross:g} kg   /   {action}   /   {reason}",
                 color=PURPLE, fontsize=10, weight="bold")
        image = io.BytesIO()
        fig.savefig(image, format="png", dpi=160)
        plt.close(fig)
    return image.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    png = render()
    if args.check:
        if OUTPUT.read_bytes() != png:
            raise SystemExit("Rebuild " + str(OUTPUT))
    else:
        OUTPUT.write_bytes(png)
    print(OUTPUT.relative_to(ROOT), len(png), "bytes")
