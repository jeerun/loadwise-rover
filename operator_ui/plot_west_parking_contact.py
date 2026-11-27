"""Show the measured PT1 parking path and heading beside its registered reference."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math

from gazebo_bridge.west_parking_world import OUT, ROUTES, local_solids
from sim.west_apron_study import corners


OUTPUT = OUT / "parking.png"
INK, GREY, TEAL, ORANGE = "#1c363e", "#52646a", "#006d70", "#ae481b"


def recorded(layout, step, reports):
    key = f"{layout}-{step}"
    folder = OUT / key
    record = json.loads((folder / "trial.json").read_bytes())
    report = reports[key]
    path = folder / "trace.csv.gz"
    if (report["run_id"] != record["run_id"] or record["layout"] != layout
            or report["qnx_source"] != record["qnx_run"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != record["files"][path.name]):
        raise ValueError(f"Mismatch in {key} registration")
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    return rows, report


def series(rows, key):
    return [float(row[key]) for row in rows]


def draw_panel(fig, grid, index, layout, title, reports):
    from matplotlib.patches import Polygon

    rows, summary = recorded(layout, "1ms", reports)
    _, fine = recorded(layout, "0p5ms", reports)
    route = json.loads(ROUTES[layout].read_bytes())
    x0, y0, yaw0 = route["west_pose"]
    top = fig.add_subplot(grid[0, index])
    top.set_aspect("equal", adjustable="box")
    top.set_xlim(-2.15, .92)
    top.set_ylim(-2.04, 1.02)
    top.set_facecolor("#f7f8f3")
    for name, shape in local_solids(layout).items():
        points = [(x-x0, y-y0) for x, y in corners(shape)]
        top.add_patch(Polygon(points, facecolor="#bdd0ca" if name.startswith("recess/") else "#d8ded8",
                              edgecolor="#8e9c9b", lw=.6))
    top.set_title(title, loc="left", fontsize=14, weight="bold", pad=24)
    top.text(0, 1.035, f'{summary["position_error_m"]*1000:.0f} mm position error'
             f'   ·   {summary["heading_error_deg"]:.1f}° heading error',
             transform=top.transAxes, fontsize=9.3, color=GREY)
    top.set(xticks=[], yticks=[])
    for spine in top.spines.values():
        spine.set_color("#c8d0ca")
    top.plot([-.9,-.4], [-1.81]*2, color=INK, lw=2.1)
    top.text(-.65, -1.75, "0.5 m", ha="center", va="bottom", fontsize=8, color=INK)
    xs, ys = series(rows, "x_m"), series(rows, "y_m")
    refx, refy = series(rows, "reference_x_m"), series(rows, "reference_y_m")
    top.plot([x-x0 for x in refx], [y-y0 for y in refy], "--", color=TEAL, lw=2.5)
    top.plot([x-x0 for x in xs], [y-y0 for y in ys], color=ORANGE, lw=1.6)
    top.plot(xs[0]-x0, ys[0]-y0, "o", color=INK, ms=4)
    top.annotate("Start", (xs[0]-x0, ys[0]-y0), xytext=(-2,8), textcoords="offset points", ha="left", fontsize=8)
    for x, y, yaw, tone in ((0., 0., yaw0, TEAL),
                           (xs[-1]-x0, ys[-1]-y0, float(rows[-1]["yaw_rad"]), ORANGE)):
        top.annotate("", xy=(x+.52*math.cos(yaw), y+.52*math.sin(yaw)), xytext=(x,y),
                     arrowprops={"arrowstyle":"-|>", "color":tone, "lw":2.6, "mutation_scale":15,
                                 "shrinkA":0, "shrinkB":0})
        top.plot(x, y, "o", ms=5, mfc="white", mec=tone, mew=1.4)
    top.text(.98, .98, "N ↑", transform=top.transAxes, ha="right", va="top", fontsize=9, color=GREY)

    heading = fig.add_subplot(grid[1, index])
    t = series(rows, "time_s")
    for key, color, style in (("reference_yaw_rad", TEAL, "--"), ("yaw_rad", ORANGE, "-")):
        angles = series(rows, key)
        turns = [math.degrees(math.remainder(angles[0]-a, math.tau)) for a in angles]
        heading.plot(t, turns, linestyle=style, color=color, lw=2)
    heading.set(xlabel="Gazebo time (s)", yticks=[0, 45, 90], ylim=(-7,103), xlim=(0,42))
    heading.grid(axis="y", color="#dde5e2", lw=.7)
    heading.tick_params(length=0, pad=5)
    for name in ("top","right","left"):
        heading.spines[name].set_visible(False)
    heading.spines["bottom"].set_color("#b9c8c3")
    if index == 0:
        heading.set_ylabel("Turn from start (°)")
    heading.set_title("Turn through the parking maneuver", loc="left", fontsize=10, pad=6)
    heading.text(0, -.56, f'0.5 ms repeat   /   {fine["position_error_m"]*1000:.0f} mm position error'
                 f'   /   {fine["heading_error_deg"]:.1f}° heading error',
                 transform=heading.transAxes, fontsize=9, color=GREY)


def render():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    reports = json.loads((OUT / "report.json").read_bytes())["runs"]
    with plt.rc_context({"font.family":"DejaVu Sans", "text.color":INK, "axes.labelcolor":GREY,
                         "xtick.color":GREY, "ytick.color":GREY}):
        fig = plt.figure(figsize=(11.2, 8.4), facecolor="white")
        fig.text(.07, .937, "PT1 misses the West dock heading", fontsize=24, weight="bold")
        fig.text(.07, .898, "Recorded QNX speed commands replayed on the loaded wheel-contact model",
                 fontsize=11, color=GREY)
        fig.legend(handles=[Line2D([],[], color=TEAL, ls="--", lw=2, label="Route reference"),
                            Line2D([],[], color=ORANGE, lw=2, label="Gazebo chassis")],
                   loc="upper left", bbox_to_anchor=(.059,.887), ncols=2, frameon=False, fontsize=10)
        grid = fig.add_gridspec(2, 2, left=.086, right=.955, top=.755, bottom=.158,
                               height_ratios=[2.9,1], hspace=.33, wspace=.20)
        for i,(name,title) in enumerate((("baseline","Current aisle"),("alternative","Recessed wall pocket"))):
            draw_panel(fig, grid, i, name, title, reports)
        fig.text(.07, .052, "Arrows show the required and measured final headings. Both panels use the same floor scale.",
                 fontsize=10)
        fig.text(.07, .025, "Gazebo Sim 8 / DART   ·   1 ms traces with separate 0.5 ms repetitions"
                 "   ·   Four fixed parallel wheel axes and a free pallet.", color=GREY, fontsize=9)
        image = io.BytesIO()
        fig.savefig(image, format="png", dpi=155)
        plt.close(fig)
    return image.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    image = render()
    if args.check:
        if OUTPUT.read_bytes() != image:
            raise SystemExit("Rebuild " + str(OUTPUT))
    else:
        OUTPUT.write_bytes(image)
    print(OUTPUT.relative_to(OUT.parent.parent.parent), len(image), "bytes")
