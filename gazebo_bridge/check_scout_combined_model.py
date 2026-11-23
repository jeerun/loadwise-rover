"""Check the integrated SDF before a Gazebo run. Execute as a module from the repository root."""
import hashlib
import math
from xml.etree import ElementTree as ET

from gazebo_bridge.scout_combined_model import combined_world, hinge_effort
from gazebo_bridge.scout_combined_flush import combined_world_flush_trim
from sim.scout_floor_handling import handling_world
from sim.scout_floor_scene import scene_from_world
from sim.scout_scale import set_payload_mass


def numbers(text):
    return tuple(map(float,text.split()))


def limits(node):
    return numbers(node.findtext("pose"))[:3], numbers(node.findtext("geometry/box/size"))


def check(step, grams):
    sdf = combined_world(step,grams)
    root = ET.fromstring(sdf)
    original = ET.fromstring(set_payload_mass(handling_world(step),grams))
    previous = original.find("world/model[@name='balance_scout']")
    scout = root.find("world/model[@name='balance_scout']")
    assert previous.findtext("pose") == scout.findtext("pose")
    assert all(ET.tostring(scout.find(f"joint[@name='{j.get('name')}']")) == ET.tostring(j)
               for j in previous.findall("joint"))
    for link in previous.findall("link"):
        new_link = scout.find(f"link[@name='{link.get('name')}']")
        for tag in ("collision","visual","inertial"):
            assert [ET.tostring(e) for e in link.findall(tag)] == [ET.tostring(e) for e in new_link.findall(tag)]
    assert len(scout.findall("link")) == len(previous.findall("link"))+4
    assert len(scout.findall("joint")) == len(previous.findall("joint"))+4
    world_links = scene_from_world(sdf)["links"]
    assert len(world_links) == 25
    assert len({l["name"] for l in world_links}) == len(world_links)
    wheel = scout.find("link[@name='left']")
    tire_y = abs(numbers(wheel.findtext("pose"))[1])
    tire_r = float(wheel.findtext("collision/geometry/sphere/radius"))
    floor = root.find("world/model[@name='ground']/link/collision")
    p,d = limits(floor)
    floor_z = p[2]+d[2]/2
    table = root.find("world/model[@name='source_table']/link")
    p,d = limits(table.find("collision[@name='bracket']"))
    bracket_bottom = numbers(table.findtext("pose"))[2]+p[2]-d[2]/2
    housing = root.find("world/model[@name='north_wall']/link/collision")
    p,d = limits(housing)
    gate_edge = abs(p[1])-d[1]/2
    for side in ("left","right"):
        hinge = scout.find(f"joint[@name='{side}_hinge']")
        assert hinge.get("type") == "revolute"
        assert numbers(hinge.findtext("axis/xyz")) == (0.,1.,0.)
        assert float(hinge.findtext("axis/limit/effort")) == .12
        leg = scout.find(f"link[@name='{side}_lever']")
        foot = leg.find("collision[@name='pad']")
        y,z = numbers(leg.findtext("pose"))[1:3]
        radius = float(foot.findtext("geometry/sphere/radius"))
        max_lever_half_width = max(numbers(leg.findtext("collision[@name='beam']/geometry/box/size"))[0]/2, radius)
        assert gate_edge-abs(y)-max_lever_half_width > .040
        assert abs(y)-max_lever_half_width-tire_y-tire_r > .004
        top = floor_z+tire_r+z+numbers(foot.findtext("pose"))[2]+radius
        assert bracket_bottom-top > .002
        mount = scout.find(f"link[@name='{side}_mount']")
        assert float(mount.findtext("inertial/mass")) > .002
        for c in mount.findall("collision"):
            pos,size = limits(c)
            assert abs(pos[1])-size[1]/2>tire_y+tire_r or pos[2]-size[2]/2>tire_r
            visual = mount.find(f"visual[@name='{c.get('name')}']")
            assert limits(visual) == (pos,size)
        assert leg.findtext("sensor/contact/collision") == "pad"
    assert scout.findtext("link[@name='body']/sensor/contact/collision") == "shell"
    assert float(root.findtext("world/model[@name='specimen']/link/inertial/mass")) == grams/1000
    revised = ET.fromstring(combined_world_flush_trim(step,grams))
    trim_pose = "world/model[@name='balance_scout']/link[@name='trim']/pose"
    assert numbers(revised.findtext(trim_pose)) == (-.032,0,.033,0,0,0)
    rear_x = numbers(revised.findtext(trim_pose))[0]-.005
    shell_rear_x = -.5*numbers(scout.findtext("link[@name='body']/collision/geometry/box/size"))[0]
    assert math.isclose(rear_x-shell_rear_x,.001)
    revised.find(trim_pose).text = root.findtext(trim_pose)
    assert ET.tostring(revised) == ET.tostring(root)
    return hashlib.sha256(sdf).hexdigest()


if __name__ == "__main__":
    assert math.isclose(hinge_effort(.2,.1,.3),.02095)
    assert hinge_effort(2,-1,0)==.12 and hinge_effort(-2,1,0)==-.12
    for mass in (2,4,8):
        for dt in (.001,.002):
            print(f"{mass} g / {dt*1000:g} ms / {check(dt,mass)}")
