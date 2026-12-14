"""Draw the side view and signed moments from a single archived stationary pose."""
import argparse
import gzip
from hashlib import sha256
from html import escape
from itertools import product
import json
from pathlib import Path
from xml.etree import ElementTree

from scripts.check_reach_moment import BASE, FILE, OUT, get, inward, need, world_point
from scripts.draw_reach_cargo import FOG, INK, MINT, ORANGE


SVG = OUT.with_suffix(".svg")
GRID, BLUE, DARK = "#344b58", "#91bfff", "#0a161e"


def elevation(source, seq):
    """Project the actual collision extents on the longitudinal plane of the truck."""
    folder = BASE / "direct-high"
    world = ElementTree.fromstring(get(folder/"world.sdf", source["world.sdf"])).find("world")
    moves = json.loads(gzip.decompress(get(folder/"poses.json.gz", source["poses.json.gz"])))
    frame = moves["frames"][seq-1]
    need(frame["seq"] == seq and round(1e9*frame["time_s"]) == 1_400_000_000, "Wrong calibration pose")
    order = moves["link_order"]
    poses = frame["poses"]
    right, left = (poses["rover"][order["rover"].index("wheel_f"+side)] for side in "rl")

    def project(p):
        return 280 - 145*inward(right, left, p), 716 - 145*p[2]

    for group, names in order.items():
        for index, name in enumerate(names):
            link = world.find(f"model[@name='{group}']/link[@name='{name}']")
            pose = poses[group][index]
            for shape in link.findall("collision"):
                key = shape.get("name")
                if key == "tire":
                    if name.endswith("l"):
                        yield key, (*project(pose), float(shape.findtext("geometry/sphere/radius"))*145)
                    continue
                center = list(map(float, shape.findtext("pose").split()))
                size = list(map(float, shape.findtext("geometry/box/size").split()))
                need(center[3:] == [0., 0., 0.] and not shape.find("pose").get("relative_to"),
                     "Expected a link-aligned box")
                corners = [world_point(pose, [x + w*s for x, w, s in zip(center[:3], size, signs, strict=True)])
                           for signs in product((-.5, .5), repeat=3)]
                xs, ys = zip(*(project(p) for p in corners))
                yield "pallet" if group == "pallet" else key, (min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys))


