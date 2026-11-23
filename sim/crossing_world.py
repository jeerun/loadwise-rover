"""A force-driven guided cart moving perpendicular to the loaded fork vehicle."""
import xml.etree.ElementTree as ET

from sim.forklift_world import add_link, forklift_world
from sim.gazebo_world import shape

CART_X = 3.80
START_Y = -1.38
BODY = ("cart_body", 22., (.50, .72, .72), (0., 0., .48), ".79 .20 .12")


def crossing_world(step):
    sdf = ET.fromstring(forklift_world("high", step))
    world = sdf.find("world")
    ET.SubElement(world, "plugin", filename="gz-sim-contact-system", name="gz::sim::systems::Contact")
    model = ET.SubElement(world, "model", name="cross_cart")
    ET.SubElement(model, "pose").text = f"{CART_X} {START_Y} 0 0 0 0"
    link = add_link(model, "cart", (BODY,))
    # Wheel visuals are inside the declared footprint. The rail carries the trolley's weight.
    for i, (x, y) in enumerate(((-.16,-.24),(-.16,.24),(.16,-.24),(.16,.24))):
        pair = ET.fromstring("<pair>"+shape("cart_wheel_"+str(i), "<sphere><radius>.08</radius></sphere>",
                                            (x, y, .081), ".17 .20 .22")+"</pair>")
        link.append(pair.find("visual"))
    sensor = ET.SubElement(link, "sensor", name="cart_contact", type="contact")
    ET.SubElement(sensor, "always_on").text = "true"
    contact = ET.SubElement(sensor, "contact")
    ET.SubElement(contact, "collision").text = "cart_body"
    ET.SubElement(contact, "topic").text = "/loadwise/crossing/contact"
    rail = ET.SubElement(model, "joint", name="rail", type="prismatic")
    ET.SubElement(rail, "parent").text = "world"
    ET.SubElement(rail, "child").text = "cart"
    axis = ET.SubElement(rail, "axis")
    ET.SubElement(axis, "xyz").text = "0 1 0"
    limit = ET.SubElement(axis, "limit")
    for k,v in (("lower","-.02"),("upper","2.90"),("effort","120")):
        ET.SubElement(limit,k).text=v
    return ET.tostring(sdf, encoding="unicode")
