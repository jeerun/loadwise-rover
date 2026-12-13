"""Continuity cameras for F-N2-L3-B5, in the web model's metre frame.

The shutter index selects poses from the export, never from the camera.
A setup is (frame, eye_x, eye_y, eye_z, target_x, target_y, target_z, lens_mm).
"""
import argparse
import json
import math
from pathlib import Path

RACK = [
    [[51.13, 4.78, 4.27], [53.03, 6.06, .88], 2.26, 1.56, 3390, [1, .89, .74]],
    [[54.02, 6.54, 1.18], [53.02, 5.75, .42], .62, 1.75, 2360, [.47, .74, 1]],
    [[52.35, 3.75, 1.26], [53.06, 5.8, .37], 2.68, .58, 2440, [.78, .90, 1]],
    [[52.09, 6.74, 4.14], [53.12, 7.19, 2.92], 2.2, .62, 1640, [.89, .935, 1]],
    [[53.74, 5.35, 3.82], [53.11, 7.14, 3.01], 1.24, .54, 1680, [1, .87, .70]],
    [[53.14, 6.60, .87], [52.85, 5.19, .48], 1.48, .44, 1550, [1, .70, .46]],
    [[50.01, 5.69, 3.38], [51.16, 4.98, .39], 1.32, .68, 2270, [.6, .8, 1]],
]
LANE = [
    [[47.22, 5.36, 2.42], [48.1, 3.30, .71], 2.85, .66, 2900, [.84, .91, 1]],
    [[45.60, 2.10, 2.80], [48.1, 3.35, .72], 2.30, 1.9, 1100, [1, .87, .78]],
    [[50.24, .98, 2.35], [48.1, 3.3, .63], 2.45, 2, 1120, [.85, .94, 1]],
    [[48.15, 1.43, .31], [48.1, 3.33, .38], 3.12, .26, 530, [.87, .95, 1]],
    [[50.86, 4.47, 1.96], [49.32, 4.19, 1.0], .8, 2.44, 1500, [.58, .8, 1]],
    [[48.72, 2.35, 2.73], [48.05, 3.34, .41], 2.1, 1.14, 850, [1, .82, .59]],
]
# Each cut contains all samples up to and including its last anchor. In
# particular, neither the lowering nor the change of owner spans a cut.
SETUPS = [
    ("slot", RACK, 268, [
        (0, 54.20, 6.05, 2.833, 53.10, 7.11, 2.959, 34.8),
        (34, 54.39, 6.22, 2.785, 53.10, 7.06, 2.936, 33.3),
        (77, 54.32, 6.12, 2.824, 53.04, 6.87, 3.002, 31.1)]),
    ("lift", RACK, 256, [
        (78, 48.89, 3.73, 1.21, 52.75, 6.82, 1.649, 21.7),
        (178, 49.17, 4.06, 1.39, 52.74, 6.29, 1.678, 19.5),
        (202, 49.32, 4.08, 1.36, 52.76, 6.25, 1.570, 19.85),
        (253, 50.49, 3.66, .702, 52.77, 6.08, .940, 25.8),
        (292, 50.82, 3.45, .468, 52.88, 5.96, .664, 32.0)]),
    ("aisle", RACK, 279, [
        (293, 54.27, 3.59, .72, 52.89, 5.92, .625, 27.6),
        (352, 53.77, 2.58, .59, 51.48, 5.45, .602, 37.5),
        (382, 53.44, 2.42, .60, 51.02, 5.34, .598, 38.9),
        (431, 52.26, 2.47, .74, 49.82, 5.69, .589, 39.2),
        (455, 51.64, 2.38, .87, 49.12, 5.89, .678, 41.1)]),
    ("bend", LANE, 251, [
        (456, 52.38, 1.47, 3.39, 48.61, 4.68, 1.337, 24.1),
        (527, 52.23, .92, 3.04, 48.75, 4.12, 1.175, 23.3),
        (568, 52.14, .64, 2.62, 49.15, 3.42, 1.09, 20.7),
        (595, 52.13, .55, 2.43, 49.31, 3.26, 1.07, 20.4)]),
    ("exchange", LANE, 267, [
        (596, 51.04, .54, 1.02, 49.040, 3.33, .621, 26.85),
        (640, 50.02, .54, .849, 48.335, 3.33, .600, 32.1),
        (660, 49.87, .52, .798, 48.289, 3.33, .606, 32.6),
        (700, 49.62, .43, .900, 48.889, 3.33, .679, 23.4),
        (716, 49.60, .38, .911, 48.981, 3.33, .681, 22.2)]),
    ("stack", LANE, 252, [
        (717, 49.81, .87, 1.06, 48.048, 3.33, .535, 35),
        (779, 49.26, 1.09, .677, 47.990, 3.33, .541, 33)]),
]


def interpolate(knots, n):
    """Monotone cubic interpolation per lens channel. Smooth at internal knots."""
    def tangent(j, k):
        if j == 0 or j == len(knots)-1:
            return 0.
        a, b, c = knots[j-1:j+2]
        u = (b[k]-a[k]) / (b[0]-a[0])
        v = (c[k]-b[k]) / (c[0]-b[0])
        return 2*u*v/(u+v) if u*v > 0 else 0.

    for i, (a, b) in enumerate(zip(knots, knots[1:])):
        if a[0] <= n <= b[0]:
            width = b[0]-a[0]
            t = (n-a[0])/width
            s = t*t*(3-2*t)
            values = [
                round(a[k]*(1-s)+b[k]*s+width*t*(1-t)*((1-t)*tangent(i, k)-t*tangent(i+1, k)), 7)
                for k in range(1, 8)]
            assert all(math.isfinite(v) for v in values)
            return dict(frame=n, eye=values[:3], target=values[3:6], mm=values[6])
    raise ValueError(n)


def plans(mode, first=0, last=779, label=""):
    assert 0 <= first <= last < 780
    output = []
    for ident, lamps, iso, knots in SETUPS:
        a, b = knots[0][0], knots[-1][0]
        if mode == "gallery":
            picks = [n for n in (22, 176, 410, 516, 654, 760) if a <= n <= b]
        elif mode == "proof":
            picks = sorted({k[0] for k in knots} | set(range(a, b, 23)) |
                           {n for n in (34, 43, 185, 277, 496, 585, 644, 654, 659, 713) if a <= n <= b})
        else:
            picks = range(a, b+1)
        shots = [interpolate(knots, n) for n in picks if first <= n <= last]
        if not shots:
            continue
        size, samples = {"proof": ([1152, 648], 32), "gallery": ([3840, 2160], 512),
                         "film": ([3840, 2160], 96)}[mode]
        shots[0]["warmup"] = 245
        output.append(dict(id=label+ident, size=size, renderer="PathTracing", samples=samples,
                           iso=iso, dome=164, sun=870, sun_eye=[11., 2., 23.], lights=.72,
                           soft=lamps, shots=shots))
    if mode == "film":
        assert [s["frame"] for p in output for s in p["shots"]] == list(range(first, last+1))
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("proof", "gallery", "film"))
    cli.add_argument("out", type=Path)
    cli.add_argument("--label", default="")
    cli.add_argument("--first", type=int, default=0)
    cli.add_argument("--last", type=int, default=779)
    args = cli.parse_args()
    draft = args.out.with_suffix(".part")
    if args.out.exists():
        raise FileExistsError(args.out)
    with draft.open("x", encoding="utf8") as f:
        json.dump(plans(args.mode, args.first, args.last, args.label), f, allow_nan=False)
    draft.rename(args.out)
