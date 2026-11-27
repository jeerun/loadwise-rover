"""Register the loaded PT1 route from Shipping F repacking to the existing West feeder pose."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from sim.ground_freight import (DOOR, WEST, box_geometry, margin, rectangle, static_solids)
from sim.square_layout import surveyed_solids
from sim.square_rail import ROOT, FLEET, SITE, read, require, signature

ROUTE = ROOT / "sim/shipping_west_route.json"
AUDIT = ROOT / "results/endurance-v2/shipping-west-route/survey.json"
GROUND = ROOT / "sim/ground_freight.json"
RAIL = ROOT / "sim/square_rail.json"
CURVE = ROOT / "sim/square_rail_curve.json"
SHIPPING = ROOT / "sim/shipping_f.json"
MATRIX = ROOT / "results/endurance-v2/shipping-pallet-matrix/plan.json"
STOCK = ROOT / "results/endurance-review/factory-square/shipping-stock-optics/camera.json"
BERTH = ROOT / "results/endurance-v2/freight-berth/native/trial.json"
TRUCK = MATRIX.parent / "F-N1-L1-B3/world.sdf"
SOURCES = (GROUND, RAIL, CURVE, SITE, FLEET, SHIPPING, MATRIX, STOCK, BERTH, TRUCK, DOOR, WEST,
           Path(__file__).resolve(), ROOT / "sim/square_layout.py", ROOT / "sim/square_rail.py",
           ROOT / "sim/ground_freight.py")
STEP = 0.0125
MIN_GAP = 0.10


def step(pose, signed_distance, curvature):
    x, y, a = pose
    if not curvature:
        return [x+signed_distance*math.cos(a), y+signed_distance*math.sin(a), a]
    b = a+curvature*signed_distance
    return [x+(math.sin(b)-math.sin(a))/curvature, y+(math.cos(a)-math.cos(b))/curvature, b]


def freight_hulls(feeder, pose):
    x, y, yaw = pose
    car, load = feeder["vehicle"], feeder["load"]
    dx, dy = load["offset_xy_m"]
    c, s = math.cos(yaw), math.sin(yaw)
    return (rectangle(x, y, car["length_m"], car["width_m"], yaw),
            rectangle(x+c*dx-s*dy, y+s*dx+c*dy, *load["size_m"][:2], yaw))


def dock_registration(plan, stock, feeder):
    center = next(s["center_xyz_m"] for s in stock["slots"] if s["id"] == "F-N1-L1-B3")
    stand = [center[0], plan["receiver_y_m"], plan["support_top_m"]]
    # An adjacent marked floor handoff. The receiver remains raised and F-RT keeps
    # both forks on its own side. Repacking to a through-pocket pallet is external.
    origin = [stand[0]+1.70, stand[1]-2.12, 0.0]
    west = read(BERTH)["initial_xyz_m"]
    lift = ET.parse(WEST).find(".//model[@name='lift']")
    deck = lift.find("link[@name='deck']")
    plate, size = box_geometry(lift,deck,deck.find("collision"))
    require(math.dist(west[:2],plate[:2]) < 1e-8, "West fixture registration")
    home = [west[0],west[1]-size[1]/2-feeder["vehicle"]["length_m"]/2-.30,math.pi/2]
    ox,oy = feeder["load"]["offset_xy_m"]
    return {"stand_id":"F-STAND-1","stand_surface_xyz_m":stand,
            "floor_pallet_xyz_m":[origin[0]+ox,origin[1]+oy,0.0],
            "interface":"west-through-pockets","type":"declared_repack",
            "scope":"An externally confirmed repack transfers the carton from its shelf pallet to the freight handling unit at the marked floor datum. The table stand has no modeled onboard repacker."},origin,home


def build():
    feeder,plan,stock=map(read,(GROUND,MATRIX,STOCK))
    dock,origin,west=dock_registration(plan,stock,feeder)
    radius=feeder["vehicle"]["guide_radius_m"]
    k=1/radius
    # Construct the parking turn outward from its exact previously registered
    # end pose. Short rolling shunts keep the pallet inside the confined apron.
    parking=[]
    pose=west
    solids=obstacles(feeder)
    local=[box for box in solids.values() if box[0]-box[2] < west[0]+3. and
           box[0]+box[2] > west[0]-3. and box[1]-box[3] < west[1]+3. and box[1]+box[3] > west[1]-3.]
    gear=1
    # Advance each shunt as far as the apron allows before reversing to continue
    # yawing into alignment. The stopping allowance exceeds the sweep error.
    while pose[2] < math.pi-1e-10:
        length=0.
        remaining=(math.pi-pose[2])*radius
        while length<remaining:
            trial=min(remaining,length+.005)
            hulls=freight_hulls(feeder,step(pose,gear*trial,gear*k))
            if min(margin(b,h) for b in local for h in hulls)<MIN_GAP+.012:
                break
            length=trial
        require(length>.002 and len(parking)<100,"West apron cannot turn the loaded PT1")
        parking.append((gear*length,gear*k))
        pose=step(pose,gear*length,gear*k)
        gear=-gear
    court_x,court_y,_=pose
    checkpoints=[]
    segments=[]
    current=origin
    total=0.
    def mark(name):
        checkpoints.append(dict(id=name,s_m=round(total,10)))
    def add(distance,curvature=0.):
        nonlocal current,total
        end=step(current,distance,curvature)
        segments.append(dict(s_m=round(total,10),length_m=round(abs(distance),10),
                             start_pose=current,end_pose=end,direction=1 if distance>0 else -1,
                             curvature_per_m=curvature))
        total+=abs(distance)
        current=end
    mark("shipping_repack")
    # East service door avoids the narrow E-court aperture and the E/F gate.
    portal=next(p for p in read(SITE)["portals"] if p["id"]=="south_e")
    px,py=portal["xy_m"]
    bend=math.acos(1-(origin[1]-py)/(2*radius))
    add(radius*bend,-k)
    add(radius*bend,k)
    east_x=px+2.30
    add(east_x-radius-current[0])
    add(radius*math.pi/2,k)
    mark("east_arcade")
    add(court_y-radius-current[1])
    add(radius*math.pi/2,k)
    mark("south_court")
    add(current[0]-court_x)
    mark("west_approach")
    for distance,curvature in reversed(parking):
        add(-distance,curvature)
    mark("west_staging")
    require(math.dist(current,west)<1e-8, "West parking join")
    gear_runs=[]
    for s in segments:
        end=s["s_m"]+s["length_m"]
        if gear_runs and gear_runs[-1]["gear"]==s["direction"]:
            gear_runs[-1]["end_s_m"]=round(end,10)
        else:
            gear_runs.append({"start_s_m":s["s_m"],"end_s_m":round(end,10),"gear":s["direction"]})
    approach=checkpoints[-2]["s_m"]
    for leg in gear_runs:
        leg["max_speed_mps"]=.16 if leg["start_s_m"]>=approach-1e-8 else feeder["control"]["max_speed_mps"]
    return {"schema":"loadwise-shipping-west-route/1","id":"shipping-f-west-pt1-v1",
            "frame":"XY metres in Factory Square, yaw radians counterclockwise from +X; body +X is fork-forward.",
            "vehicle_id":"PT1","stand_id":dock["stand_id"],"repack":dock,"origin_pose":origin,
            "west_pose":west,"length_m":round(total,10),"segments":segments,"checkpoints":checkpoints,
            "legs":gear_runs,"stops_s_m":[0.,*(r["end_s_m"] for r in gear_runs)],
            "reservation":"Shipping F loading area, east arcade and lower transfer court reserved. No simultaneous local traffic within the reserved area; Production B stays in its separate northern workcell."}


def obstacles(feeder):
    plan,site,inventory,shipping,rail,curve=map(read,(MATRIX,SITE,FLEET,SHIPPING,RAIL,CURVE))
    top=max(feeder["vehicle"]["top_m"],feeder["load"]["size_m"][2]+feeder["load"]["transport_bottom_m"])
    fixed=static_solids(inventory,top)
    # The dedicated all-stock layout moved the manifest bench and sort bed.
    for fixture in shipping["fixtures"]:
        name=fixture["id"]
        if name in plan["relocated_fixtures_xy_m"]:
            key=name+"/facility/envelope"
            require(key in fixed, "Missing Shipping F source obstacle")
            fixed[key]=rectangle(*plan["relocated_fixtures_xy_m"][name],*fixture["size_m"][:2])
    for name,xyz,size in surveyed_solids(site,inventory):
        if xyz[2]-size[2]/2 <top:
            fixed["square/"+name]=rectangle(*xyz[:2],*size[:2])
    gantry=rail["gantries"]
    for x in gantry["x_m"]:
        for y in gantry["column_y_m"]:
            fixed[f"gantry/{x}/{y}"]=rectangle(x,y,*gantry["shoe_xy_m"])
    for support in curve["supports"]:
        fixed["rail/"+support["id"]]=rectangle(*support["column_xy_m"],*curve["support_details"]["shoe_xy_m"])
    world=ET.parse(WEST)
    lift=world.find(".//model[@name='lift']")
    for link in lift.findall("link"):
        center,size=box_geometry(lift,link,link.find("collision"))
        # Reserve the entire hoist plan footprint even with its top flush to grade.
        fixed["lift/"+link.get("name")]=rectangle(*center[:2],*size[:2])
    edges=plan["receiver_edges"]
    for slot in read(STOCK)["slots"]:
        if slot["id"].endswith("L1-B3"):
            fixed["receiver/"+slot["rack_id"]]=rectangle(slot["center_xyz_m"][0],plan["receiver_y_m"],
                2*edges["half_width_m"]+edges["width_m"],edges["length_m"])
    # The retrieved reach truck parks facing north at the receiver. Bound both
    # rolling gear and forks. The rectangle deliberately overhangs the source mesh.
    truck=ET.parse(TRUCK).find(".//model[@name='rover']")
    tires=[(float(l.findtext("pose").split()[0]),float(l.findtext("pose").split()[1]),
            float(l.findtext("collision/geometry/sphere/radius")),2*float(l.findtext("collision/geometry/sphere/radius")))
           for l in truck.findall("link") if l.get("name","").startswith("wheel_")]
    xs=[x-r for x,_,r,_ in tires]+[x+r for x,_,r,_ in tires]
    ys=[y-w/2 for _,y,_,w in tires]+[y+w/2 for _,y,_,w in tires]
    for link in truck.findall("link"):
        for col in link.findall("collision"):
            if col.find("geometry/box") is not None:
                q=[float(v) for v in col.findtext("pose","0 0 0 0 0 0").split()]
                l,w,_=map(float,col.findtext("geometry/box/size").split())
                xs.extend((q[0]-l/2,q[0]+l/2));ys.extend((q[1]-w/2,q[1]+w/2))
    pose=read(STOCK)["slots"]
    x=next(s["center_xyz_m"][0] for s in pose if s["id"]=="F-N1-L1-B3")
    fixed["F-RT/parked"]=rectangle(x,plan["receiver_base_y_m"]+(min(xs)+max(xs))/2,
                                   max(xs)-min(xs),max(ys)-min(ys),math.pi/2)
    return fixed


def audit(route,feeder,fixed):
    require(route["segments"],"Empty route")
    car,load=feeder["vehicle"],feeder["load"]
    offset=load["offset_xy_m"]
    l,w,h=load["size_m"]
    radius=car["guide_radius_m"]
    hull_r=max(math.hypot(car["length_m"]/2,car["width_m"]/2),
               math.hypot(l/2+abs(offset[0]),w/2+abs(offset[1])))
    # SAT gives a lower bound on Euclidean separation. Subtract a bound on
    # maximum motion of every hull point between a sample and its nearest pose.
    best=(float("inf"),"",0.)
    station=0.
    count=0
    expected=route["origin_pose"]
    loaded_top=max(car["top_m"],load["transport_bottom_m"]+h)
    site, rail, curve = map(read, (SITE, RAIL, CURVE))
    east = next(p for p in site["portals"] if p["id"] == "south_e")
    vertical = {"shipping_east_lintel": east["height_m"], "railcar_underbody": rail["car"]["bottom_m"],
                "rail_beam": rail["track"]["beam_bottom_m"], "rail_bent": curve["support_details"]["underface_m"]}
    headroom = {name: round(elevation-loaded_top,6) for name,elevation in vertical.items()}
    require(min(headroom.values()) >= MIN_GAP, "Insufficient loaded headroom")
    require(abs(route["stops_s_m"][0]) < 1e-7 and len(route["stops_s_m"]) == len(route["legs"])+1,
            "Incomplete stopped-leg schedule")
    fork = car["fork"]
    require(-car["length_m"]/2 <= fork["heel_x_m"] and fork["heel_x_m"]+fork["length_m"] <= car["length_m"]/2 and
            max(abs(y)+fork["width_m"]/2 for y in fork["center_y_m"]) <= car["width_m"]/2,
            "Fork projections exceed the certified PT1 envelope")
    for i,leg in enumerate(route["legs"]):
        start,end = route["stops_s_m"][i:i+2]
        require(abs(start-leg["start_s_m"]) < 1e-7 and abs(end-leg["end_s_m"]) < 1e-7 and start < end and
                leg["gear"] in (-1,1) and 0 < leg["max_speed_mps"] <= feeder["control"]["max_speed_mps"],
                "Invalid PT1 stopped leg")
    require(abs(route["stops_s_m"][-1]-route["length_m"]) < 1e-7,"Missing arrival stop")
    for seg in route["segments"]:
        a=seg["start_pose"];k=seg["curvature_per_m"];g=seg["direction"];length=seg["length_m"]
        require(math.dist(a,expected)<1e-7 and abs(station-seg["s_m"])<2e-7,"Detached route or station")
        require(g in (-1,1) and math.isfinite(length) and length>0 and abs(k)<=1/radius+1e-12,"Gear, distance or turn radius")
        require(any(leg["start_s_m"] <= station+1e-7 and station+length <= leg["end_s_m"]+1e-7 and
                    leg["gear"] == g for leg in route["legs"]), "Gear change without a registered stop")
        n=math.ceil(length/STEP)
        error=length/n/2*(1+abs(k)*hull_r)
        for i in range(n+1):
            s=length*i/n
            x,y,yaw=step(a,g*s,k)
            hulls=freight_hulls(feeder,(x,y,yaw))
            for key,box in fixed.items():
                # Exclude distant solids using their circumscribed discs alone.
                if math.hypot(x-box[0],y-box[1])-math.hypot(box[2],box[3])-hull_r>min(1.,best[0]+error):
                    continue
                clearance=min(margin(hull,box) for hull in hulls)-error
                if clearance<best[0]:
                    best=(clearance,key,station+s)
            count+=1
        station+=length
        expected=step(a,g*length,k)
        require(math.dist(expected,seg["end_pose"])<1e-7,"Incorrect segment endpoint")
    require(math.dist(expected,route["west_pose"])<1e-7 and abs(station-route["length_m"])<2e-7,"Unregistered West arrival")
    require(best[0]>=MIN_GAP,f"Found {best[0]:.4f} m at {best[1]} / station {best[2]:.3f} m")
    return {"route_id":route["id"],"route_sha256_lf":hashlib.sha256(encode(route)).hexdigest(),
            "length_m":route["length_m"],"sources_sha256_lf":{
               str(path.relative_to(ROOT).as_posix()):signature(path) for path in SOURCES},
            "sampled_poses":count,"fixed_envelopes":len(fixed),"maximum_sample_spacing_m":STEP,
            "required_gap_m":MIN_GAP,"continuous_fixed_gap_lower_bound_m":round(best[0],6),
            "limiting_obstacle":best[1],"limiting_station_m":round(best[2],5),
            "minimum_turn_radius_m":radius,"stopped_direction_changes":len(route["legs"])-1,
            "loaded_top_m":loaded_top,"vertical_clearance_lower_bounds_m":headroom,
            "floor_assumption":"The registered square slab provides continuous floor around the reserved West hoist footprint. Suspended-floor strength, pit edge detailing and wheel support are untested. The historic standalone berth world modeled only its pit slab, deck and south apron.",
            "scope":"Stationary layout and loaded/empty footprint clearance in either direction, with exclusive shared-route authority. Planar kinematics assume a through-pocket unit on the registered PT1 fork. Tyre contact, actuator tracking, free-payload stability and automated repacking require separate physical tests."}


def encode(document):
    return (json.dumps(document,indent=2,allow_nan=False)+"\n").encode()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write",action="store_true")
    mode.add_argument("--check",action="store_true")
    cli.add_argument("--negative",action="store_true")
    args=cli.parse_args()
    route=build()
    feeder=read(GROUND)
    fixed=obstacles(feeder)
    report=audit(route,feeder,fixed)
    if args.negative:
        for target in ("east_arcade","west_approach"):
            checkpoint=next(c for c in route["checkpoints"] if c["id"]==target)
            point=next(s["start_pose"] for s in route["segments"] if abs(s["s_m"]-checkpoint["s_m"])<1e-7)
            try:
                audit(route,feeder,{**fixed,"blocked_"+target:rectangle(*point[:2],1.,1.)})
            except ValueError as error:
                require("blocked_"+target in str(error),"Wrong negative-case failure")
            else:
                raise ValueError("Route accepted occupied "+target)
        for source, mutate, expected in (
            (route,lambda d:d["legs"][1].update(gear=-d["legs"][1]["gear"]),"registered stop"),
            (feeder,lambda d:d["load"]["size_m"].__setitem__(2,3.),"headroom"),
            (feeder,lambda d:d["vehicle"]["fork"].update(length_m=3.),"Fork projections"),
        ):
            sample=copy.deepcopy(source)
            mutate(sample)
            try:
                audit(sample if source is route else route, sample if source is feeder else feeder, fixed)
            except ValueError as error:
                require(expected in str(error),"Wrong negative-case failure")
            else:
                raise ValueError("Expected a failure for "+expected)
    for path,document in ((ROUTE,route),(AUDIT,report)):
        if args.write:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(encode(document))
        else:
            require(read(path)==document,"Stale export: "+str(path))
    print(json.dumps({k:v for k,v in report.items() if k!="sources_sha256_lf"},indent=2))

if __name__=="__main__":
    main()
