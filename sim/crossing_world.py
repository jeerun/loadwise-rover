"""A force-driven guided cart moving perpendicular to the loaded fork vehicle."""
import xml.etree.ElementTree as ET

from sim.forklift_world import add_link, forklift_world
from sim.gazebo_world import shape, values

CART_X = 3.80
START_Y = -1.38
BODY = ("cart_body", 22., (.50, .72, .72), (0., 0., .48), ".79 .20 .12")
SHUTTLE = ("cart_body", 48., (.58, .82, .50), (0., 0., .33), ".27 .33 .34")
ACTORS = {"cart": BODY, "shuttle": SHUTTLE}

def shuttle_visuals(link):
    """Original belt-deck shell in the same link frame as the rigid collision envelope."""
    link.remove(link.find("visual[@name='cart_body']"))
    def box(name, size, center, rgb):
        pair = "<pair>" + shape(name, f"<box><size>{values(size)}</size></box>", center, rgb) + "</pair>"
        link.append(ET.fromstring(pair).find("visual"))
    graphite, steel, amber = ".13 .16 .18", ".46 .52 .51", ".89 .56 .12"
    box("guide_base", (.44,.67,.10), (0,0,.13), graphite)
    box("equipment_case", (.54,.76,.265), (0,0,.3025), ".26 .34 .35")
    box("perimeter_bumper", (.58,.82,.055), (0,0,.225), graphite)
    box("belt_deck", (.55,.80,.08), (0,0,.475), steel)
    for side in (-1, 1):
        tag = "left" if side < 0 else "right"
        box("belt_"+tag, (.115,.755,.043), (side*.135,0,.5365), graphite)
        box("guide_"+tag, (.026,.79,.065), (side*.263,0,.5475), amber)
        box("side_service_"+tag, (.008,.42,.09), (side*.273,0,.37), steel)
        for k in range(7):
            box(f"vent_{tag}_{k}", (.010,.021,.052), (side*.277,(k-3)*.047,.37), graphite)
        for k in range(13):
            box(f"cleat_{tag}_{k}", (.110,.010,.008), (side*.135,(k-6)*.053,.562), ".25 .28 .28")
        box("window_"+tag, (.096,.012,.051), (side*.16,.384,.344), graphite)
        box("marker_"+tag, (.052,.014,.013), (side*.16,.385,.346), ".24 .77 .71")

def crossing_world(step, actor="cart"):
    sdf = ET.fromstring(forklift_world("high", step))
    world = sdf.find("world")
    ET.SubElement(world, "plugin", filename="gz-sim-contact-system", name="gz::sim::systems::Contact")
    model = ET.SubElement(world, "model", name="cross_cart")
    ET.SubElement(model, "pose").text = f"{CART_X} {START_Y} 0 0 0 0"
    link = add_link(model, "cart", (ACTORS[actor],))
    # Wheel visuals are inside the declared footprint. The rail carries the trolley's weight.
    if actor == "shuttle":
        shuttle_visuals(link)
    wheels = ((-.16,-.24),(-.16,.24),(.16,-.24),(.16,.24)) if actor == "cart" else ()
    for i, (x, y) in enumerate(wheels):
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
