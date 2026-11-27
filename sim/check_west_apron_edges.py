"""Cross-check all three West paths by measuring the distance between polygon edges."""
import argparse
import math
from pathlib import Path

from sim import shipping_west_route as original
from sim import west_apron_existing as existing
from sim import west_apron_study as study
from sim.square_rail import ROOT, read, require, signature

REPORT = study.OUT / "edge-check.json"
SPACING_M = .002


def corners(x, y, hx, hy, c, s):
    return [(x+c*u-s*v, y+s*u+c*v) for u, v in ((-hx,-hy), (hx,-hy), (hx,hy), (-hx,hy))]


def point_to_edge_squared(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    px, py = p[0]-a[0], p[1]-a[1]
    t = max(0., min(1., (px*dx + py*dy)/(dx*dx + dy*dy)))
    return (px-t*dx)**2 + (py-t*dy)**2


def signed_gap(first, second):
    """For disjoint convex rectangles the closest point lies on a vertex and an edge."""
    separating = -math.inf
    for points in (first, second):
        for i in (0, 1):
            a, b = points[i], points[i+1]
            u, v = a[1]-b[1], b[0]-a[0]
            length = math.hypot(u, v)
            low_a, high_a = minmax(x*u+y*v for x, y in first)
            low_b, high_b = minmax(x*u+y*v for x, y in second)
            separating = max(separating, max(low_b-high_a, low_a-high_b)/length)
    if separating <= 0:
        return separating
    return math.sqrt(min(point_to_edge_squared(p, polygon[i-1], polygon[i])
                         for points, polygon in ((first, second), (second, first))
                         for p in points for i in range(4)))


def minmax(projections):
    values = tuple(projections)
    return min(values), max(values)


def measure(route, solids, feeder):
    vehicle, load = feeder["vehicle"], feeder["load"]
    ox, oy = load["offset_xy_m"]
    half_l, half_w = (v/2 for v in load["size_m"][:2])
    body_l, body_w = vehicle["length_m"]/2, vehicle["width_m"]/2
    radius = max(math.hypot(body_l, body_w), math.hypot(half_l+abs(ox), half_w+abs(oy)))
    fixed = []
    for key, (x, y, hx, hy, c, s) in solids.items():
        fixed.append((key, x, y, hx*abs(c)+hy*abs(s), hx*abs(s)+hy*abs(c),
                      corners(x, y, hx, hy, c, s)))
    best, raw_min = math.inf, math.inf
    samples = 0
    for seg in route["segments"]:
        x0, y0, yaw = seg["start_pose"]
        k = seg["curvature_per_m"]
        n = math.ceil(seg["length_m"]/SPACING_M)
        delta = seg["length_m"]/n
        bound = delta/2*(1+abs(k)*radius)
        for i in range(n+1):
            travel = i*delta*seg["direction"]
            c, s = math.cos(yaw+travel*k), math.sin(yaw+travel*k)
            x = x0 + ((s-math.sin(yaw))/k if k else travel*c)
            y = y0 + ((math.cos(yaw)-c)/k if k else travel*s)
            moving = (corners(x,y,body_l,body_w,c,s), corners(x+c*ox-s*oy,y+s*ox+c*oy,half_l,half_w,c,s))
            samples += 1
            for name, cx, cy, hx, hy, polygon in fixed:
                # If either AABB axis already clears the best value, even a hull
                # corner and the sweep allowance cannot produce a closer pair.
                cut = radius + max(0., raw_min, best + bound)
                if abs(x-cx) > hx+cut or abs(y-cy) > hy+cut:
                    continue
                gap = min(signed_gap(shape, polygon) for shape in moving)
                raw_min = min(raw_min, gap)
                if gap-bound < best:
                    best, obstacle, station = gap-bound, name, seg["s_m"]+i*delta
    return dict(route_id=route["id"], samples=samples, sampled_signed_gap_m=round(raw_min,6),
                continuous_gap_lower_bound_m=round(best,6) if best>=0 else None,
                limiting_obstacle=obstacle, limiting_station_m=round(station,6))


def build():
    feeder = read(original.GROUND)
    before, after = original.obstacles(feeder), study.candidate_obstacles(feeder)
    cases = {}
    for key, path, geometry, expected in (
        ("original", original.ROUTE, before, original.AUDIT),
        ("existing_refined", existing.CONTROL, before, existing.SURVEY),
        ("recess", study.ROUTE, after, study.SURVEY),
        ("recess_on_original_walls", study.ROUTE, before, None),
    ):
        result = measure(read(path), geometry, feeder)
        if expected:
            certified = read(expected)["continuous_fixed_gap_lower_bound_m"]
            require(result["continuous_gap_lower_bound_m"] >= original.MIN_GAP and
                    result["sampled_signed_gap_m"]+1e-6 >= certified,
                    f"Independent edge measurement disagrees for {key}")
        else:
            require(result["sampled_signed_gap_m"] < 0 and result["limiting_obstacle"] in study.WALLS,
                    "Unmodified wall should intersect the proposed route")
        cases[key] = result
    sources = (Path(__file__).resolve(), original.GROUND, original.ROUTE, existing.CONTROL, study.ROUTE,
               original.AUDIT, existing.SURVEY, study.SURVEY)
    return dict(schema="loadwise-west-apron-edges/1", sample_spacing_m=SPACING_M, cases=cases,
                sources_sha256_lf={p.relative_to(ROOT).as_posix():signature(p) for p in sources},
                scope="Independent planar arc integration and edge-distance computation using the same registered "
                      "rectangle obstacles, vehicle dimensions and path primitives as the route surveys. Negative "
                      "sampled clearance denotes overlap. This is a geometry cross-check.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    if args.write:
        REPORT.write_bytes(original.encode(report))
    else:
        require(read(REPORT) == report, "Stale West edge-distance report")
    for name, case in report["cases"].items():
        print(f"{name} | {case['sampled_signed_gap_m']:.6f} m signed sample | {case['samples']} poses")


if __name__ == "__main__":
    main()
