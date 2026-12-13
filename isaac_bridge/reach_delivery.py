"""Verify a browser rack-to-West delivery. The source is kinematic, even in RTX."""
from collections import Counter
from itertools import groupby
import math

from isaac_bridge.capture_reach_handoff import ROOT, load, sha, studio
from isaac_bridge.check_reach_handoff import RECEIPT, require

EXPORT = ROOT / "isaac_bridge/export_reach_delivery.cjs"
ROUTE = ROOT / "sim/shipping_west_route.json"
GEOMETRY = ROOT / "sim/ground_freight.json"
SUPPORTS = {"pt": 160, "forkPT": 22, "freightBoard": 4, **{f"strut{i}": 1 for i in range(4)}}
SHOTS = 2107
OVERLAP = range(458, 1238)
GATE = 1318
NEW = [i for i in range(SHOTS) if i not in OVERLAP]


def planar(x, y, z, angle):
    c, s = math.cos(angle), math.sin(angle)
    return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, x, y, z, 1]


def route_pose(route, station):
    """Integrate distance on the surveyed arcs. The last metres include reversals."""
    segment = next((leg for leg in route["segments"] if station < leg["s_m"]+leg["length_m"]),
                   route["segments"][-1])
    x, y, angle = segment["start_pose"]
    travel = (station-segment["s_m"])*segment["direction"]
    k = segment["curvature_per_m"]
    if not k:
        return x+math.cos(angle)*travel, y+math.sin(angle)*travel, angle
    end = angle+k*travel
    return x+(math.sin(end)-math.sin(angle))/k, y-(math.cos(end)-math.cos(angle))/k, end


def carrier(frame, ticket, spec):
    f, a = frame["feeder"], frame["anchors"]
    x, y, z, angle = f["x_m"], f["y_m"], f["fork_top_m"], f["yaw_rad"]
    require(set(a) == set(SUPPORTS) and math.dist(a["pt"], planar(x, y, 0, angle)) < 1e-8
            and math.dist(a["forkPT"], planar(x, y, z, angle)) < 1e-8
            and math.dist(a["freightBoard"], planar(*frame["board"], frame["board_yaw"])) < 1e-8,
            "PT1, fork or transport pallet drift")
    c, s = math.cos(angle), math.sin(angle)
    # Check the actual endpoints and scale of each changing roller arm,
    # including at the lowest fork setting. Matrices are Three.js column-major.
    # Geometry only. The shipping ticket owns the mass of this stack.
    fork, base = spec["vehicle"]["fork"], spec["load"]
    require(fork["lowered_top_m"]-1e-9 <= z <= fork["raised_top_m"]+1e-9, "Outside PT1 travel")
    across = [y0+sign*(fork["width_m"]/2-.018) for y0 in fork["center_y_m"] for sign in (-1, 1)]
    for i, v in enumerate(across):
        m = a[f"strut{i}"]
        u, h = fork["heel_x_m"]+fork["length_m"]*.777, .0325
        dz = z-.021-h
        length = math.hypot(dz, .04)
        near = [m[j+12]-.5*m[j+8] for j in range(3)]
        far = [m[j+12]+.5*m[j+8] for j in range(3)]
        require(len(m) == 16 and all(math.isfinite(k) for k in m) and
                math.dist(near, [x+u*c-v*s, y+u*s+v*c, h]) < 1e-8 and
                math.dist(far, [x+(u+.04)*c-v*s, y+(u+.04)*s+v*c, z-.021]) < 1e-8 and
                math.dist(m[:8], [dz*c/length, dz*s/length, -.04/length, 0, -s, c, 0, 0]) < 1e-8
                and m[11] == 0 and m[15] == 1,
                f"Unseated PT1 arm {i}")
    u, v = base["offset_xy_m"]
    board = [x+u*c-v*s, y+u*s+v*c, max(0, z-base["entry_top_m"])]
    if frame["owner"] == "West receiving":
        board = ticket["board_xyz_m"]
    require(math.dist(board, frame["board"]) < 1e-8 and abs(math.cos(frame["board_yaw"]-angle+math.pi/2)-1) < 1e-8,
            "Board left its supports")
    if frame["seated"]:
        q = frame["cart"]
        center = ticket["cart"]["cargo_center_xyz_m"][2]
        require(math.dist(q["cargo_center_xyz_m"], [*board[:2], board[2]+center]) < 1e-8
                and abs(math.cos(q["cargo_yaw_rad"]-angle-math.pi/2)-1) < 1e-8, "Cargo left its board")


