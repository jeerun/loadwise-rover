"""Time-aligned view of three distinct movements from the two 1 ms host trials."""
import argparse
from html import escape
import json
from pathlib import Path

from scripts.check_reach_cargo import FILE, get, need


SVG = FILE.with_name("shift.svg")
INK, FOG, ORANGE, MINT = "#f0f5f5", "#b8cbd6", "#ffb672", "#83ebd3"
GRAPHS = (
    ("gap_mm", "Left rear tire", "Clearance above floor", 2.5),
    ("pallet_mm", "Pallet on forks", "Shift from starting position", 5.),
    ("box_mm", "Box on pallet", "Shift from starting position", .125),
)


def paired(data):
    runs = [next(r for r in data["runs"] if r["case"] == k and not r["repeat"])
            for k in ("direct-high", "direct-low")]
    for r in runs:
        need(r["step_s"] == .001 and r["stop_s"] == 5.5 and
             [q["seq"] for q in r["detail"]] == list(range(267, 313)) and
             all(abs(.02*q["seq"]-q["time_s"]) < 1e-9 for q in r["detail"]),
             "Wrong clock for the comparison")
    return runs


def plot(data):
    high, low = paired(data)
    focus = high["extremes"]["gap_mm"]
    i = focus["seq"]-267
    need(high["detail"][i] == focus, "Peak outside view")
    s = ['<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title description" '
         'width="1440" height="868" viewBox="0 0 1440 868" font-family="Segoe UI,Arial,sans-serif">',
         '<title id="title">What moved under braking?</title>',
         '<desc id="description">Two recorded left turns with the same load. The raised run shows a '
         'larger rear tire gap. The pallet shifted further on the forks in the lowered run. The box '
         'is a separate body. Each value at the cursor uses the same trial time.</desc>',
         '<rect width="1440" height="868" fill="#0a161e"/>']

    def label(a, b, text, size=20, ink=INK, weight=500, anchor="start"):
        s.append(f'<text x="{a:g}" y="{b:g}" font-size="{size}" fill="{ink}" '
                 f'font-weight="{weight}" text-anchor="{anchor}">{escape(text)}</text>')

    def line(a, b, c, d, ink, width=1, dash="none"):
        s.append(f'<path d="M{a:g} {b:g} L{c:g} {d:g}" stroke="{ink}" stroke-width="{width}" '
                 f'stroke-dasharray="{dash}"/>')

    def at(seconds):
        return 330+705*(seconds-5.34)/.90

    label(48, 48, "LOADWISE ROVER     /     SHIPPING F     /     GAZEBO     /     HOST BRAKE TEST", 17, MINT, 650)
    label(46, 112, "What moved under braking?", 49, INK, 660)
    label(48, 153, "Both trucks stopped upright. The pallet moved further on the forks in the low run.", 22, FOG)
    label(1392, 49, "12 kg carton  +  4 kg pallet", 20, INK, 550, "end")
    label(1392, 83, "Level pad   /   50 samples per second", 18, FOG, 500, "end")
    line(48, 178, 1392, 178, "#39505c")
    mark, brake = at(focus["time_s"]), at(high["stop_s"])
    label(brake, 219, "Brake request", 18, FOG, 550, "middle")
    label(mark, 219, f'{focus["time_s"]:.2f} s', 19, INK, 700, "middle")
    for x, title, color, dash in [(1120, "Raised", ORANGE, "none"), (1289, "Low", MINT, "9 5")]:
        line(x-34, 213, x+2, 213, color, 4, dash)
        label(x+13, 219, title, 19, color, 650)
    for row, (key, title, detail, maximum) in enumerate(GRAPHS):
        top = 245+156*row
        bottom = top+121
        label(48, top+42, title, 24, INK, 650)
        label(48, top+74, detail, 17, FOG)
        for end in (.25, .5, .75, 1., 0.):
            level = bottom-121*end
            line(330, level, 1035, level, "#304755" if end else "#648192")
            if end in (1., 0.):
                label(310, level+6, f"{maximum*end:g}", 17, FOG, 500, "end")
        for tick in (5.4, 5.6, 5.8, 6, 6.2):
            line(at(tick), top, at(tick), bottom, "#28404e")
            if row == 2:
                label(at(tick), bottom+32, f"{tick:.2f}", 17, FOG, 500, "middle")
        line(brake, top-4, brake, bottom, FOG, 2, "4 5")
        line(mark, top-4, mark, bottom, INK, 1.5)
        for r, col, dash, right in ((high, ORANGE, "none", 1213), (low, MINT, "10 5", 1378)):
            values = r["detail"]
            yy = [bottom-121*q[key]/maximum for q in values]
            need(min(yy) >= top and max(yy) <= bottom+1, "Exceeded plot limits")
            line_data = " ".join(f'{at(q["time_s"]):.2f},{v:.2f}' for q, v in zip(values, yy))
            s.append(f'<polyline points="{line_data}" fill="none" stroke="{col}" '
                     f'stroke-width="3.8" stroke-dasharray="{dash}" stroke-linejoin="round"/>')
            s.append(f'<circle cx="{mark:g}" cy="{yy[i]:.2f}" r="6.5" fill="{col}" stroke="#081318" stroke-width="2"/>')
            sample = values[i][key]
            label(right, top+61, "<0.001" if 0 < sample < .001 else f"{sample:.3f}", 35, col, 640, "end")
            label(right, top+88, "mm", 17, FOG, 500, "end")
        line(1066, top, 1066, bottom, "#38515f")
    label(48, 708, "Trial time (s)", 18, FOG, 550)
    line(48, 743, 1392, 743, "#39505c")
    label(48, 787, "The cursor marks the raised truck’s largest gap. The two right columns share that instant.", 21, INK, 550)
    label(48, 824, "Each vertical scale is in millimetres. Shifts use the moving fork or pallet frame from 1.50 s. Lines join sampled poses.", 19, FOG)
    return ("\n".join([*s, "</svg>", ""])).encode("utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path)
    dest = cli.parse_args().record
    expected = plot(json.loads(get(FILE)))
    if dest:
        with dest.open("xb") as out:
            out.write(expected)
    need(get(dest or SVG) == expected, "Cargo chart has changed")
    print("PASS", len(expected), "bytes, 3 aligned panels")
