"""Independently reconstruct whole-machine COM acceleration inside the contact-free interval."""
import argparse
import json
import math
import xml.etree.ElementTree as ET

from gazebo_bridge import industrial_linear_hop as hop


def inspect(folder):
    r=json.loads((folder/"receipt.json").read_bytes())
    frames=hop.files.load_rows(folder/"frames.ndjson.gz")
    controls=hop.files.load_rows(folder/"control.ndjson.gz")
    robot=ET.parse(folder/"world.sdf").find("world/model[@name='balance_scout']")
    properties={}
    for link in robot.findall("link"):
        inertia=link.find("inertial")
        center=[float(k) for k in inertia.findtext("pose","0 0 0 0 0 0").split()[:3]]
        properties[link.attrib["name"]]=(float(inertia.findtext("mass")),center)
    total=sum(m for m,_ in properties.values())
    if not math.isclose(total,r["mass_kg"],abs_tol=1e-9):
        raise ValueError("Articulated inertial masses disagree with the trial")
    heights=[]
    for f in frames:
        links=dict(zip(f["links"],f["poses"],strict=True))
        moment=0.
        for name,(mass,(cx,cy,cz)) in properties.items():
            _,_,z,x,y,q,w=links[name]
            moment+=mass*(z+2*(x*q-w*y)*cx+2*(y*q+w*x)*cy+(1-2*(x*x+y*y))*cz)
        heights.append((f["time_s"],moment/total))
    acc=[]
    for a,b,c in zip(heights,heights[1:],heights[2:]):
        if any(left<=a[0]<c[0]<=right for left,right in r["outcome"]["full_vehicle_airborne_intervals_s"]):
            dt=b[0]-a[0]
            if abs(c[0]-b[0]-dt)>1e-8:
                raise ValueError("Unequal time intervals in the measured poses")
            acc.append((c[1]-2*b[1]+a[1])/(dt*dt))
    dt=controls[1]["t"]-controls[0]["t"]
    return dict(run_id=r["run_id"],mass_kg=total,articulated_links=len(properties),
                com_height_rise_m=max(z for t,z in heights)-heights[0][1],
                foot_positive_shaft_work_j=sum(max(0.,p) for row in controls for p in row["mechanical_power_w"])*dt,
                airborne_second_differences_mps2=acc)


def report():
    folders=["active-1ms","active-0p5ms","off-1ms","native/motion"]
    cases={name:inspect(hop.DEST/name) for name in folders}
    for name,case in cases.items():
        values=case["airborne_second_differences_mps2"]
        if name=="off-1ms":
            if values:raise ValueError("Disabled negative control produced a reported airborne interval")
        elif len(values)<3 or any(abs(v+9.81)>.15 for v in values):
            raise ValueError("Whole-machine COM acceleration is inconsistent with gravity in flight")
    return dict(schema="loadwise-linear-foot-ballistics/1",
                method="Mass-weighted world positions of all 13 link inertia centers, centered 40 ms second differences wholly inside verified takeoff/landing.",
                interpretation="Clearance and center-of-mass rise are different measurements. Shaft work includes positive work before and after flight.",
                gravity_check_tolerance_mps2=.15,cases=cases)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    result=report()
    path=hop.DEST/"ballistics.json"
    if args.write:hop.files.write(path,result)
    else:
        archived=json.loads(path.read_bytes())
        for name,row in result["cases"].items():
            old=archived["cases"][name]
            if old.keys()!=row.keys():raise ValueError("Incomplete COM evidence")
            for key,val in row.items():
                if isinstance(val,list):
                    if len(val)!=len(old[key]) or any(abs(a-b)>1e-7 for a,b in zip(val,old[key],strict=True)):
                        raise ValueError("Changed measured in-flight acceleration")
                elif isinstance(val,float):
                    if abs(val-old[key])>1e-7:raise ValueError("Changed measured mass, work or COM")
                elif old[key]!=val:raise ValueError("Changed run identity")
    print(json.dumps(result))
