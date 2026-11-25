"""Two fixed 600 mm pick faces for the unmodified industrial shoulder Scout."""
import xml.etree.ElementTree as ET
from sim.scout_shoulder_v2 import make_world as pickup_world

MODEL="scout-industrial-shoulder-v2"
DESTINATION_X=-.515
DISTANCE=.820
PLAN={
    "schema":"loadwise-shoulder-transfer-plan/1","mass_kg":1.0,"station_top_m":.600,
    "source_center_x_m":.305,"receiver_center_x_m":DESTINATION_X,"station_spacing_m":DISTANCE,
    "wheel_travel_s":[7.5,13.5],"withdrawal_s":[22.,25.5],"withdrawal_m":.190,
    "lift_schedule_s":[3.1,6.9,15.,18.8],"grip_schedule_s":[.9,2.9,19.6,21.1],
    "transport_window_s":[8.,14.25],"terminal_window_s":[26.,27.],"duration_s":27.,
    "max_pitch_deg":12.,"max_wheel_radius_error_m":.005,"minimum_transport_clearance_m":.100,
    "minimum_contact_fraction":.95,"min_axle_travel_during_transport_m":.65,
    "minimum_case_travel_m":.65,"minimum_withdrawal_m":.13,"receiver_axial_tolerance_m":.18,
    "max_terminal_case_motion_m":.010,"receiver_selection":"receiver_table::receiver::support",
    "repeat_tolerance_m":.008,"timesteps_s":[.001,.0005],
    "modes":["opposed-grip","open-gripper"],"world_axis":"Travel along -X, body +X remains forward",
}


def world_sdf(step):
    original=pickup_world(step,PLAN["mass_kg"])
    tree=ET.fromstring(original)
    world=tree.find("world")
    world.set("name","shoulder_transfer")
    model=ET.SubElement(world,"model",name="receiver_table")
    ET.SubElement(model,"static").text="true"
    link=ET.SubElement(model,"link",name="receiver")
    ET.SubElement(link,"pose").text=f"{DESTINATION_X} 0 .5875 0 0 0"
    # The rear header carries a longitudinal spine inside the gap between
    # the two arms. Its posts are beyond the vehicle's full withdrawal stroke.
    parts=[
        ("support",(0,0,0),(.47,.060,.025)),("spine",(-.565,0,-.058),(.91,.052,.093)),
        ("head",(-.915,0,-.077),(.11,.65,.070)),
    ]
    for side in (-1,1):
        name="left" if side>0 else "right"
        parts.extend([(name+"_post",(-.915,side*.275,-.3175),(.077,.077,.508)),
                      (name+"_foot",(-.915,side*.275,-.575),(.138,.138,.025))])
    for name,location,size in parts:
        for tag in ("visual","collision"):
            part=ET.SubElement(link,tag,name=name)
            ET.SubElement(part,"pose").text=" ".join(map(str,(*location,0,0,0)))
            box=ET.SubElement(ET.SubElement(part,"geometry"),"box")
            ET.SubElement(box,"size").text=" ".join(map(str,size))
            if tag=="collision":
                ode=ET.SubElement(ET.SubElement(ET.SubElement(part,"surface"),"friction"),"ode")
                for axis in ("mu","mu2"):ET.SubElement(ode,axis).text=".80"
            else:
                ET.SubElement(ET.SubElement(part,"material"),"diffuse").text=".24 .38 .37 1"
    result=ET.tostring(tree,encoding="utf-8",xml_declaration=True)
    for name in ("balance_scout","specimen","source_table"):
        query=f"world/model[@name='{name}']"
        assert ET.tostring(ET.fromstring(result).find(query))==ET.tostring(ET.fromstring(original).find(query))
    return result
