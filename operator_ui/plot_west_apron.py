"""Draw matched dock approaches and the host's signed speed under native QNX commands."""
import argparse
import gzip
import io
import json
import math

from sim.shipping_west_route import GROUND, ROOT, ROUTE, freight_hulls, obstacles, read, step
from sim.west_apron_study import candidate_obstacles, corners


STUDY = ROOT / "results/endurance-v2/west-apron-study"
BASELINE_SURVEY = ROOT / "results/endurance-v2/shipping-west-route/survey.json"
OUTPUT = STUDY / "comparison.png"
INK = "#18333b"
MUTED = "#46626b"
COLORS = ("#35495a", "#ae4819", "#006c72")


def dock_view(ax, route, solids, feeder, color):
    from matplotlib.patches import Polygon

    x, y, _ = route["west_pose"]
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(x - 4.0, x + 5.0)
    ax.set_ylim(y - 3.3, y + 2.25)
    for name, box in solids.items():
        points = corners(box)
        if not (max(px for px, _ in points) >= ax.get_xlim()[0]
                and min(px for px, _ in points) <= ax.get_xlim()[1]
                and max(py for _, py in points) >= ax.get_ylim()[0]
                and min(py for _, py in points) <= ax.get_ylim()[1]):
            continue
        lift = name.startswith("lift/")
        face = "#a9c0c3" if lift else "#d4d9d5"
        if name.startswith("recess/"):
            face = "#7baaa3"
        ax.add_patch(Polygon(points, facecolor=face,
                             edgecolor="#657d81", linewidth=.7, zorder=1))

    # Keep the fixed docked chassis and offset pallet at their registered yaw.
    for hull, face in zip(freight_hulls(feeder, route["west_pose"]), ("#6f8588", "#e4bb68")):
        ax.add_patch(Polygon(corners(hull), facecolor=face, edgecolor=INK, alpha=.70, lw=1, zorder=2))
    approach = next(p["s_m"] for p in route["checkpoints"] if p["id"] == "west_approach")
    nearest_y = math.inf
    nearest_hulls = ()
    for index, segment in enumerate(route["segments"]):
        count = max(2, math.ceil(segment["length_m"] / .04))
        points = [step(segment["start_pose"], segment["direction"] * segment["length_m"] * i / count,
                       segment["curvature_per_m"]) for i in range(count + 1)]
        ax.plot([p[0] for p in points], [p[1] for p in points], color=color, lw=2.1, zorder=3)
        if segment["s_m"] >= approach - 1e-7:
            for pose in points:
                hulls = freight_hulls(feeder, pose)
                y_min = min(py for hull in hulls for _, py in corners(hull))
                if y_min < nearest_y:
                    nearest_y, nearest_hulls = y_min, hulls
        if index and segment["direction"] != route["segments"][index - 1]["direction"]:
            ax.plot(*segment["start_pose"][:2], "o", ms=3.7, mew=.65,
                    markeredgecolor=color, markerfacecolor="white", zorder=4)
    for hull in nearest_hulls:
        ax.add_patch(Polygon(corners(hull), facecolor="none", edgecolor=color,
                             lw=1.2, ls="--", zorder=3))
    ax.text(x, y + 1.8, "WEST LIFT", ha="center", va="center", color=INK, fontsize=9, weight="bold")
    ax.plot([x - 3.65, x - 2.65], [y - 2.95] * 2, color=INK, lw=2.4)
    ax.text(x - 3.15, y - 2.83, "1 m", ha="center", va="bottom", color=INK, fontsize=8.5)
    ax.set(xticks=[], yticks=[], facecolor="#f4f5ed")
    for spine in ax.spines.values():
        spine.set_color("#cad3ce")


def signed_speed(path, dt):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        records = [json.loads(line) for line in stream]
    return ([(row["seq"] - 1) * dt for row in records], [row["pt_state"][1] for row in records])


