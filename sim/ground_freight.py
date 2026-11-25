"""Register a ground pallet run against the square factory and archived Shipping F solids."""
import argparse
import copy
import json
import math
from xml.etree import ElementTree as ET

from sim.square_rail import ROOT, SITE, FLEET, read, require, signature

SURVEY = ROOT / "sim/ground_freight.json"
DOOR = ROOT / "results/endurance-v2/shipping-door/nominal/world.sdf"
WEST = ROOT / "results/endurance-v2/freight-berth/native/world.sdf"
OUT = ROOT / "results/endurance-v2/ground-freight/survey.json"


def segment_length(seg):
    if seg["kind"] == "line":
        return math.dist(seg["start_xy_m"], seg["end_xy_m"])
    require(seg["kind"] == "arc" and seg["radius_m"] > 0 and seg["sweep_rad"] != 0, "Invalid bend")
    return seg["radius_m"] * abs(seg["sweep_rad"])


def segment_pose(seg, distance):
    if seg["kind"] == "line":
        x, y = seg["start_xy_m"]
        u, v = seg["end_xy_m"]
        heading = math.atan2(v-y, u-x)
        return x + distance*math.cos(heading), y + distance*math.sin(heading), heading
    x, y = seg["center_xy_m"]
    r = seg["radius_m"]
    direction = math.copysign(1, seg["sweep_rad"])
    b = seg["start_bearing_rad"] + direction*distance/r
    yaw = b + direction*math.pi/2
    return x + r*math.cos(b), y + r*math.sin(b), math.atan2(math.sin(yaw), math.cos(yaw))


def pose_at(site, s_m):
    """Return (x, y, yaw) on the centre path; outward rounding at either end clamps."""
    s = max(0., s_m)
    for seg in site["segments"]:
        length = segment_length(seg)
        if s <= length:
            return segment_pose(seg, s)
        s -= length
    return segment_pose(seg, length)


def rectangle(x, y, length, width, yaw=0.):
    require(length > 0 and width > 0, "Invalid rectangle")
    return (x, y, length/2, width/2, math.cos(yaw), math.sin(yaw))


def margin(a, b):
    """Separating-axis lower bound on rectangle distance. Negative means intersection."""
    dx, dy = b[0]-a[0], b[1]-a[1]
    projections = []
    for u, v in ((a[4],a[5]),(-a[5],a[4]),(b[4],b[5]),(-b[5],b[4])):
        def support(box):
            return box[2]*abs(u*box[4]+v*box[5]) + box[3]*abs(v*box[4]-u*box[5])
        projections.append(abs(dx*u+dy*v)-support(a)-support(b))
    return max(projections)


def xyz(node):
    pose = list(map(float, node.findtext("pose", "0 0 0 0 0 0").split()))
    require(all(abs(a) < 1e-10 for a in pose[3:]), "Expected an axis-aligned source box")
    return pose[:3]


def box_geometry(model, link, collision):
    p, q, r = map(xyz, (model,link,collision))
    return [a+b+c for a,b,c in zip(p,q,r)], list(map(float, collision.findtext("geometry/box/size").split()))


def static_solids(inventory, top):
    world = ET.parse(DOOR).find("world")
    boxes = {}
    for model in world.findall("model"):
        name = model.get("name")
        if not name.startswith(("e_","f_")) and name != "gate":
            continue
        for link in model.findall("link"):
            if name == "gate" and link.get("name") != "frame":
                continue   # Door clearance is checked separately in its fully open state.
            for col in link.findall("collision"):
                (x,y,z), (l,w,h) = box_geometry(model,link,col)
                if z-h/2 < top and z+h/2 > 0:
                    boxes[f"{name}/{link.get('name')}/{col.get('name')}"] = rectangle(x,y,l,w)
    for item in inventory["equipment"]:
        if item["department"] in ("E","F") and item["state"] != "Recorded crossing":
            boxes[item["id"]] = rectangle(*item["xy_m"], *item["envelope_m"][:2], math.radians(item["yaw_deg"]))
    return boxes


def roads(site):
    nodes = {n["id"]: n["xy_m"] for n in site["nodes"]}
    for edge in site["edges"]:
        (x,y),(u,v) = nodes[edge["a"]],nodes[edge["b"]]
        yield edge["id"], rectangle((x+u)/2,(y+v)/2,math.hypot(u-x,v-y),edge["width_m"],math.atan2(v-y,u-x))


