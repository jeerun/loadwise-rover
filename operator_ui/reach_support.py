"""Side elevations of F-RT during the browser handoff, using the donor body's SDF.

Include only the mass borne by the truck. Treat each pose as motionless on a
level floor. The handoff transfers support discretely in the source, so there
is no inference about how the two vehicles would share the load in contact.
"""
import math
import xml.etree.ElementTree as ET

from isaac_bridge.reach_delivery import require, sha, studio
from operator_ui.pallet_fit import ARCHIVE, PLAN, box
from scripts.check_reach_projection import bodies, world_point


def truck(unit):
    source = PLAN.parent/unit
    plan = studio.read(PLAN)
    trial = studio.read(source/"trial.json")
    world = source/"world.sdf"
    require(trial["slot"] == unit and trial["model_id"] == plan["model_id"] and
            trial["plan_sha256"] == sha(PLAN) and trial["world_sha256"] == sha(world),
            "Different donor model")
    sdf = ET.parse(world).find("world")
    masses = trial["mass_readback_kg"]
    order = {k: list(items) for k, items in masses.items()}
    inertia = [(order[group][i], kg, point) for group, i, kg, point in bodies(sdf, order, masses, plan)]
    model = sdf.find("./model[@name='rover']")
    parts = {c.get("name"): box(c) for c in model.findall("./link/collision")
             if c.find("geometry/box") is not None}
    rack = [box(c) for c in sdf.findall("./model[@name='pallet']/link/collision")]
    carton = box(sdf.find("./model[@name='selected_carton']/link/collision"))
    base = ET.parse(ARCHIVE/"world.sdf")
    deck = box(base.find(".//model[@name='freight']/link[@name='pallet']/collision[@name='top_board']"))
    # The rack pallet and carton have local Y along the forks in all four views.
    require(len(rack) == 4 and carton[:3] == [0]*3 and parts["mast_left"][5] == 1000*plan["mast_rails_length_m"]
            and parts["tine_left"][2:] == parts["tine_right"][2:], "Check elevation geometry")
    require(all(v[1] == 0 and v[4] == carton[4] for v in rack) and deck[:2] == [0, 0], "Off-axis load")
    ballast, rails = plan["counterweight_mass_kg"], 2*plan["mast_rail_mass_kg"]
    _, mass, offset = next(body for body in inertia if body[0] == "mast_assembly")
    require(rails+ballast == mass and all(
        abs(1000*mass*offset[i] - ballast*parts["counterweight"][i] - rails*parts["mast_left"][i]) < 1e-5
        for i in (0, 2)), "Mast mass accounting")
    return plan, inertia, dict(frame=parts, rack=rack, carton=carton, deck=deck, gross=plan["carton_mass_kg"]+plan["pallet_mass_kg"],
                                wheel=plan["wheel_radius_m"]*1000, ballast=ballast)


def station(frame, origin, heading):
    """Return the signed forward distance in the truck frame in millimetres."""
    dx, dy = frame[0]-origin[0], frame[1]-origin[1]
    return 1000*(dx*math.cos(heading)+dy*math.sin(heading))


