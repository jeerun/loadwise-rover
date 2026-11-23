"""Generate the flat, marked two-obstacle course and its fixed preview path."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.gazebo_world import shape, values, world_sdf

PLAN=Path(__file__).resolve().parents[1]/"results/chicane/plan.json"


def world(case,step):
    plan=json.loads(PLAN.read_bytes())
    root=ET.fromstring(world_sdf(plan["profile"],step))
    scene=root.find("world")
    ET.SubElement(scene,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    if plan["cases"][case]["obstacles"]:
        for obstacle in plan["obstacles"]:
            name=obstacle["name"]
            model=ET.SubElement(scene,"model",name=name)
            ET.SubElement(model,"static").text="true"
            link=ET.SubElement(model,"link",name="barrier")
            geom=f'<box><size>{values(obstacle["size_m"])}</size></box>'
            link.extend(ET.fromstring("<parts>"+shape("body",geom,obstacle["center_m"],".78 .39 .10")+"</parts>"))
            sensor=ET.SubElement(link,"sensor",name=name+"_sensor",type="contact")
            ET.SubElement(sensor,"always_on").text="true"
            contact=ET.SubElement(sensor,"contact")
            ET.SubElement(contact,"collision").text="body"
            ET.SubElement(contact,"topic").text="/loadwise/crossing/contact"
    floor=scene.find("model[@name='ground']/link")
    marks=[("left_edge",(12.75,.025,.001),(5.625,1.65,.001)),("right_edge",(12.75,.025,.001),(5.625,-1.65,.001))]
    for gate in plan["gates"]:
        marks.append((gate["name"],(.035,gate["max_y_m"]-gate["min_y_m"],.001),
                      (gate["x_m"],(gate["min_y_m"]+gate["max_y_m"])/2,.001)))
    for name,size,center in marks:
        items=ET.fromstring("<p>"+shape(name,f"<box><size>{values(size)}</size></box>",center,".77 .74 .56")+"</p>")
        floor.append(items.find("visual"))
    return ET.tostring(root,encoding="utf-8")


def path_y(x,knots):
    for (a,p),(b,q) in zip(knots,knots[1:]):
        if x<=b:
            f=min(1,max(0,(x-a)/(b-a)))
            return p+(q-p)*(.5-.5*math.cos(math.pi*f))
    return knots[-1][1]


def clearance(x,y,yaw,hx,hy,box):
    """Signed minimum separating-axis clearance for two horizontal rectangles."""
    cx,cy,_=box["center_m"]
    wx,wy,_=box["size_m"]
    dx,dy=x-cx,y-cy
    c,s=math.cos(yaw),math.sin(yaw)
    u,v=abs(c),abs(s)
    return max(abs(dx)-(u*hx+v*hy+wx/2),abs(dy)-(v*hx+u*hy+wy/2),
               abs(dx*c+dy*s)-(hx+u*wx/2+v*wy/2),abs(-dx*s+dy*c)-(hy+v*wx/2+u*wy/2))
