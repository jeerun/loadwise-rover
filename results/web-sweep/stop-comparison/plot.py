"""Plot the two measured distances in the Packing D timing sweep using only Python.

Run next to sweep.json. The SVG is documentation and never loaded by the app.
"""
import argparse
from itertools import groupby
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COLORS = {"wait": "#ffb372", "restart": "#aad2ff", "continue": "#76e2c8"}
LABELS = {"wait": "Waits", "restart": "Brakes, then restarts", "continue": "Keeps moving"}


def plot(data):
    rows = data["tests"]
    assert len(rows) == data["trials"] == 201
    assert [r["tick"] for r in rows] == list(range(166, 367))
    assert all(r["stop_s"] == r["tick"] / 25 for r in rows)
    assert data["stationary_window_after_request_s"] == [1.2, 4.12]
    groups = [(k, list(g)) for k, g in groupby(rows, lambda r: r["response_02"])]
    assert [len(g) for _, g in groups] == [data["waiting"], data["restarted"], data["continued"]]
    assert [k for k, _ in groups] == list(COLORS)
    x = lambda r: 115 + (r["tick"] - rows[0]["tick"]) * 4.8
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1140 598" width="1140" height="598" role="img" aria-labelledby="title desc">',
           '<title id="title">How far did Forklift 02 move while 01 stood still?</title>',
           '<desc id="desc">Each column is a browser test. Top, distance by the second truck during the same 2.92 seconds of the hold. Bottom, stopping distance of the first truck from the brake request.</desc>',
           '<rect width="1140" height="598" fill="#0d1924" rx="14"/>',
           '<g font-family="system-ui,Segoe UI,sans-serif" fill="#f3f7fa">']

    def label(px, py, content, size=20, color="#b7c9d6", anchor="start", weight=500):
        svg.append(f'<text x="{px:.2f}" y="{py}" font-size="{size}" fill="{color}" '
                   f'text-anchor="{anchor}" font-weight="{weight}">{content}</text>')

    def line(ax, ay, bx, by, color="#304251"):
        svg.append(f'<path d="M{ax:.2f} {ay}L{bx:.2f} {by}" stroke="{color}"/>')

    label(38, 42, "PACKING D     /     BROWSER SIMULATION", 18, "#88e1ce", weight=650)
    label(1096, 42, f'{len(rows)} tests   ·   0.04 s steps', anchor="end")
    label(38, 90, "Forklift 02 · Distance travelled during the 2.92 s hold", 32, "#f5f9fc", weight=650)
    for sy, n in [(199, 3), (241, 2), (283, 1), (325, 0), (406, 0.6), (449, 0.3), (492, 0)]:
        label(93, sy + 7, f"{n} m", 18, anchor="end")
        line(110, sy, 1081, sy)
    label(38, 379, "Forklift 01 · Braking distance", 25, "#f5f9fc", weight=650)
    label(594, 575, "Brake request for 01 (simulation seconds)", 20, anchor="middle")
    for key, part in groups:
        shade = COLORS[key]
        start, end = part[0], part[-1]
        distance = f'{start["distance_02_m"]:.2f}'
        assert all(f'{r["distance_02_m"]:.2f}' == distance for r in part)
        a, b = x(start), x(end)
        svg.append(f'<rect x="{a-2:.2f}" y="110" width="{b-a+4:.2f}" height="228" rx="5" fill="{shade}" opacity="0.065"/>')
        label((a+b)/2, 137, LABELS[key], 20, shade, "middle", 650)
        label((a+b)/2, 171, f"{distance} m", 28, "#f5f9fc", "middle", 700)
        for r in part:
            for col, base, top, limit, color in [("distance_02_m", 325, 199, 3., shade),
                                                  ("braking_01_m", 492, 406, 0.6, "#d2dce3")]:
                assert 0 <= r[col] <= limit
                cy = base - (base-top) * r[col] / limit
                svg.append(f'<circle cx="{x(r):.2f}" cy="{cy:.3f}" r="2" fill="{color}"/>')
        for r, align in [(start, "start"), (end, "end")]:
            # Print a distinct time on each side of the transition.
            tt = x(r)
            line(tt, 497, tt, 511, shade)
            label(tt + (5 if align == "start" else -5), 536, f'{r["stop_s"]:.2f}', 20, shade, align, 650)
        if start is not rows[0]:
            line(a-2.4, 190, a-2.4, 338, "#658192")
            line(a-2.4, 396, a-2.4, 492, "#658192")
    svg.append('</g></svg>')
    return "\n".join(svg)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = plot(json.loads((ROOT / "sweep.json").read_bytes())).encode("utf-8")
    output = ROOT / "distances.svg"
    if args.check:
        if output.read_bytes() != result:
            raise SystemExit("distances.svg differs from sweep.json")
        print("PASS 201 pairs of braking and travel distances")
    else:
        output.write_bytes(result)