def check(track, master):
    """Prove the original optical take can occupy frames 458 to 1237 without retiming."""
    ticket, route, spec = studio.read(RECEIPT), studio.read(ROUTE), studio.read(GEOMETRY)
    frames = track["frames"]
    require(track["schema"] == "loadwise-reach-delivery/1" and track["exporter"] == sha(EXPORT)
            and track["scene"] == master["scene"] and track["ticket"] == sha(RECEIPT)
            and (track["offset"], track["gate"], track["fps"], track["speed"]) == (OVERLAP.start, GATE, 30, 4)
            and len(frames) == SHOTS and track["id"] == master["item"] == ticket["unit_id"]
            and ticket["route_id"] == route["id"], "Stale release, export or browser clock")
    gate, end = ticket["ready_s"], ticket["delivery_s"]
    _, pick, low, seat, clear, _, _, arrived, landed, _ = [e["time_s"] for e in ticket["events"]]
    travel = route["length_m"]
    previous = 0.
    names = set(master["frames"][0]["poses"])
    for n, frame in enumerate(frames):
        t, cart, feed = frame["clock"], frame["cart"], frame["feeder"]
        clock = gate if n == GATE else min(end, max(0., 61+(n-OVERLAP.start)*4/30))
        owner = "West receiving" if t >= landed else "PT1" if t >= seat else "F-RT" if t >= pick else ticket["unit_id"]
        require(abs(t-clock) < 1e-8 and frame["owner"] == owner and frame["released"] == (n > GATE)
                and frame["clear"] == (t >= clear) and frame["seated"] == (t >= seat)
                and cart["on_forks"] == (pick <= t < seat)
                and feed["carrying_id"] == (ticket["unit_id"] if owner == "PT1" else None),
                f"Custody, release or time at {n}")
        if n == GATE:
            require(frame["phase"] == "check" and feed["speed_m_s"] == 0 and frame["clear"], "Missing release hold")
        if n in OVERLAP:
            ref = master["frames"][n-OVERLAP.start]
            require(all(frame[k] == ref[k] for k in ("phase", "owner", "seated", "clear", "feeder", "board"))
                    and all(math.dist(p, frame["poses"][k]) < 1e-8 for k, p in ref["poses"].items()),
                    f"Existing exposure no longer fits at {n}")
        p = frame["poses"]
        require(set(p) == names and all(len(q) == 7 and all(map(math.isfinite, q)) and
                abs(math.hypot(*q[3:])-1) < 1e-8 for q in p.values())
                and math.dist(cart["cargo_center_xyz_m"], p["package"][:3]) < 1e-8
                and math.dist(cart["vehicle_xy_m"], p["base"][:2]) < 1e-8
                and abs(p["fork"][2]-cart["mast_m"]) < 1e-8, f"F-RT or carton pose at {n}")
        if low <= t:
            require(cart["mast_m"] <= ticket["travel_mast_m"]+1e-8, "F-RT rose after lowering")
        s = feed["station_m"]
        require(previous <= s <= travel and (t > gate or s == 0)
                and (t < arrived or s == travel), f"Route station at {n}")
        previous = s
        if gate <= t <= arrived:
            x, y, angle = route_pose(route, s)
            require(math.dist(planar(x, y, 0, angle), frame["anchors"]["pt"]) < 1e-7, f"Departed route at {n}")
        carrier(frame, ticket, spec)
    require(frames[-1]["phase"] == "delivered" and frames[-1]["feeder"] == ticket["feeder"] and
            frames[-1]["board"] == ticket["board_xyz_m"], "PT1 is still at the pallet")
    return dict(chains=[[k, len(list(g))] for k, g in groupby(frames, key=lambda f: f["owner"])],
                ready_s=gate, delivery_s=end, route_m=travel, reused=len(OVERLAP), exposures=len(frames))


def rebind(model, track):
    """Move the carrier out of the hall batch. Recover the exact old world matrices first."""
    import numpy as np

    groups = track["bindings"]
    require(Counter(g[1] for g in groups) == SUPPORTS and len(set(i for i, _, _ in groups)) == len(groups),
            "Duplicated or missing optical instance")
    origin = track["frames"][OVERLAP.start]["anchors"]
    for i, name, local in groups:
        require(0 <= i < len(model["instances"]), "Missing source mesh")
        item = model["instances"][i]
        # Three.js stores columns first and USD multiplies row vectors.
        expected = np.asarray(local).reshape(4, 4) @ np.asarray(origin[name]).reshape(4, 4)
        require(item[0] == "hall" and np.max(np.abs(np.asarray(item[3])-expected.ravel())) < 1e-8,
                f"Mesh {i} moved while changing frames")
        item[0], item[3] = "reach/"+name, local
    return list(model["links"])+list(origin)


def resolve(bundle, take, journey):
    model, master = load(bundle, take)
    track = studio.read(journey)
    require(track["master"] == sha(take/"track.json.gz"), "Different reference take")
    summary = check(track, master)
    return model, track, summary, rebind(model, track)
