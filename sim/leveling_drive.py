"""Build a free rolling two-axle vehicle on a fixed descending road of collision solids."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from sim.gazebo_world import inertial, shape, values
from sim.leveling_suspension import AXLES, PLAN as BENCH_PLAN, bench_sdf, joint

PLAN=Path(__file__).resolve().parents[1]/"results/leveling-drive/plan.json"
WHEELS=("fl","fr","rl","rr")


def mobile_sdf(mode,step):
    drive=json.loads(PLAN.read_bytes())
    route=drive["route"]
    cfg=json.loads(BENCH_PLAN.read_bytes())["inputs"]
    sdf=ET.fromstring(bench_sdf(mode,step))
    world=sdf.find("world")
    world.set("name","rolling_descent")
    world.find("physics").set("name","dynamics")
    rover=world.find("model[@name='bench']")
    rover.set("name","rover")
    for item in ("joint[@name='pitch']","joint[@name='heave']","link[@name='guide']"):
        rover.remove(rover.find(item))
    for axle in AXLES:
        world.remove(world.find(f"model[@name='{axle}_platform']"))
        beam=rover.find(f"link[@name='{axle}_axle']")
        for part in list(beam):
            if part.get("name","").startswith("tire_"):
                beam.remove(part)
    radius=cfg["tire_radius_m"]
    mass=drive["common_drive"]["wheel_mass_kg"]
    inertia=.4*mass*radius**2
    for name in WHEELS:
        axle="front" if name.startswith("f") else "rear"
        x=cfg["wheelbase_m"]/2*(1 if axle=="front" else -1)
        y=cfg["track_m"]/2*(1 if name.endswith("l") else -1)
        wheel=ET.SubElement(rover,"link",name="wheel_"+name)
        ET.SubElement(wheel,"pose").text=values((x,y,route["upper_z_m"]+radius,0,0,0))
        wheel.append(ET.fromstring(inertial(mass,(0,0,0),[[inertia if i==j else 0 for j in range(3)] for i in range(3)])))
        parts=ET.fromstring("<parts>"+shape("tire",f"<sphere><radius>{radius}</radius></sphere>",(0,0,0),".15 .17 .19")+"</parts>")
        for key in ("mu","mu2"):
            parts.find(f"collision/surface/friction/ode/{key}").text=str(drive["common_drive"]["wheel_friction_mu"])
        wheel.extend(parts)
        joint(rover,"spin_"+name,"revolute",axle+"_axle","wheel_"+name,"0 1 0",(-1e16,1e16,drive["common_drive"]["wheel_torque_limit_nm"]))
    floor=ET.SubElement(world,"model",name="terrain")
    ET.SubElement(floor,"static").text="true"
    surface=ET.SubElement(floor,"link",name="surface")
    width=route["width_m"]
    x0,x1=route["entry_x_m"],route["exit_x_m"]
    z0,z1=route["upper_z_m"],route["lower_z_m"]
    depth=.1
    pitch=math.atan2(z0-z1,x1-x0)
    segments=(
        ("upper_plateau",(-4+x0)/2,z0-depth/2,0.,(x0+4,width,depth)),
        ("descent",(x1+x0)/2-math.sin(pitch)*depth/2,(z0+z1)/2-math.cos(pitch)*depth/2,pitch,(math.hypot(x1-x0,z1-z0),width,depth)),
        ("lower_plateau",(x1+9)/2,z1-depth/2,0.,(9-x1,width,depth)))
    for name,x,z,angle,size in segments:
        parts=ET.fromstring("<parts>"+shape(name,f"<box><size>{values(size)}</size></box>",(x,0,z),".44 .46 .43")+"</parts>")
        for part in parts:
            part.find("pose").text=values((x,0,z,0,angle,0))
            surface.append(part)
    return ET.tostring(sdf,encoding="utf-8")