def sample(frame, plan, inertia, geom, *, over_base):
    poses = frame["poses"]
    state = frame["cart"]
    heading, origin = state["vehicle_heading_rad"], poses["base"]
    require(math.dist(world_point(origin, (1, 0, 0)), (origin[0]+math.cos(heading),
            origin[1]+math.sin(heading), 0)) < 1e-8, "Incorrect truck orientation")
    package = poses["package"]
    cargo = station(package, origin, heading)
    stroke = 1000*poses["fork"][2]
    require(abs(stroke-1000*state["mast_m"]) < 1e-6 and
            math.dist(package[:3], state["cargo_center_xyz_m"]) < 1e-8 and
            abs(abs(math.sin(state["cargo_yaw_rad"]-heading))-1) < 1e-8,
            "Carton or fork frame changed")
    require(abs((package[0]-origin[0])*math.sin(heading)-(package[1]-origin[1])*math.cos(heading)) < 1e-8,
            "Carton is not centered")
    axles = {}
    for name, code in (("rear", "r"), ("front", "f")):
        a, b = [poses["wheel_"+code+side] for side in "lr"]
        u, v = station(a, origin, heading), station(b, origin, heading)
        require(abs(u-v) < 1e-6 and max(abs(p[2]*1000-geom["wheel"]) for p in (a, b)) < 1e-6,
                "Level axle required")
        axles[name] = round(u, 6)
    deck = geom["rack"][0]
    bottom = 1000*package[2]-geom["carton"][5]/2-deck[2]-deck[5]/2
    tine = geom["frame"]["tine_left"]
    fork_gap = bottom+deck[2]-deck[5]/2-(stroke+tine[2]+tine[5]/2)
    active = state["on_forks"]
    require((frame["owner"] == "F-RT" if active else frame["owner"] == "PT1")
            and active == (not frame["seated"])
            and (abs(fork_gap) < 1e-6 if active else fork_gap > 0), "Wrong fork support")
    base_z = None
    if over_base:
        base_z = 1000*frame["board"][2]
        clearance = bottom-base_z-geom["deck"][2]-geom["deck"][5]/2
        require(math.dist(package[:2], frame["board"][:2]) < 1e-8
                and abs(abs(math.sin(frame["board_yaw"]-heading))-1) < 1e-8
                and (clearance > 0 if active else abs(clearance) < 1e-6), "Wrong PT1 deck support")
    # Package is the carton frame. The rack-pallet origin is at its runner feet.
    assembly = {**poses, "parcel": package, "load": [*package[:2], bottom/1000, *package[3:]]}
    points = [(kg, world_point(assembly[name], offset)) for name, kg, offset in inertia
              if active or name not in {"parcel", "load"}]
    total = math.fsum(m for m, _ in points)
    load = plan["carton_mass_kg"]+plan["pallet_mass_kg"] if active else 0
    require(len(points) == (13 if active else 11) and total == plan["truck_mass_kg"]+load, "Wrong truck mass")
    mx = math.fsum(m*station(p, origin, heading) for m, p in points)
    mz = math.fsum(m*p[2]*1000 for m, p in points)

    def projection(removed):
        x, _, z = geom["frame"]["counterweight"][:3]
        mass = total-removed
        cg = [(mx-x*removed)/mass, (mz-z*removed)/mass]
        require(all(math.isfinite(p) for p in cg) and axles["front"] > axles["rear"], "Invalid projection")
        return dict(kg=mass, x=round(cg[0], 6), z=round(cg[1], 6), gap=round(axles["front"]-cg[0], 6))
    return dict(time=round(frame["clock"], 8), stroke=round(stroke, 6), cargo=round(cargo, 6),
                bottom=round(bottom, 6), fork_gap=round(fork_gap, 6),
                deck_z=round(base_z, 6) if over_base else None, **axles, load=load,
                model=projection(0), excluded=projection(geom["ballast"]))


def support_report(track, ticket, estimate):
    unit = ticket["unit_id"]
    require(track["id"] == unit == estimate["id"], "Different delivery")
    plan, inertia, geom = truck(unit)
    frames = track["frames"]

    def event(i):
        clock = ticket["events"][i]["time_s"]
        return next(n for n, f in enumerate(frames) if f["clock"] >= clock)

    high = next(n for n, f in enumerate(frames) if f["phase"] == "extract")
    low, seat = event(2), event(3)
    indices = [high, low, seat-1, seat]
    require([frames[n]["phase"] for n in indices] == ["extract", "cross", "seat", "release"] and
            event(1) < high < low < seat-1, "Check handling sequence")
    cases = [dict(index=n, **sample(frames[n], plan, inertia, geom, over_base=n >= seat-1)) for n in indices]
    for case, key in zip(cases[:2], ("cg_pickup_mm", "cg_travel_mm"), strict=True):
        require(abs(case["model"]["z"]-estimate[key]) < 1e-5 and
                abs(case["model"]["gap"]-estimate["static_margin_mm"]) < 1e-5 and
                abs(case["excluded"]["gap"]-estimate["without_ballast_mm"]) < 1e-5,
                "Different longitudinal model")
    require(all(r["load"] == ticket["rack_kg"] and r["model"]["gap"] > 0 > r["excluded"]["gap"]
                for r in cases[:3]) and cases[3]["load"] == 0 and cases[3]["model"]["gap"] > 0,
            "Different load transfer")
    return dict(geometry=geom, cases=cases)


