"""Contact-based side-loading retrofit on the four-wheel Endurance development carrier."""
from xml.etree import ElementTree as ET

from sim import battery_exchange as bay
from sim.endurance import SPEC,aggregate,member,parts
from sim.endurance_world import geometry,world as carrier_world
from sim.gazebo_world import inertial
from sim.outbound_arm import model,solid
from sim.scout_pivot_grip import joint,numbers

ROOT=bay.ROOT
START_X=29.70
DOCK_X=30.742
END_X=31.80
TRACK_Y=-2.80
SLOT_X=-.042
DECK=.260
PACK_MASS,PACK_SIZE,_=bay.pack_spec()
PACK_Z=DECK+PACK_SIZE[2]/2
CAR_LINKS=["base",*(f"{part}_{where}" for where in ("fl","fr","rl","rr") for part in ("knuckle","wheel")),"lock_bolt"]


def car_parts():
    keep=[p for p in parts("empty") if p["name"]!="battery" and not p["name"].startswith("latch_")]
    # The original four cargo latches obstruct lateral pack insertion. The
    # service tray replaces them with machined end guides and a north stop.
    keep += [member("bay_end_"+tag,mass,(.018,.44,.035),(SLOT_X+dx,0.,DECK+.0175)) for tag,dx,mass in
             (("fore",.210,.32),("aft",-.210,.32))]
    keep.append(member("bay_stop",.25,(.31,.018,.035),(SLOT_X,.132,DECK+.0175)))
    return keep


def loaded_parameters():
    carried=member("free_pack",PACK_MASS,PACK_SIZE,(SLOT_X,0.,PACK_Z))
    bolt=member("lock_bolt",.30,(.080,.016,.046),(SLOT_X,-.14,DECK+.020))
    mass,com,_=aggregate([*car_parts(),bolt,carried])
    return dict(mass_kg=mass,com_m=com,support_half_m=[SPEC["contact_half_length_m"],SPEC["contact_half_width_m"]],
                **{k:SPEC[k] for k in ("friction_mu","drive_force_n","brake_force_n")})


def friction(link,value,collision=None):
    for col in link.findall("collision"):
        if collision is None or col.get("name")==collision:
            for tag in ("mu","mu2"):col.find("surface/friction/ode/"+tag).text=str(value)


def make_world(step=.001):
    doc=ET.parse(bay.HALL).getroot();w=doc.find("world")
    w.set("name","mobile_energy_dock")
    w.find("physics/max_step_size").text=str(step)
    for m in list(w.findall("model")):
        if m.findtext("static","false") not in ("true","1"):w.remove(m)
    ET.SubElement(w,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    car=ET.fromstring(carrier_world("empty",step,False)).find("world/model[@name='rover']")
    car.set("name","carrier");car.find("pose").text=numbers((START_X,TRACK_Y,0,0,0,0))
    base=car.find("link[@name='base']")
    for elt in list(base):
        if elt.tag in ("inertial","visual","collision"):base.remove(elt)
    fixed=[p for p in car_parts() if p["link"]=="base"]
    base.append(ET.fromstring(inertial(*aggregate(fixed))))
    for p in fixed:geometry(base,p,[0,0,0])
    friction(base,.16,"tray")
    solid(car,"lock_bolt",(SLOT_X,-.14,DECK+.020),(.080,.016,.046),.30,".72 .37 .10 1")
    joint(car,"unlock","base","lock_bolt","0 0 1",0,.077,38.,2.,"prismatic")
    w.append(car)
    dx,dy,_=bay.BASE
    station=model(w,"dock",bay.BASE)
    # The stationary footing sits behind the tire envelope; the transfer lips
    # bridge only at deck height above the 200 mm tires.
    solid(station,"base",(0,0,0),(1.82,.26,.20),35.,".18 .21 .22 1",(0,-.565,.10))
    bay.anchor(station,"anchor","base")
    shuttle=solid(station,"shuttle",(0,-bay.STROKE,DECK-.016),(1.01,.412,.032),12.,".53 .56 .54 1",(bay.PITCH/2,0,0))
    friction(shuttle,.16)
    for idx,cx in enumerate((0,bay.PITCH)):
        for tag,x in (("west",cx-.208),("east",cx+.208)):
            p=member(f"pocket_{idx}_{tag}",.12,(.015,.39,.040),(x,0,.036))
            geometry(shuttle,p,(0,0,0))
        p=member(f"pocket_{idx}_back",.10,(.37,.018,.037),(cx,-.132,.0345));geometry(shuttle,p,(0,0,0))
    joint(station,"index_axis","base","shuttle","-1 0 0",-.001,bay.PITCH+.002,135.,4.,"prismatic")
    for key,pos in (("outgoing",(START_X+SLOT_X,TRACK_Y,PACK_Z+.0004)),("replacement",(dx+bay.PITCH,dy-bay.STROKE,PACK_Z+.0004))):
        pack=model(w,key,pos)
        body=solid(pack,"body",(0,0,0),PACK_SIZE,PACK_MASS,".61 .31 .10 1" if key=="replacement" else ".22 .24 .24 1",sensor=True)
        friction(body,.21)
    return ET.tostring(doc,encoding="utf-8",xml_declaration=True)
