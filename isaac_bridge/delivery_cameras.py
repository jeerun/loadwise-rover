"""Camera rail for both ends of the handoff. Only lens channels are splined."""
import argparse
from pathlib import Path

from isaac_bridge.capture_reach_handoff import save, studio
from isaac_bridge.reach_cameras import LANE, RACK, interpolate
from isaac_bridge.reach_delivery import NEW

# Fixed soft lights. No headlight or luminous material follows the carrier.
WARM, COOL, KEY = [1, .82, .64], [.59, .77, 1], [.905, .968, 1]
START = LANE[:3]+RACK[:3]+[
    [[49.6, 6.59, 2.04], [49.7, 4.9, .51], 3.6, .58, 1420, WARM],
    [[51.6, 3.48, 3.58], [50.76, 5.23, .47], 2.42, 1.55, 1820, KEY],
]
RUN = LANE[:3]+[
    [[51.9, 3.5, 3.43], [51., 1.7, .8], 4., 1.92, 2140, WARM],
    [[52.8, .31, 2.18], [52.65, 2., .7], 4., .65, 1680, KEY],
    [[55.7, .55, 3.8], [54.76, 1.96, .46], 1.75, 1.48, 2740, COOL],
    [[58.45, 4.8, 1.97], [56.9, 4.65, .66], 5.9, .77, 1140, WARM],
    [[55.14, 4.46, 3.4], [56.9, 4.87, .64], 4.1, 1.38, 2190, KEY],
    [[56.67, 9.24, 3.78], [56.81, 8.75, .65], 3.2, 1.7, 2420, KEY],
    [[57.96, 6.46, 2.61], [56.84, 6.07, .49], .52, 4.21, 3600, COOL],
]
EAST = RUN+[
    [[55.3, 3.22, 3.33], [56.63, 3.31, .64], .73, 2.97, 5100, KEY],
    [[57.97, 7.39, 1.64], [56.91, 7.7, .51], .52, 2.43, 2310, WARM],
]
ROAD = RUN[-4:]+[
    [[53.72, 12., 3.06], [55.25, 10.47, .57], 3.44, 1.68, 2430, WARM],
    [[52.2, 9.56, 1.15], [52.04, 10.8, .55], 2.85, .95, 1220, COOL],
    *[[[x, 12.8, 3.42], [x-.2, 10.68, .63], 4.68, 1.06, 2150, KEY] for x in range(31, 53, 5)],
    *[[[x, 9.68, 2.46], [x+.12, 10.72, .67], 3.77, .41, 1220, WARM] for x in range(31, 53, 5)],
    *[[[x, 10.14, 3.72], [x-.39, 10.77, .67], 5.24, .56, 4820, KEY] for x in range(33, 54, 5)],
]
WEST = ROAD[6:8]+ROAD[-5:-3]+[
    [[29.83, 10.52, 3.41], [27.5, 11., .59], 2.58, 1.20, 2110, WARM],
    [[27.29, 9.64, 1.54], [27.61, 11.08, .71], 2.57, .67, 1490, COOL],
    [[25.38, 12.19, 3.44], [27.53, 11.12, .68], 2.44, 1.65, 2380, KEY],
    [[28.34, 13.78, 2.51], [27.61, 12.2, .51], 2.75, 1.16, 1930, COOL],
    [[25.45, 11.49, .80], [27.69, 12., .39], 1.66, .4, 1200, WARM],
    [[28.03, 10.43, 3.33], [27.63, 10.60, .41], 2.61, .61, 3580, KEY],
]

