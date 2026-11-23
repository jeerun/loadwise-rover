"""Factory scout variant with a recessed rear trim mass for broad-face self-righting."""
from xml.etree import ElementTree as ET

from gazebo_bridge.scout_combined_model import combined_world
from sim.gazebo_world import values


def combined_world_flush_trim(step=.001, mass_g=4):
    root = ET.fromstring(combined_world(step,mass_g))
    scout = root.find("world/model[@name='balance_scout']")
    trim = scout.find("link[@name='trim']")
    pose = trim.find("pose")
    coords = list(map(float,pose.text.split()))
    if coords != [-.035,0,.033,0,0,0] or trim.findtext("inertial/mass")!="0.006":
        raise ValueError("Expected the original fixed 6 g aft trim")
    # Translate the complete fixed link, including its inertial origin and all
    # collision/visual geometry. The shell extends to -38 mm, the new trim to -37 mm.
    coords[0] = -.032
    pose.text = values(coords)
    return ET.tostring(root, encoding="utf-8")