def original_berth_overlap(lanes):
    """Lift deck footprint on the old trial's ground datum, projected at three heights."""
    world = ET.parse(WEST).find("world")
    model = world.find("model[@name='lift']")
    link = model.find("link[@name='deck']")
    (x,y,_), (length,width,_) = box_geometry(model,link,link.find("collision"))
    deck = rectangle(x,y,length,width)
    apron = world.find("model[@name='south_apron']")
    link = apron.find("link")
    (u,v,_), (l,w,_) = box_geometry(apron,link,link.find("collision"))
    roadway = lanes["lo_c_a"]
    return {"road":"lo_c_a","old_deck_xy_m":[x,y],"old_deck_size_xy_m":[length,width],
            "old_deck_plan_overlap_m":round(-margin(deck,roadway),5),
            "apron_intersects_road_in_plan":margin(rectangle(u,v,l,w),roadway) < 0,
            "scope":"The former platform projected into the lower court road. Its approach apron was flush with that road. The independent West experiment kept other traffic out; it did not validate feeding through a live lane."}


def analyse(spec, site, inventory):
    car, load, shared = (spec[k] for k in ("vehicle","load","shared"))
    segs = spec["segments"]
    lengths = [segment_length(seg) for seg in segs]
    total = sum(lengths)
    radii = [s["radius_m"] for s in segs if s["kind"]=="arc"]
    require(min(radii)>=car["guide_radius_m"] and len(radii)==4, "Guide radius")
    for prev, current in zip(segs,segs[1:]):
        end = segment_pose(prev, segment_length(prev))
        start = segment_pose(current, 0.)
        require(math.dist(end[:2],start[:2]) < 1e-8 and abs(math.remainder(end[2]-start[2],math.tau))<1e-8, "Non-tangent path join")
    require(abs(total-spec["stations"][1]["s_m"])<1e-8 and shared["s_m"][0]==0
            and abs(total-shared["s_m"][1])<1e-8, "Path and reservation stationing")
    for station in spec["stations"]:
        x,y,yaw = pose_at(spec,station["s_m"])
        require(math.dist((x,y),station["xy_m"]) < 1e-8 and abs(yaw) < 1e-8, "Berth pose")
    fork = car["fork"]
    pw = load["runner_center_y_m"][2] - load["runner_width_m"]
    require(len(fork["center_y_m"])==2 and fork["center_y_m"][0]<0<fork["center_y_m"][1], "Two fork channels")
    lateral = min(pw/2-fork["width_m"]/2-abs((load["runner_center_y_m"][i]+load["runner_center_y_m"][i+1])/2-y)
                  for i,y in enumerate(fork["center_y_m"]))
    vertical = load["entry_top_m"] - fork["lowered_top_m"]
    lx, ly = load["offset_xy_m"]
    length,width,h = load["size_m"]
    require(load["mass_kg"]==120 and abs(ly)<1e-8 and abs(fork["heel_x_m"]-(lx-length/2))<1e-8
            and fork["length_m"]>=length and fork["thickness_m"]<=fork["lowered_top_m"]
            and min(lateral,vertical)>0 and abs(fork["raised_top_m"]-load["entry_top_m"]-load["transport_bottom_m"])<1e-8,
            "Unauthorised load or incompatible fork engagement")
    # One central enclosing rectangle covers the car, both tines and the offset load.
    half_length = max(car["length_m"]/2,abs(lx)+length/2,abs(fork["heel_x_m"]),abs(fork["heel_x_m"]+fork["length_m"]))
    half_width = max(car["width_m"]/2,width/2)
    top = max(car["top_m"],h+load["transport_bottom_m"])
    fixed = static_solids(inventory,top)
    lanes = dict(roads(site))
    marked = spec["pockets"]["size_xy_m"]
    require(spec["pockets"]["fixed_installations"] == [] and marked[0]>2*half_length and marked[1]>2*half_width,
            "Unprotected pocket or permanent obstacle")
    berths = {}
    for station in spec["stations"]:
        bay = rectangle(*station["xy_m"], *marked)
        gap,edge = min((margin(bay,road),key) for key,road in lanes.items())
        obstacle,which = min((margin(bay,rect),key) for key,rect in fixed.items())
        require(gap>=spec["sweep"]["minimum_pocket_road_gap_m"] and obstacle>0, f"Parking pocket conflicts with {edge}/{which}")
        berths[station["id"]]={"closest_road":edge,"paint_to_road_m":round(gap,6),
                               "closest_fixed":which,"paint_to_fixed_lower_bound_m":round(obstacle,6)}
    door = next(item for item in site["portals"] if item["id"] == shared["portal_id"])
    x,y,yaw = pose_at(spec, shared["portal_s_m"])
    require(door["axis"]=="x" and math.dist((x,y),door["xy_m"])<1e-7 and abs(x-shared["portal_x_m"])<1e-7 and abs(yaw)<1e-7,"Door stationing")
    gate_side = door["width_m"]/2-half_width
    gate_top = door["height_m"]-top
    hold_x,hold_y,hold_yaw = pose_at(spec,shared["stop_s_m"])
    leading = x-hold_x-half_length
    require(min(gate_side,gate_top,leading)>0 and abs(hold_x-shared["stop_x_m"])<1e-7
            and abs(hold_y-y)<1e-7 and abs(hold_yaw)<1e-7,"Aperture or hold line")
    n = math.ceil(total/spec["sweep"]["max_station_step_m"])
    ds = total/n
    # Maximum boundary displacement to nearest station: |translation| + r*|rotation|.
    bound = ds/2*(1.+math.hypot(half_length,half_width)/min(radii))
    closest = (math.inf,None,0.)
    shared_roads = {}
    for i in range(n+1):
        s = i*ds
        x,y,yaw = pose_at(spec,s)
        foot = rectangle(x,y,2*half_length,2*half_width,yaw)
        gap,key = min((margin(foot,f),k) for k,f in fixed.items())
        closest = min(closest,(gap,key,s))
        for name, road in lanes.items():
            if margin(foot,road)<=bound:
                window=shared_roads.setdefault(name,[s,s])
                window[1]=s
    certified = closest[0]-bound
    require(certified>=spec["sweep"]["minimum_fixed_gap_m"], f"Swept body approaches {closest[1]} to {certified:.4f} m")
    require(set(shared_roads)=={"outbound_west","outbound_approach","outbound_court","ef_gate","shipping_east"}, "Unregistered shared-road conflict")
    return {"schema":"loadwise-ground-freight-survey/1","id":spec["id"],"path_length_m":round(total,8),
            "source_sha256_lf":{p.relative_to(ROOT).as_posix():signature(p) for p in (SURVEY,SITE,FLEET,DOOR,WEST)},
            "loaded_envelope_m":[2*half_length,2*half_width,top],"pallet_mass_kg":load["mass_kg"],
            "minimum_fork_side_margin_m":round(lateral,6),"lowered_fork_top_margin_m":round(vertical,6),
            "minimum_turn_radius_m":min(radii),"pockets":berths,"static_envelopes":len(fixed),
            "sampled_poses":n+1,"sample_spacing_m":round(ds,8),"between_sample_displacement_bound_m":round(bound,8),
            "nearest_fixed_solid":closest[1],"nearest_station_m":round(closest[2],5),
            "minimum_continuous_fixed_clearance_lower_bound_m":round(certified,6),
            "shared_lane_s_intervals_conservative_m":{k:[round(max(0,v[0]-ds/2),5),round(min(total,v[1]+ds/2),5)]
                                                        for k,v in sorted(shared_roads.items())},
            "gate_half_side_clearance_m":round(gate_side,5),"gate_headroom_m":round(gate_top,5),
            "front_to_gate_at_hold_m":round(leading,5),"historic_west":original_berth_overlap(lanes),
            "scope":"The bounded planar sweep encloses the low-lift carrier and offset 120 kg pallet. It checks the registered E/F fixture solids and parked inventory with the independently operated gate fully open. Other traffic must honour the whole-route reservation. Paint has no height. Traction, fork pickup, pallet slip, sensor latency and interactions with unscheduled traffic require separate validation."}


