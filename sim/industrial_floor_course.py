"""Level, covered service cable and transfer ramp for the unloaded industrial Scout."""
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from sim import scout_industrial_pickup as rig
from sim.scout_floor_course import solid


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "results/industrial-floor-course"
WIDTH = 1.16
GOAL = 4.50
# Station x and top-face elevation in metres. Preserve both junctions of every plate.
PROFILE = [(-.6,0.),(.69,0.),(.78,.014),(.82,.014),(.91,0.),(1.12,0.),
           (2.32,.08),(2.84,.08),(4.04,0.),(5.20,0.)]
PATCHES = {"cover_up":(1,2),"cover_top":(2,3),"cover_down":(3,4),
           "ramp_up":(5,6),"crown":(6,7),"ramp_down":(7,8)}
GATES = dict(max_pitch_deg=16.,max_terminal_error_m=.12,max_settled_speed_mps=.07,
             settled_duration_s=.6,min_crown_axle_z_m=.190,max_axle_lateral_error_m=.10,
             required_both_wheel_contacts=["covered cable","ramp_up","crown","ramp_down","level"],
             max_robot_contact_except_tires=0,
             repeat_goal_delta_m=.035,repeat_peak_pitch_delta_deg=3.,repeat_crown_height_delta_m=.01)
HORIZON = 23.


def document():
    return dict(schema="loadwise-industrial-floor-plan/1",model=rig.MODEL,units="metres, simulated seconds, degrees",
                payload="empty",course_width_m=WIDTH,goal_x_m=GOAL,profile_xz_m=PROFILE,patches=PATCHES,
                wheel_radius_m=rig.WHEEL_RADIUS,steps_s=[.001,.0005],control_period_s=.01,horizon_s=HORIZON,
                gates=GATES,reference="Minimum-jerk position from x=0 at t=1 to x=4.50 at t=19, then dwell.",
                contacts="Named, positive Gazebo contact points in each physical pose interval (previous frame time, current time].",
                thresholds="Established before the first trial. The raised course consists of fixed inclined planar plates and a level crest.")


def reference(t):
    s=max(0.,min(1.,(t-1.)/18.))
    return GOAL*s**3*(10.-15.*s+6.*s*s),GOAL/18.*30.*s*s*(1.-s)**2


def make_world(step):
    root=ET.fromstring(rig.make_world(step))
    world=root.find("world")
    world.set("name","industrial_floor_course")
    for key in ("specimen","source_table"):
        world.remove(world.find(f"model[@name='{key}']"))
    robot=world.find("model[@name='balance_scout']")
    # Only tyre sensors report the wheel/ground positive contacts. Retain the
    # body/hand collision probes to catch unintended machine/fixture contact.
    for side in ("left","right"):
        link=robot.find(f"link[@name='{side}']")
        sensor=ET.SubElement(link,"sensor",name="tire_contact",type="contact")
        ET.SubElement(sensor,"always_on").text="true"
        contact=ET.SubElement(sensor,"contact")
        ET.SubElement(contact,"collision").text="tire"
        ET.SubElement(contact,"topic").text="/loadwise/crossing/contact"
    course=ET.SubElement(world,"model",name="floor_course")
    ET.SubElement(course,"static").text="true"
    fixture=ET.SubElement(course,"link",name="course")
    for name,(first,last) in PATCHES.items():
        (xa,za),(xb,zb)=PROFILE[first],PROFILE[last]
        slope=-math.atan2(zb-za,xb-xa)
        depth=.025 if name.startswith("ramp") or name=="crown" else .012
        center=((xa+xb-depth*math.sin(slope))/2,0.,(za+zb-depth*math.cos(slope))/2)
        color=".82 .51 .085 1" if name.startswith("cover") else ".32 .36 .38 1"
        solid(fixture,name,(*center,0.,slope,0.),"box",
              {"size":(math.hypot(xb-xa,zb-za),WIDTH,depth)},color)
    for direction,tag in ((-1,"right"),(1,"left")):
        solid(fixture,"cable_tail_"+tag,(.8,direction*(WIDTH/2+.14),.005,math.pi/2,0.,0.),
              "cylinder",{"radius":(.005,), "length":(.28,)},".04 .043 .044 1")
    # Wheel sensors already acquire every plate/tyre pair. Avoid duplicate
    # packets by leaving the course itself a passive, unsensed rigid fixture.
    for sensor in list(fixture.findall("sensor")):fixture.remove(sensor)
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


if __name__=="__main__":
    DEST.mkdir(parents=True,exist_ok=True)
    (DEST/"plan.json").write_text(json.dumps(document(),indent=2)+"\n",encoding="utf8",newline="\n")
