"""Compute mass properties and quasistatic acceleration margins from the matrix truck SDF."""
import argparse
import json
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_matrix_world import RESULTS, plan, registration, world
from sim.gazebo_world import shift_term


def vector(node):
    return list(map(float,(node.text if node is not None else "0 0 0 0 0 0").split()))


def body(link,offset,transverse=False):
    inertial=link.find("inertial")
    mass=float(inertial.findtext("mass"))
    local=vector(link.find("pose"))
    offset_com=vector(inertial.find("pose"))
    xyz=[local[i]+offset_com[i] for i in range(3)]
    tensor=[[float(inertial.findtext("inertia/i"+"".join(sorted((a,b)))))
             for b in "xyz"] for a in "xyz"]
    if transverse:
        # Parcel and pallet link axes match the site. The truck faces +Y.
        xyz=[xyz[1],-xyz[0],xyz[2]]
        perm=(1,0,2)
        sign=(1,-1,1)
        tensor=[[sign[i]*sign[j]*tensor[perm[i]][perm[j]] for j in range(3)] for i in range(3)]
    return mass,[xyz[i]+offset[i] for i in range(3)],tensor


def evaluate(slot):
    p=plan()
    r=registration(slot)
    root=ET.fromstring(world(.001,slot))
    rover=root.find("world/model[@name='rover']")
    lifted=r["carry_mast_m"]
    parts=[]
    for link in rover.findall("link"):
        parts.append(body(link,[0,0,lifted if link.get("name")=="fork" else 0]))
    tine=rover.find("link[@name='fork']/collision[@name='tine_left']")
    tine_top=vector(tine.find("pose"))[2]+vector(tine.find("geometry/box/size"))[2]/2
    pallet_z=lifted+tine_top-p["runner_height_m"]
    cargo_x=r["carton_center_m"][1]-p["pickup_base_y_m"]
    pallet=root.find("world/model[@name='pallet']/link")
    carton=root.find("world/model[@name='selected_carton']/link")
    parts.append(body(pallet,[cargo_x,0,pallet_z],True))
    parts.append(body(carton,[cargo_x,0,pallet_z+p["runner_height_m"]+
                            p["deck_thickness_m"]+r["carton_size_m"][2]/2],True))
    mass=sum(v[0] for v in parts)
    com=[sum(m*c[i] for m,c,_ in parts)/mass for i in range(3)]
    tensor=[[sum(t[i][j]+m*shift_term([c[k]-com[k] for k in range(3)],i,j)
                 for m,c,t in parts) for j in range(3)] for i in range(3)]
    # Sylvester's criterion and the diagonal rigid-body triangle inequalities.
    a,b,c=tensor[0]
    _,d,e=tensor[1]
    _,_,f=tensor[2]
    if min(a,a*d-b*b,a*d*f+2*b*c*e-a*e*e-d*c*c-f*b*b,
           a+d-f,a+f-d,d+f-a)<=0:
        raise ValueError(f"Invalid assembled inertia at {slot}")
    supports=[vector(rover.find(f"link[@name='wheel_{tag}']/pose"))[:3] for tag in ("fl","fr","rl","rr")]
    margins=[max(v[0] for v in supports)-com[0],com[0]-min(v[0] for v in supports),
             min(abs(v[1]-com[1]) for v in supports)]
    return dict(slot=slot,loaded_mass_kg=mass,loaded_com_m=com,loaded_inertia_kg_m2=tensor,
                support_centers_m=supports,max_carry_mast_m=lifted,
                forward_rear_lateral_tip_acceleration_mps2=[v*p["gravity_mps2"]/com[2] for v in margins],
                drive_acceleration_bound_mps2=p["drive_force_limit_n"]/mass,
                braking_acceleration_bound_mps2=p["brake_force_limit_n"]/mass,
                per_wheel_drive_torque_limit_nm=p["drive_force_limit_n"]*p["wheel_radius_m"]/4,
                per_wheel_brake_torque_limit_nm=p["brake_force_limit_n"]*p["wheel_radius_m"]/4)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    opt=cli.parse_args()
    payload=dict(schema="loadwise-shipping-matrix-mechanics/1",frame="truck X forward, Y left, Z up",
                 assumption="Static analysis at raised pickup with the level, centered pallet deck contacting the tines. Friction, settling, tipping and drive outcomes are measured separately in Gazebo.",
                 cases=[evaluate(s) for s in plan()["conditions"]])
    path=RESULTS/"mechanics.json"
    data=(json.dumps(payload,indent=2,allow_nan=False)+"\n").encode()
    if opt.check:
        if path.read_bytes()!=data:
            raise ValueError("Recorded mass calculation differs")
    else:
        path.write_bytes(data)
    print("Checked",len(payload["cases"]),"surveyed loaded inertia calculations")


if __name__=="__main__":
    main()
