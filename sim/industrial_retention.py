"""Transport cradle, deployable ground-contact struts and a guided crash cart on the v1 manipulator."""
import json
import xml.etree.ElementTree as ET

from sim import scout_industrial_pickup as rig
from sim.balancing_scout import add_shape
from sim.gazebo_world import inertial
from sim.scout_world import box, contact_sensor, diagonal, sphere

MODEL="industrial-scout-retention-v1"
DEST=rig.ROOT/"results/industrial-retention"
CENTER=(-.045,0.,.414)
INSIDE=(.151,.1435,.114)
LENGTH=.430
LEVER_MASS=1.55
PAD=.026
HINGE_NM=145.
CART_KG=32.
CART_X=.94
DURATION=15.
GATE=dict(min_fall_deg=75.,min_settled_s=.16,settled_rate_radps=.22,max_case_envelope_excursion_m=.003,
          minimum_case_floor_clearance_m=.005,final_window_s=.60,upright_deg=4.,max_terminal_speed_mps=.07,
          max_folded_angle_rad=.09,min_unsupported_pad_height_m=.02,min_tyre_contact_fraction=.85,
          minimum_preimpact_speed_mps=.45,required_impact_pair="cart nose / machine body",
          repeat_max_recovery_time_delta_s=.7,repeat_peak_angle_delta_deg=3.)


def plan():
    return dict(schema="loadwise-industrial-retention-plan/1",model=MODEL,parent=rig.MODEL,free_case_kg=1.,
                robot_initial_pose="upright, powered balance",scope="Backward longitudinal collision on flat ground, case stowed in a separate transport cradle.",
                case_size_m=rig.CASE_SIZE,pocket_center_axle_local_m=CENTER,pocket_internal_subspace_m=INSIDE,
                crash_cart_mass_kg=CART_KG,cart_start_x_m=CART_X,launcher_peak_force_n=240.,logic="A rapid axle acceleration trips balance until fallen posture settles. No wrench is applied to the robot.",
                arms="Open empty gripping arms hold their neutral angles. Two separate finite torque struts push on the ground.",
                steps_s=[.001,.0005],horizon_s=DURATION,gate=GATE,
                independent_controls=["closed retainer, inactive recovery","open aft retainer, active recovery"])


def model_joint(parent,name,kind,anchor,child,axis,low,high,effort,damping):
    joint=ET.SubElement(parent,"joint",name=name,type=kind)
    ET.SubElement(joint,"parent").text=anchor
    ET.SubElement(joint,"child").text=child
    a=ET.SubElement(joint,"axis");ET.SubElement(a,"xyz").text=axis
    lim=ET.SubElement(a,"limit")
    for field,val in (("lower",low),("upper",high),("effort",effort)):
        ET.SubElement(lim,field).text=str(val)
    ET.SubElement(ET.SubElement(a,"dynamics"),"damping").text=str(damping)


def make_world(step,keeper="closed"):
    if keeper not in ("closed","open","contact-ablation"):raise ValueError("Choose a registered keeper variant")
    root=ET.fromstring(rig.make_world(step))
    scene=root.find("world");scene.set("name","industrial_retention")
    scene.remove(scene.find("model[@name='source_table']"))
    robot=scene.find("model[@name='balance_scout']")
    body=robot.find("link[@name='body']")
    floor=scene.find("model[@name='ground']/link")
    contact_sensor(floor,"ground")
    cx,cy,cz=CENTER;w,l,h=INSIDE;th=.009
    panels=[
        ("keeper_floor",.34,(cx,cy,cz-(h+th)/2),(w+2*th,l+2*th,th)),
        ("keeper_front",.22,(cx+(w+th)/2,cy,cz),(th,l+2*th,h)),
        ("keeper_aft",.22,(cx-(w+th)/2,cy,cz),(th,l+2*th,h)),
        ("keeper_left",.18,(cx,cy+(l+th)/2,cz),(w,th,h)),
        ("keeper_right",.18,(cx,cy-(l+th)/2,cz),(w,th,h)),
        ("keeper_forward_band",.08,(cx+.047,cy,cz+(h+th)/2),(.024,l+2*th,th)),
        ("keeper_aft_band",.08,(cx-.047,cy,cz+(h+th)/2),(.024,l+2*th,th))]
    if keeper=="open":panels=[p for p in panels if p[0]!="keeper_aft"]
    for name,mass,p,dim in panels:
        # The diagnostic isolates aft contact at identical mass/COM/tensor.
        # It is a simulation ablation, separate from physically removing the wall.
        if keeper!="contact-ablation" or name!="keeper_aft":
            add_shape(body,name,box(dim),p,".31 .38 .40",.62)
    # Include actual removable hardware masses in the body's tensor.
    rig.inertia(body,*rig.box_group((*rig.CHASSIS,*panels)))
    for side,sign in (("left",1),("right",-1)):
        key=side+"_lever"
        link=ET.SubElement(robot,"link",name=key)
        ET.SubElement(link,"pose").text=rig.numbers([0.,sign*.413,.048,0.,0.,0.])
        ww=.045
        j=LEVER_MASS*(LENGTH**2+ww**2)/12
        link.append(ET.fromstring(inertial(LEVER_MASS,(0.,0.,LENGTH/2),
                                          diagonal(j,j,LEVER_MASS*ww**2/6))))
        add_shape(link,"strut",box((ww,.038,LENGTH)),(0.,0.,LENGTH/2),".28 .38 .43",.74)
        add_shape(link,"foot",sphere(PAD),(0.,0.,LENGTH),".075 .085 .093",.85)
        model_joint(robot,side+"_hinge","revolute","body",key,"0 1 0",-2.80,2.80,HINGE_NM,.6)
    pos_z=rig.values(robot.findtext("pose"))[2]
    specimen=scene.find("model[@name='specimen']/link")
    specimen.find("pose").text=rig.numbers([cx,cy,pos_z+cz-h/2+rig.CASE_SIZE[2]/2+.001,0.,0.,0.])
    trolley=ET.SubElement(scene,"model",name="impact_cart")
    link=ET.SubElement(trolley,"link",name="bumper_cart")
    ET.SubElement(link,"pose").text=rig.numbers([CART_X,0.,.385,0.,0.,0.])
    dim=(.26,.38,.13);mi=CART_KG
    link.append(ET.fromstring(inertial(mi,(0.,0.,0.),diagonal(*[mi*sum(dim[k]**2 for k in range(3) if k!=i)/12 for i in range(3)]))))
    add_shape(link,"carriage",box(dim),(0.,0.,0.),".22 .31 .34",.58)
    add_shape(link,"nose",box((.052,.345,.095)),(-.15,0.,0.),".89 .42 .10",.58)
    contact_sensor(link,"nose")
    model_joint(trolley,"launch_guide","prismatic","world","bumper_cart","1 0 0",-1.20,.15,240.,1.20)
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


if __name__=="__main__":
    DEST.mkdir(parents=True,exist_ok=True)
    (DEST/"plan.json").write_text(json.dumps(plan(),indent=2)+"\n",encoding="utf8",newline="\n")
