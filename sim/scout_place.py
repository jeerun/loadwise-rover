"""Unrestrained balancing scout and two fixed cantilever inspection tables."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from sim.balancing_scout import add_shape
from sim.gazebo_world import values
from sim.scout_hand_tips import PLAN as HANDS, lipped_world
from sim.scout_hands import block, slider
from sim.scout_world import box

PLAN=Path(__file__).resolve().parents[1]/"results/scout-place/plan.json"
ORDER=("body","left","right","carriage_l","forearm_l","pad_l","carriage_r","forearm_r","pad_r","specimen","source","receiver")


def make_world(step):
    plan=json.loads(PLAN.read_bytes());hand=json.loads(HANDS.read_bytes())["hands"]
    root=ET.fromstring(lipped_world(step));scene=root.find("world")
    scene.remove(scene.find("model[@name='test_fixture']"))
    for key,modelname in (("source","source_table"),("receiver","receiving_table")):
        table=plan[key];z=table["top_m"]-table["size_m"][2]/2
        model=ET.SubElement(scene,"model",name=modelname);ET.SubElement(model,"static").text="true"
        link=ET.SubElement(model,"link",name="surface")
        ET.SubElement(link,"pose").text=values((table["x_m"],0,z,0,0,0))
        add_shape(link,"support",box(table["size_m"]),[0,0,0],".38 .52 .53",.8)
        add_shape(link,"post",box((.012,.012,.104)),[0,.220,.052-z],".31 .35 .37",.8)
        add_shape(link,"bracket",box((.010,.220,.005)),[0,.110,.103-z],".31 .35 .37",.8)
        add_shape(link,"stand_off",box((.010,.008,.012)),[0,0,.111-z],".31 .35 .37",.8)
    specimen=scene.find("model[@name='specimen']/link")
    sz=json.loads(HANDS.read_bytes())["specimen"]["size_m"][2]
    specimen.find("pose").text=values((plan["source"]["x_m"],0,plan["source"]["top_m"]+sz/2+.0001,0,0,0))
    rover=scene.find("model[@name='balance_scout']");lift=plan["carriage"]
    x,y,z=hand["arm_origin_m"]
    for tag,sgn in (("l",1),("r",-1)):
        name="carriage_"+tag
        block(rover,name,(x,sgn*y,z),lift["size_m"],lift["mass_each_kg"],".27 .32 .35",.8,"slide")
        slider(rover,"raise_"+tag,"body",name,(0,0,1),-.0002,lift["maximum_m"],lift["max_force_n"])
        rover.find(f"joint[@name='extend_{tag}']/parent").text=name
    return ET.tostring(root,encoding="utf-8")
