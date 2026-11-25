"""Generate and check the registered square layout and its clearance-test fixture."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "sim/factory_square.json"
INVENTORY = ROOT / "sim/square_equipment.json"
ARCHIVE = ROOT / "results/endurance-v2/square-layout"
WALL = .12
HEIGHT = 3.65


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def numbers(values):
    return " ".join(f"{v:.8g}" for v in values)


def element(parent, tag, value):
    new = ET.SubElement(parent, tag)
    new.text = str(value)
    return new


def enclosure(site):
    """Split a shared wall only once and cut out each portal below its lintel."""
    lines = defaultdict(list)
    for area in [site["bounds_xy_m"], *(b["bounds_xy_m"] for b in site["banks"])]:
        xl, xr, ys, yn = area
        for axis, plane, start, end in (("x",xl,ys,yn),("x",xr,ys,yn),("y",ys,xl,xr),("y",yn,xl,xr)):
            lines[axis, plane].append((start, end))
    boxes = []
    used = set()
    for (axis,plane), segments in sorted(lines.items()):
        dim = 0 if axis == "x" else 1
        portals = [p for p in site["portals"] if p["axis"] == axis and p["xy_m"][dim] == plane]
        cuts = set(v for seg in segments for v in seg)
        for p in portals:
            centre = p["xy_m"][1-dim]
            cuts.update([centre-p["width_m"]/2, centre+p["width_m"]/2])
        cuts = sorted(cuts)
        for low, high in zip(cuts,cuts[1:]):
            mid = (low+high)/2
            if not any(a < mid < b for a,b in segments):
                continue
            aperture = [p for p in portals if abs(mid-p["xy_m"][1-dim]) < p["width_m"]/2]
            require(len(aperture) <= 1,"Overlapping portals")
            base = 0.
            if aperture:
                used.add(aperture[0]["id"])
                base = aperture[0]["height_m"]
            size = [WALL,high-low,HEIGHT-base] if dim == 0 else [high-low,WALL,HEIGHT-base]
            x,y = (plane,mid) if dim == 0 else (mid,plane)
            boxes.append((f"wall_{len(boxes):03}", [x,y,(base+HEIGHT)/2], size))
    require(used == {p["id"] for p in site["portals"]}, "Portal is detached from all facades")
    return boxes


def surveyed_solids(site, inventory):
    solids = enclosure(site)
    for f in site["fixtures"]:
        size = f["size_m"]
        solids.append((f["id"], [*f["center_xy_m"],size[2]/2], size))
    for item in inventory["equipment"]:
        if item["state"] == "Recorded crossing":
            continue
        length,width,height = item["envelope_m"]
        require(item["yaw_deg"] % 90 == 0, "Envelope rotation requires an oriented box")
        if item["yaw_deg"] % 180:
            length,width = width,length
        solids.append((item["id"],[*item["xy_m"],height/2],[length,width,height]))
    return solids


def distance_to_segment(p, q, xy, size):
    # The graph's centre lines are axis-aligned. This is the exact horizontal distance
    # between the closed segment and the projected box, including both endpoints.
    gap = []
    for a,b,c,w in zip(p,q,xy[:2],size[:2],strict=True):
        gap.append(max(0., c-w/2-max(a,b), min(a,b)-c-w/2))
    return math.hypot(*gap)


def world(site, inventory, gauge_width=None):
    sdf = ET.Element("sdf", version="1.9")
    scene = ET.SubElement(sdf,"world",name="transfer_court")
    engine = ET.SubElement(scene,"physics",name="dart_1ms",type="dart")
    element(engine,"max_step_size",.001)
    ET.SubElement(scene,"plugin",filename="gz-sim-physics-system",name="gz::sim::systems::Physics")
    ET.SubElement(scene,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    model = ET.SubElement(scene,"model",name="site")
    element(model,"static","true")
    link = ET.SubElement(model,"link",name="works")
    def box(parent,name,position,size):
        for tag in ("collision","visual"):
            shape = ET.SubElement(parent,tag,name=name)
            element(shape,"pose",numbers([*position,0,0,0]))
            element(ET.SubElement(ET.SubElement(shape,"geometry"),"box"),"size",numbers(size))
    xmin,xmax,ymin,ymax=site["bounds_xy_m"]
    box(link,"slab",[(xmin+xmax)/2,(ymin+ymax)/2,-.06],[xmax-xmin,ymax-ymin,.12])
    for name,position,size in surveyed_solids(site, inventory):
        box(link,name,position,size)
    if gauge_width is not None:
        entry=next(p for p in site["portals"] if p["id"]=="north_c")
        x,y=entry["xy_m"]
        probe=ET.SubElement(scene,"model",name="gauge")
        element(probe,"pose",numbers([x,y-1.1,.42,0,0,0]))
        slug=ET.SubElement(probe,"link",name="head")
        size=[gauge_width,.30,.25]
        box(slug,"gauge_face",[0,0,0],size)
        mass=4.
        inertial=ET.SubElement(slug,"inertial")
        element(inertial,"mass",mass)
        tensor=ET.SubElement(inertial,"inertia")
        for i,key in enumerate(("ixx","iyy","izz")):
            element(tensor,key,mass*(size[(i+1)%3]**2+size[(i+2)%3]**2)/12)
        for key in ("ixy","ixz","iyz"):
            element(tensor,key,0)
        sensor=ET.SubElement(slug,"sensor",type="contact",name="face_contacts")
        element(sensor,"always_on","true")
        contact=ET.SubElement(sensor,"contact")
        element(contact,"collision","gauge_face")
        element(contact,"topic","/loadwise/crossing/contact")
        rail=ET.SubElement(probe,"joint",type="prismatic",name="travel")
        element(rail,"parent","world")
        element(rail,"child","head")
        axis=ET.SubElement(rail,"axis")
        element(axis,"xyz","0 1 0")
        limits=ET.SubElement(axis,"limit")
        for tag,v in (("lower",0),("upper",2.4),("effort",30),("velocity",1)):
            element(limits,tag,v)
    ET.indent(sdf)
    return ET.tostring(sdf,encoding="utf-8")+b"\n"


def audit(site, inventory):
    xmin,xmax,ymin,ymax=site["bounds_xy_m"]
    width,depth=xmax-xmin,ymax-ymin
    require(abs(width-depth)<1e-8 and width>0,"Factory footprint must be square")
    solids=surveyed_solids(site,inventory)
    nodes={n["id"]:n["xy_m"] for n in site["nodes"]}
    components={name:{name} for name in nodes}
    checks={}
    for e in site["edges"]:
        a,b=e["a"],e["b"]
        p,q=nodes[a],nodes[b]
        require((p[0]==q[0]) != (p[1]==q[1]),"Degenerate or diagonal lane: "+e["id"])
        nearest,obstacle=min((distance_to_segment(p,q,xyz,size),name)
                             for name,xyz,size in solids if xyz[2]-size[2]/2 < 1.5)
        require(nearest+1e-8>=e["width_m"]/2,f"{e['id']} hits {obstacle}: {nearest:.4f} m available")
        component=components[a]|components[b]
        for member in component:
            components[member]=component
        checks[e["id"]]=dict(length_m=round(math.dist(p,q),5),closest_solid=obstacle,
                              centreline_to_solid_m=round(nearest,5),admitted_lane_width_m=e["width_m"])
    require(all(c==set(nodes) for c in components.values()),"Disconnected factory graph")
    door=read(ROOT/"sim/shipping_f.json")["door"]
    require(next(p["xy_m"] for p in site["portals"] if p["id"]=="shipping_gate")==door["center_xy_m"]
            and nodes["outbound"]==[door["start_x_m"],door["center_xy_m"][1]]
            and nodes["ship"]==[door["exit_x_m"],door["center_xy_m"][1]],"E/F physical registration changed")
    for eq in inventory["equipment"]:
        require(xmin<=eq["xy_m"][0]<=xmax and ymin<=eq["xy_m"][1]<=ymax and (ROOT/"submission"/eq["href"].split("#")[0]).is_file(),
                "Unregistered equipment or missing workcell: "+eq["id"])
    return dict(schema="loadwise-square-layout-audit/1",dimensions_m=[round(width,3),round(depth,3)],
                footprint_m2=round(width*depth,2),portal_count=len(site["portals"]),equipment_count=len(inventory["equipment"]),
                nodes=len(nodes),edges=checks,site_sha256=digest(SITE),inventory_sha256=digest(INVENTORY),
                world_sha256=sha256(world(site,inventory)).hexdigest())


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write",action="store_true")
    cli.add_argument("--check",action="store_true")
    cli.add_argument("--negative",action="store_true")
    args=cli.parse_args()
    site,inventory=read(SITE),read(INVENTORY)
    result=audit(site,inventory)
    encoded=(json.dumps(result,indent=2)+"\n").encode()
    if args.write:
        ARCHIVE.mkdir(parents=True,exist_ok=True)
        (ARCHIVE/"layout.sdf").write_bytes(world(site,inventory))
        (ARCHIVE/"survey.json").write_bytes(encoded)
    if args.check:
        require(result==read(ARCHIVE/"survey.json") and digest(ARCHIVE/"layout.sdf")==result["world_sha256"],"Archived layout differs")
    if args.negative:
        from copy import deepcopy
        for change in ("rectangle","blocked crossing","sealed wall"):
            broken=deepcopy(site)
            if change=="rectangle":
                broken["bounds_xy_m"][1]-=3
            elif change=="blocked crossing":
                broken["fixtures"][0]["center_xy_m"]=[41.1,10.85]
            else:
                broken["portals"]=[p for p in broken["portals"] if p["id"]!="north_c"]
            try:
                audit(broken,inventory)
            except ValueError:
                continue
            raise ValueError("Accepted invalid layout: "+change)
    print(f"{result['footprint_m2']:.0f} m² | {result['nodes']} nodes | {len(result['edges'])} clear lanes | {result['portal_count']} portals")
