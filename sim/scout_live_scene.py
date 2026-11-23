"""Read the actual Gazebo visual geometry for the local 3-D viewport."""
import hashlib
import math
import xml.etree.ElementTree as ET

STEP = .002


def local_pose(text):
    x,y,z,r,p,h = map(float, text.split())
    cr,cp,ch = (math.cos(v/2) for v in (r,p,h))
    sr,sp,sh = (math.sin(v/2) for v in (r,p,h))
    return [x,y,z,sr*cp*ch-cr*sp*sh,cr*sp*ch+sr*cp*sh,cr*cp*sh-sr*sp*ch,cr*cp*ch+sr*sp*sh]


def scene_from_sdf(sdf):
    names = {"floor":"floor", "source_table":"source", "receiving_table":"receiver", "specimen":"specimen"}
    links = []
    for model in ET.fromstring(sdf).findall("world/model"):
        for link in model.findall("link"):
            name = names.get(model.get("name"), link.get("name"))
            visuals = []
            for item in link.findall("visual"):
                shape = item.find("geometry")[0]
                visual = dict(name=item.get("name"),type=shape.tag,
                              pose=local_pose(item.findtext("pose","0 0 0 0 0 0")),
                              color=list(map(float,item.findtext("material/diffuse").split())))
                if shape.tag=="box":
                    visual["size"]=list(map(float,shape.findtext("size").split()))
                elif shape.tag in ("sphere","cylinder"):
                    visual["radius"]=float(shape.findtext("radius"))
                    if shape.tag=="cylinder":
                        visual["length"]=float(shape.findtext("length"))
                else:
                    raise ValueError("Unsupported scout geometry: "+shape.tag)
                visuals.append(visual)
            links.append(dict(name=name,visuals=visuals))
    return dict(links=links,scenarios=["both","open"],world_sha256=hashlib.sha256(sdf).hexdigest(),
                producer="Gazebo Harmonic / DART",sim_step_s=STEP)