def render(layouts, feeder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with plt.rc_context({"font.family": "DejaVu Sans", "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK}):
        fig = plt.figure(figsize=(15.4, 9.25), facecolor="white")
        fig.text(.06, .945, "West lift approach", fontsize=27, weight="bold")
        fig.text(.06, .905, "PT1  /  Shipping F to West staging", fontsize=12, color=MUTED)
        grid = fig.add_gridspec(2, len(layouts), left=.06, right=.967, top=.79, bottom=.16,
                               height_ratios=[1.2, 1], hspace=.38, wspace=.09)
        traces = grid[1, :].subgridspec(len(layouts), 1, hspace=.14)
        end = max(item[4]["duration_s"] for item in layouts) + 5
        for i, (title, route, fixed, survey, result, log) in enumerate(layouts):
            ax = fig.add_subplot(grid[0, i])
            dock_view(ax, route, fixed, feeder, COLORS[i])
            if "recess" in survey:
                recess = survey["recess"]
                a, b = recess["x_interval_m"]
                face_y = recess["original_court_face_y_m"]
                ax.plot([a, b], [face_y] * 2, ls=":", color=MUTED, lw=1.1, zorder=2)
                ax.annotate("Former wall line", xy=(a + .45, face_y), xytext=(a + .5, face_y - 1.3),
                            fontsize=8, color=MUTED, arrowprops={"arrowstyle": "-", "color": MUTED, "lw": .8})
            ax.set_title(title, fontsize=15, weight="bold", color=COLORS[i], loc="left", pad=24)
            gap_mm = math.floor(1000 * survey["continuous_fixed_gap_lower_bound_m"])
            ax.text(0, 1.035, f'{result["gear_changes"]} reversals   /   {result["duration_s"]:.2f} s to stage'
                    f'   /   ≥{gap_mm} mm gap¹', transform=ax.transAxes, fontsize=9.7)
            t, v = signed_speed(log, feeder["control"]["step_s"])
            speed = fig.add_subplot(traces[i])
            speed.plot(t, v, color=COLORS[i], lw=1.5)
            speed.plot(t[-1], v[-1], "o", color=COLORS[i], ms=3.7)
            speed.annotate(f'{t[-1]:.2f} s', (t[-1], v[-1]), xytext=(5, 6),
                           textcoords="offset points", color=COLORS[i], fontsize=9)
            speed.text(.015, .36, title, transform=speed.transAxes, color=COLORS[i], fontsize=9)
            speed.set(xlim=(0, end), ylim=(-.28, 1.04), yticks=[-.16, .90])
            speed.set_yticklabels(["−0.16", "0.90"], fontsize=8)
            speed.axhline(0, lw=.8, color="#87989a", zorder=0)
            speed.grid(axis="x", color="#e4e8e4", lw=.5)
            speed.tick_params(length=0)
            for spine in speed.spines.values():
                spine.set_visible(False)
            if i == 0:
                speed.set_title("Signed speed on the same simulation clock  (m/s)", loc="left",
                                fontsize=14, weight="bold", pad=9)
            if i == len(layouts) - 1:
                speed.set_xlabel("Time from release at Shipping F (s)")
            else:
                speed.tick_params(labelbottom=False)
        fig.text(.06, .074, "Circles mark reversals. Color outlines show the loaded truck nearest the wall during parking."
                 " The shaded footprint shows its final pose.",
                 fontsize=10.2)
        fig.text(.06, .044, "¹ Conservative swept clearance over the whole route. Native QNX commands drive a host kinematic model."
                 " One clear run per layout.", fontsize=9.4, color=MUTED)
        buffer = io.BytesIO()
        fig.savefig(buffer, format="png", dpi=150)
        plt.close(fig)
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    feeder = read(GROUND)
    report = read(STUDY / "native/report.json")["layouts"]
    layouts = []
    for key, title, route, fixed, survey in (
        ("baseline", "Current route", ROUTE, obstacles(feeder), BASELINE_SURVEY),
        ("existing", "Revised route, same aisle", STUDY / "existing-route.json", obstacles(feeder),
         STUDY / "existing-survey.json"),
        ("alternative", "Recessed wall pocket", STUDY / "route.json", candidate_obstacles(feeder), STUDY / "survey.json"),
    ):
        result = report[key]
        layouts.append((title, read(route), fixed, read(survey), result, STUDY / "native" / result["log_file"]))
    image = render(layouts, feeder)
    if args.check:
        if OUTPUT.read_bytes() != image:
            raise SystemExit(f"Stale plot: {OUTPUT}")
    else:
        OUTPUT.write_bytes(image)
    print(f"{OUTPUT.relative_to(ROOT)}  {len(image):,} bytes")


if __name__ == "__main__":
    main()