# (ID, reference, soft lights, film ISO, camera positions, target and mm)
# Truck-relative moves are expressed in world axes. Steering remains visible.
LENSES = [
    ("team", None, START, 251, [
        (0, 51.4, .42, .55, 48.34, 3.48, .67, 27.1),
        (40, 51.76, .50, 1.12, 48.36, 3.75, .93, 25.2),
        (91, 52.53, .99, 2.51, 48.78, 4.42, 1.31, 22.2)]),
    ("steer", "base", START, 262, [
        (92, 2.55, -1.97, .64, .05, .04, .51, 39.7),
        (153, 1.44, -1.81, .37, .02, .06, .416, 36.8),
        (186, .25, -2.15, .28, .01, .1, .45, 33.1),
        (245, -2.13, -2.27, .71, 0, .17, .65, 33.2)]),
    ("raise", None, RACK, 256, [
        (246, 49.24, 3.14, .57, 52.23, 6.51, 1.54, 21.3),
        (278, 49.19, 3.79, .80, 52.29, 6.50, 1.61, 21.62),
        (354, 49.28, 3.87, 1.48, 52.17, 6.64, 1.65, 19.91)]),
    ("pockets", None, RACK, 255, [
        (355, 51.03, 5.18, 2.22, 53.04, 6.11, 2.77, 36.3),
        (402, 51.48, 5.59, 2.47, 53.03, 6.47, 2.76, 31.5),
        (457, 51.60, 5.97, 2.697, 53.05, 6.81, 2.77, 35.1)]),
    # The independent handoff proof occupies 458..1237.
    ("release", None, LANE, 256, [
        (1238, 51.31, 1., 1.88, 48.43, 3.60, .84, 32.3),
        (1288, 51.29, .72, 1.63, 48.29, 3.79, .868, 33.1),
        (1318, 51.17, .62, 1.43, 48.27, 3.76, .872, 33.6)]),
    ("depart", "pt", RUN, 255, [
        (1319, -2.23, -2.84, .45, .13, 0, .44, 43.2),
        (1342, -1.56, -1.81, .56, -.01, .01, .45, 27.4),
        (1368, -2.45, -1.3, .88, -.15, 0, .47, 30.5)]),
    ("east", "pt", EAST, 249, [
        (1369, 2.05, .93, 2.6, .04, .08, .45, 27.2),
        (1394, 2.09, 1.3, 3.27, .04, .04, .46, 27.7),
        (1423, .49, 2.82, 2.49, 0, .06, .47, 29.8),
        (1447, -.88, 2.64, 1.61, -.02, .08, .49, 32.2)]),
    ("portal", None, ROAD, 244, [
        (1448, 52.89, 11.75, 1.35, 56.79, 8.09, .58, 50.7),
        (1474, 51.43, 11.48, .79, 55.25, 10.23, .542, 43.8),
        (1507, 48.31, 11.14, .43, 51.4, 10.65, .52, 38.2)]),
    ("corridor", "pt", ROAD, 248, [
        (1508, -2.32, 1.35, 1.69, -.04, 0, .435, 30.1),
        (1554, -.67, 2.13, 1.79, -.09, 0, .425, 25.4),
        (1591, 1.75, 2.63, 1.39, -.07, 0, .44, 31.9),
        (1635, 3.11, 1.12, .68, .02, 0, .47, 36.3)]),
    ("arrive", "pt", WEST, 249, [
        (1636, -3.24, -.70, .64, -.2, 0, .525, 40.1),
        (1681, -3.57, -.44, 1.37, -.14, 0, .50, 38.74),
        (1720, -2.77, -.45, 2.04, -.16, 0, .45, 30.2)]),
    ("lineup", None, WEST, 252, [
        (1721, 25.36, 10.83, 3.79, 26.54, 10.82, .44, 29.8),
        (1779, 25.52, 12.33, 3.77, 27.80, 10.72, .47, 32.7),
        (1869, 26.17, 13.02, 3.33, 27.55, 10.68, .46, 36.1)]),
    ("reverse", None, WEST, 249, [
        (1870, 25.17, 10.59, .69, 27.58, 10.61, .45, 31.2),
        (1938, 25.30, 11.53, .48, 27.56, 10.59, .47, 30.6),
        (2012, 25.56, 12.58, .50, 27.59, 10.65, .48, 33.7)]),
    ("receive", None, WEST, 250, [
        (2013, 24.26, 10.28, 1.42, 27.66, 11.13, .61, 29.3),
        (2052, 24.78, 10.69, .74, 27.56, 11.97, .45, 32.3),
        (2067, 24.78, 10.74, .64, 27.56, 11.98, .45, 32.13),
        (2106, 24.45, 10.87, .58, 27.61, 11.20, .51, 26.70)]),
]


def plans(track, mode, prefix="", keys=(), chosen=()):
    assert mode in ("proof", "film", "gallery")
    cfg = {"proof": ([1152, 648], 32), "gallery": ([3840, 2160], 512), "film": ([3840, 2160], 96)}
    size, spp = cfg[mode]
    output = []
    for tag, parent, lamps, iso, knots in LENSES:
        if keys and tag not in keys:
            continue
        a, b = knots[0][0], knots[-1][0]
        if chosen:
            keep = sorted(n for n in set(chosen) if a <= n <= b)
        elif mode == "proof":
            keep = sorted(set(range(a, b, 17)) | {row[0] for row in knots} | {(a+b)//2})
        elif mode == "gallery":
            keep = [n for n in (36, 166, 319, 410, 1318, 1344, 1414, 1483, 1580, 1798, 2067, 2106) if a <= n <= b]
        else:
            keep = range(a, b+1)
        shots = []
        for n in keep:
            f = track["frames"][n]
            shot = interpolate(knots, n)
            if parent:
                x, y = f["poses"]["base"][:2] if parent == "base" else f["anchors"]["pt"][12:14]
                for channel in ("eye", "target"):
                    shot[channel][0] += x
                    shot[channel][1] += y
            shots.append(shot)
        if shots:
            output.append(dict(id=prefix+tag, size=size, samples=spp, iso=iso, sun=870, dome=164, soft=lamps, shots=shots))
    if mode == "film" and not (keys or chosen):
        assert [s["frame"] for p in output for s in p["shots"]] == NEW
    if not output:
        raise ValueError("No selected cameras")
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("journey", type=Path)
    p.add_argument("mode", choices=("proof", "gallery", "film"))
    p.add_argument("output", type=Path)
    p.add_argument("--label", default="")
    p.add_argument("--keys", nargs="+")
    p.add_argument("--frames", nargs="+", type=int)
    args = p.parse_args()
    part = args.output.with_suffix(".part")
    save(part, plans(studio.read(args.journey), args.mode, args.label, args.keys, args.frames))
    if args.output.exists():
        raise FileExistsError(args.output)
    part.rename(args.output)