def elevation(geom, row, excluded=False):
    """Truck-local forward is to the left. Use one scale and floor for every pose."""
    point = row["excluded" if excluded else "model"]
    color = "#ff9379" if point["gap"] < 0 else "#82f0d7"
    forward, rear = row["front"], row["rear"]
    dark, silver, amber = "#0e1a22", "#cad9de", "#ffbd77"
    pieces = []
    add = pieces.append

    def x(mm):
        return round(255-.125*mm, 5)

    def y(mm):
        return round(438-.125*mm, 5)

    def label(u, v, text, fill, size=15, align="start", weight=500):
        add(f'<text x="{u}" y="{v}" fill="{fill}" font-size="{size}" text-anchor="{align}" '
            f'font-weight="{weight}">{text}</text>')

    def path(d, stroke, width=1, extra=""):
        add(f'<path d="{d}" stroke="{stroke}" fill="none" stroke-width="{width}" {extra}/>')

    def rect(part, fill, dx=0, dz=0, sideways=False, **attributes):
        a, b, z, w, h, t = part
        cx, size = (b, h) if sideways else (a, w)
        attrs = " ".join(f'{k}="{v}"' for k, v in attributes.items())
        add(f'<rect x="{x(cx+dx+size/2)}" y="{y(z+dz+t/2)}" width="{.125*size:g}" '
            f'height="{.125*t:g}" fill="{fill}" {attrs}/>')

    add('<g font-family="Segoe UI,Arial,sans-serif">')
    add('<rect width="416" height="502" fill="#09141d" rx="7"/>')
    for metre in range(4):
        v = y(1000*metre)
        path(f"M48 {v}H401", "#243744" if metre else "#60727e")
        label(40, v+6, f"{metre} m", "#9bb1be", 15, "end")
    for tick in range(1, 34):
        if tick % 10:
            path(f"M48 {y(100*tick)}h{8 if tick%5 else 17}", "#385161")

    parts = geom["frame"]
    mast = parts["mast_left"]
    rect(parts["deck"], "#344b55", rx=2, stroke="#aabdc3")
    rect(parts["counterweight"], amber if not excluded else "none", rx=3, stroke=amber)
    rect(mast, "#9dafb6", stroke="#deebef")
    path(f"M{x(mast[0])} {y(mast[2]+mast[5]/2)}v{mast[5]*.125}", "#485e70", 1.6)
    for name in ("carriage", "tine_left"):
        rect(parts[name], silver, dz=row["stroke"], stroke="#637584")
    for pos in (forward, rear):
        u, v = x(pos), y(geom["wheel"])
        add(f'<circle cx="{u}" cy="{v}" r="{geom["wheel"]*.125}" fill="#101a1e" stroke="#92a5ae"/>')
        add(f'<circle cx="{u}" cy="{v}" r="{geom["wheel"]*.067}" fill="#667b89"/>')
        add(f'<circle cx="{u}" cy="{v}" r="{geom["wheel"]*.027}" fill="{dark}"/>')

    if row["deck_z"] is not None:
        rect(geom["deck"], "#87d0d4", row["cargo"], row["deck_z"], True)
        path(f'M{x(row["cargo"])} {y(row["deck_z"]+geom["deck"][2])}l-17 14H67', "#a7e9f1")
        label(66, 431, "PT1 deck", "#b2e3e7")
    for part in geom["rack"][:2]:
        rect(part, "#ba8156", row["cargo"], row["bottom"], True, stroke="#dfb67c")
    z = row["bottom"]+geom["rack"][0][2]+geom["rack"][0][5]/2+geom["carton"][5]/2
    rect(geom["carton"], "#ddb077", row["cargo"], z, True, stroke="#ffe1b4", rx=1)
    cx, cy = x(row["cargo"]), y(z)
    label(cx, cy-3, "ON F-RT" if row["load"] else "ON PT1", "#402b18", 14, "middle", 700)
    label(cx, cy+18, f'{geom["gross"]} kg', "#201a17", 17, "middle", 700)
    path(f"M{x(mast[0])} 75h43l18-17h14", "#81a1b4")
    label(294, 54, "Fixed rails", silver, 16)
    label(294, 76, f"{mast[5]/1000:g} m", "#ecf4f5", 18, weight=650)
    path(f"M{x(parts['counterweight'][0])} {y(parts['counterweight'][2])}L318 408H401", amber)
    label(320, 427, "Excluded" if excluded else f'{geom["ballast"]} kg rear', amber, 15, weight=600)
    u, v = x(point["x"]), y(point["z"])
    path(f"M{u} {v}V439", color, 1.7, 'stroke-dasharray="4 3"')
    path(f"M{u} {v}H301", color, 1.1)
    label(307, v-4, "CG height", silver)
    label(307, v+18, f'{point["z"]/1000:.3f} m', color, 19, weight=700)
    add(f'<circle data-cg="" cx="{u}" cy="{v}" r="7.3" fill="{dark}" stroke="{color}" stroke-width="2.4"/>')
    add(f'<circle cx="{u}" cy="{v}" r="2.5" fill="{color}"/>')
    path(f"M{x(forward)} 441H{x(rear)}", "#538881", 5)
    path(f"M{x(forward)} 434V459H178", silver)
    path(f"M{x(rear)} 434V459H327", silver)
    label(170, 465, "Front axle", "#ccdae1", 16, "end")
    label(333, 465, "Rear", "#ccdae1", 16)
    add(f'<circle data-foot="" cx="{u}" cy="440" r="5" fill="{color}" stroke="#0c1519"/>')
    path(f"M{u} 446V472", color)
    label(u, 492, "CG projection", color, 16, "middle", 650)
    add("</g>")
    return "".join(pieces)