def negative(spec,site,inventory):
    mutations=[("pallet overwidth",("load","size_m"),[.8,3.,.66]),
               ("fixed platform",("pockets","fixed_installations"),["hoist"]),
               ("fork too high",("vehicle","fork","lowered_top_m"),.115),
               ("door stop after plane",("shared","stop_s_m"),spec["shared"]["portal_s_m"]+.1)]
    for name,path,val in mutations:
        copy_spec=copy.deepcopy(spec)
        branch=copy_spec
        for key in path[:-1]:
            branch=branch[key]
        branch[path[-1]]=val
        try:
            analyse(copy_spec,site,inventory)
        except ValueError:
            continue
        raise ValueError("Accepted unsafe change: "+name)
    occupied=copy.deepcopy(inventory)
    occupied["equipment"].append({"id":"blocked_fixture","department":"E","state":"Parked",
        "xy_m":[36.,1.5],"envelope_m":[1.,1.,1.],"yaw_deg":0})
    try:
        analyse(spec,site,occupied)
    except ValueError:
        return
    raise ValueError("Accepted parked obstacle inside the swept path")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument("--write",action="store_true")
    mode.add_argument("--check",action="store_true")
    cli.add_argument("--negative",action="store_true")
    args=cli.parse_args()
    s,site,inventory=map(read,(SURVEY,SITE,FLEET))
    result=analyse(s,site,inventory)
    if args.negative:
        negative(s,site,inventory)
    if args.write:
        OUT.parent.mkdir(parents=True,exist_ok=True)
        OUT.write_bytes((json.dumps(result,indent=2)+"\n").encode())
    if args.check:
        require(read(OUT)==result,"Stored floor survey differs")
    print(json.dumps(result,indent=2))
