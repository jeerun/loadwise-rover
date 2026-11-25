"""Build the two destination-approach fixtures from the shared factory register."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET
from gazebo_bridge.mixed_floor_world import ROOT,sha,read

FOLDER=ROOT/"results/endurance-v2/outbound-dispatch"
BASE=ROOT/"results/endurance-v2/portal-fleet"


def register(plan):
    shared=read(ROOT/"operator_ui/mixed_dispatch.json")
    fixed=read(BASE/"layout.json")
    e=shared["extension"];s=e["envelopes"]
    lo,join,south,north=fixed["bounds_xy_m"]
    end=join+e["length_m"]
    keys=[plan["start_node"],*plan["destinations"].values()]
    nodes={k:shared["nodes"][k] for k in keys}
    y=nodes[keys[0]][1];width=e["entry_width_m"]
    center=(join+end)/2;fixtures=[]
    def add(name,x,y,z,length,depth,height):
        fixtures.append(dict(name=name,center_m=[x,y,z],size_m=[length,depth,height]))
    def grounded(name,x,y,l,d,h):
        add(name,x,y,h/2,l,d,h)
    wall=s["portal_wall_thickness_m"];height=s["portal_clear_height_m"];cap=s["portal_lintel_depth_m"]
    for name,a,b in [("south",south,y-width/2),("north",y+width/2,north)]:
        grounded("e_jamb_"+name,join,(a+b)/2,wall,b-a,height+cap)
    add("e_lintel",join,y,height+cap/2,wall,width,cap)
    grounded("e_north_wall",center,north-s["north_wall_depth_m"]/2,end-join,s["north_wall_depth_m"],s["north_wall_height_m"])
    for i,(x,y) in enumerate(e["racks"]):
        l,d,h=e["rack_size_m"];a,b=s["rack_base_allowance_xy_m"]
        grounded("e_rack_"+str(i+1),x,y,l+a,d+b,h)
    a,b,c,d=s["belt_relative_xy_bounds_m"];x,y=e["belt_xy_m"]
    grounded("e_belt",x+(a+b)/2,y+(c+d)/2,b-a,d-c,s["belt_top_m"])
    x,y=e["service_xy_m"]
    for tag,side in [("west",-1),("east",1)]:
        grounded("e_service_"+tag,x+side*(e["service_gap_m"]/2+s["service_side_center_offset_from_gap_m"]),y,*s["service_side_size_m"])
    x,y=e["dock_xy_m"]
    for i in range(2):grounded("e_pallet_"+str(i+1),x+i*s["pallet_spacing_m"],y,*s["pallet_size_m"])
    for i,(x,y) in enumerate(s["bench_centers_xy_m"]):
        grounded("e_bench_"+str(i+1),x,y,*s["bench_size_m"])
    return dict(schema="loadwise-outbound-physical-layout/1",axes="metres; +X east, +Y north, +Z up",
                source="operator_ui/mixed_dispatch.json",extension=e,nodes=nodes,bounds_xy_m=[join,end,south,north],
                portal_xy_m=[join,nodes[keys[0]][1]],base_world_sha256=sha(BASE/"world.sdf"),
                fixtures=fixtures)


def compose(plan,layout):
    if sha(BASE/"world.sdf")!=layout["base_world_sha256"]:raise ValueError("Prior packing collision world changed")
    root=ET.parse(BASE/"world.sdf").getroot();world=root.find("world")
    world.set("name","outbound_dispatch")
    world.find("physics/max_step_size").text=str(plan["step_s"])
    x,y=layout["nodes"][plan["start_node"]]
    world.find("model[@name='transfer']/pose").text=f"{x} {y} 0 0 0 0"
    # Three independent zero-drive carriers stay in their source registrations west of the portal.
    for item in layout["fixtures"]:
        model=ET.SubElement(world,"model",name=item["name"])
        ET.SubElement(model,"static").text="true"
        link=ET.SubElement(model,"link",name="facility")
        for role in ("collision","visual"):
            c=ET.SubElement(link,role,name="envelope")
            ET.SubElement(c,"pose").text=" ".join(map(str,item["center_m"]+[0,0,0]))
            g=ET.SubElement(ET.SubElement(c,"geometry"),"box")
            ET.SubElement(g,"size").text=" ".join(map(str,item["size_m"]))
    return ET.tostring(root,encoding="utf8",xml_declaration=True)


def run_plan(plan,layout,destination):
    p=dict(plan)
    p["spawn_xy_m"]=dict(read(BASE/"plan.json")["spawn_xy_m"])
    p["spawn_xy_m"]["transfer"]=layout["nodes"][p["start_node"]]
    p["destination"]=destination
    p["target_x_m"]=layout["nodes"][p["destinations"][destination]][0]
    return p