def plot(data):
    archive = json.loads(get(FILE, data["source"]))
    high = next(r for r in archive["runs"] if not r["repeat"] and r["case"] == "direct-high")
    run = next(r for r in data["runs"] if r["run"] == high["run"])
    row = dict(zip(data["fields"], run["rows"][-1], strict=True))
    need(row["seq"] == 70 and run["complete"] == 31 and 0 < row["net_nm"] < row["cw_nm"] and
         row["other_truck_nm"] > 0 > row["payload_nm"], "Different stationary comparison")
    s = ['<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" '
         'width="1440" height="868" viewBox="0 0 1440 868" font-family="Segoe UI,Arial,sans-serif">',
         '<title id="title">Why the rear wheels still carry weight</title>',
         '<desc id="desc">On the stationary truck, the counterweight behind the front axle more than '
         'offsets the carton and pallet in front of it. The rear wheel reactions agree with the '
         'calculation at this pose. A moving truck needs a separate test.</desc>',
         f'<rect width="1440" height="868" fill="{DARK}"/>']

    def label(x, y, msg, size=19, color=INK, bold=500, anchor="start"):
        s.append(f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" '
                 f'font-weight="{bold}" text-anchor="{anchor}">{escape(msg)}</text>')

    def line(x, y, u, v, color=GRID, width=1, dash="none"):
        s.append(f'<path d="M{x:g} {y:g} L{u:g} {v:g}" stroke="{color}" stroke-width="{width}" '
                 f'stroke-dasharray="{dash}"/>')

    def dot(x, y, r, fill, stroke):
        s.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="2"/>')

    label(48, 46, "LOADWISE ROVER    /    SHIPPING F    /    F-RT", 18, MINT, 650)
    label(1392, 46, "RECORDED GAZEBO    /    STATIONARY    /    1.40 s", 18, FOG, 550, "end")
    label(46, 113, "What holds the truck down?", 50, INK, 680)
    label(48, 155, "The 48 kg counterweight sits behind the front axle. The pallet and carton pull the other way.",
          23, FOG)
    line(48, 185, 1392, 185)
    line(550, 218, 550, 767)
    label(48, 232, "SIDE VIEW", 17, FOG, 650)
    parts = list(elevation(high["sources"], row["seq"]))
    colors = {"counterweight": MINT, "box": ORANGE, "pallet": "#cc9560"}
    for key, vals in parts:
        if key == "tire":
            continue
        a, b, w, h = vals
        s.append(f'<rect x="{a:.2f}" y="{b:.2f}" width="{w:.2f}" height="{h:.2f}" '
                 f'fill="{colors.get(key, "#9eb6c3")}" stroke="{DARK}" stroke-width=".5"/>')
        if key == "box":
            label(a+w/2, b+h/2+7, "12 kg", 23, DARK, 700, "middle")
            label(a+w/2, b+h+57, "+ 4 kg pallet", 19, ORANGE, 600, "middle")
    for key, vals in parts:
        if key == "tire":
            a, b, r = vals
            dot(a, b, r, DARK, FOG)
            dot(a, b, r*.35, GRID, FOG)
    line(48, 716, 514, 716, FOG, 1.5)
    gx, gy = 280-145*row["setback_m"], 716-145*row["ht_m"]
    line(gx, gy, gx, 716, INK, 2, "4 5")
    dot(gx, gy, 8, DARK, INK)
    dot(gx, gy, 1.5, INK, INK)
    line(48, gy, gx-8, gy, INK)
    label(48, gy-40, "Center of mass", 21, INK, 620)
    label(48, gy-13, f'{row["setback_m"]*1000:.1f} mm behind axle', 17, FOG)
    label(48, 638, "48 kg", 22, MINT, 650)
    line(48, 652, 207, 652, MINT)
    line(280, 686, 318, 648, ORANGE, 2)
    line(318, 648, 474, 648, ORANGE, 2)
    label(318, 633, "Front axle", 20, ORANGE, 620)
    rear = 280-145*row["span_m"]
    for x in (rear, 280):
        line(x, 723, x, 745, FOG)
    line(rear, 735, 280, 735, FOG)
    label((280+rear)/2, 768, f'{row["span_m"]*1000:.0f} mm wheelbase', 18, FOG, 550, "middle")

    label(604, 232, "MOMENT ABOUT THE FRONT AXLE", 17, FOG, 650)
    label(1392, 232, "N·m", 18, FOG, 650, "end")
    zero = 958
    line(zero, 264, zero, 525, FOG)
    for n, (title, key, color) in enumerate((("Counterweight", "cw_nm", MINT),
                                             ("Rest of truck", "other_truck_nm", BLUE),
                                             ("Pallet + carton", "payload_nm", ORANGE),
                                             ("Net restoring moment", "net_nm", INK))):
        y, val = 296+n*69, row[key]
        if n == 3:
            line(604, y-36, 1392, y-36)
        label(604, y+8, title, 21, color, 600)
        line(zero, y, zero+1.17*val, y, color, 21)
        label(1392, y+8, f"{val:+.2f}".replace("-", "−"), 25, color, 650, "end")

    label(604, 592, "REAR WHEELS TOGETHER", 17, FOG, 650)
    for x, color, key, detail in ((604, INK, "predicted_rear_n", "Gravity moment ÷ wheelbase"),
                                  (1010, MINT, "rear_n", "Measured left + right")):
        label(x, 662, f'{row[key]:.3f} N', 44, color, 650)
        label(x, 699, detail, 21, FOG)
    label(604, 757, "Both values use the same stationary pose on a level pad.", 19, FOG)
    line(48, 795, 1392, 795)
    label(48, 838, "Check the wheel gaps during the turn. A static balance cannot predict the stop.", 21, INK, 560)
    label(1392, 838, "DIRECT-HIGH   /   SAMPLE 70", 17, FOG, 600, "end")
    return ("\n".join([*s, "</svg>", ""])).encode("utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path)
    dest = cli.parse_args().record
    expected = plot(json.loads(get(OUT)))
    if dest:
        with dest.open("xb") as out:
            out.write(expected)
    need(get(dest or SVG) == expected, "Moment figure has changed")
    print("PASS", len(expected), "bytes, sample 70")
