"""Build measured, finite-width solid surfaces under the project's existing fork rover."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.forklift_world import forklift_world
from sim.gazebo_world import shape, values

PLAN = Path(__file__).resolve().parents[1]/"results/terrain-study/plan.json"


def terrain_world(surface, step):
    plan = json.loads(PLAN.read_bytes())
    spec = plan["surfaces"][surface]
    sdf = ET.fromstring(forklift_world("high",step))
    solids = []
    width = plan["solid_width_m"]
    if surface == "ramp":
        _, (x0,z0), (x1,z1), (end,_) = spec["profile_xz_m"]
        pitch = -math.atan2(z1-z0,x1-x0)
        depth = spec["slab_thickness_m"]
        # Move the oriented box center half a thickness below its specified top center.
        center = ((x0+x1)/2-math.sin(pitch)*depth/2, 0, (z0+z1)/2-math.cos(pitch)*depth/2)
        solids.append(("incline",center,pitch,(math.hypot(x1-x0,z1-z0),width,depth)))
        solids.append(("plateau",((x1+end)/2,0,z1/2),0,(end-x1,width,z1)))
    if surface == "seam":
        _, _, (x0,z), (x1,_), _, _ = spec["profile_xz_m"]
        solids.append(("joint",((x0+x1)/2,0,z/2),0,(x1-x0,width,z)))
    if solids:
        model = ET.SubElement(sdf.find("world"),"model",name="terrain")
        ET.SubElement(model,"static").text = "true"
        link = ET.SubElement(model,"link",name="surface")
        for name,center,pitch,size in solids:
            tags = ET.fromstring("<parts>"+shape(name,f"<box><size>{values(size)}</size></box>",center,".56 .50 .40")+"</parts>")
            for element in tags:
                element.find("pose").text = values((*center,0,pitch,0))
                link.append(element)
    return ET.tostring(sdf,encoding="utf-8")


def read_solids(world_bytes):
    """Read the collision dimensions actually handed to the solver, including the floor."""
    xml = ET.fromstring(world_bytes)
    solids = []
    for model_name in ("ground","terrain"):
        for box in xml.findall(f"world/model[@name='{model_name}']/link/collision"):
            x,y,z,roll,pitch,yaw = map(float,box.findtext("pose").split())
            if roll or yaw:
                raise ValueError("Only level or longitudinally pitched floor slabs are supported")
            size = tuple(map(float,box.findtext("geometry/box/size").split()))
            solids.append((box.get("name"),x,y,z,math.cos(pitch),math.sin(pitch),size))
    return solids


def tire_gap(position, solids, radius):
    """Signed sphere-to-union separation using each collision box's full 3-D extent."""
    gaps = []
    for _,x,y,z,c,s,dimensions in solids:
        dx,dy,dz = position[0]-x,position[1]-y,position[2]-z
        local = (c*dx-s*dz,dy,s*dx+c*dz)
        d = [abs(p)-extent/2 for p,extent in zip(local,dimensions)]
        distance = math.sqrt(sum(max(v,0.)**2 for v in d))+min(0.,max(d))
        gaps.append(distance-radius)
    return min(gaps)
