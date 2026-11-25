"""Independent audit of a wheel-driven forklift moving a free surveyed Shipping F carton."""
import argparse
import base64
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import body, world as project
from gazebo_bridge.check_lift_cycle import matches
from gazebo_bridge.check_shipping_pick import (
    ROOT, bounds, check_pose, compressed, count_in, data_flag, digest, gap, motion_outcome,
    near, numbers, offset, read, require, static_support, union, vertices,
)
from gazebo_bridge.crossing_contacts import decode
from scripts.provenance import source_sha256

RESULTS=ROOT/"results/endurance-v2/shipping-mobile-pick"
GATES=RESULTS/"acceptance.json"
WHEELS=("fl","fr","rl","rr")
CARTON="selected_carton::parcel::box"


def conjugate(q):
    return [-q[0],-q[1],-q[2],q[3]]


def multiply(q,p):
    x,y,z,w=q
    a,b,c,d=p
    return [w*a+x*d+y*c-z*b,w*b-x*c+y*d+z*a,w*c+x*b-y*a+z*d,w*d-x*a-y*b-z*c]


def wheel_delta(previous,current):
    """Signed spin around the measured wheel's local revolute axis, without quaternion sign jumps."""
    q=multiply(conjugate(previous),current)
    if q[3]<0:q=[-v for v in q]
    return 2*math.atan2(q[1],q[3])


def source_shape(scene,stock):
    dynamic={m.get("name"):m for m in scene.findall("model") if m.findtext("static","false") not in ("true","1")}
    require(set(dynamic)=={"rover","selected_carton"} and not scene.findall("joint"),"Unexpected world constraint or dynamic model")
    load,truck=dynamic["selected_carton"],dynamic["rover"]
    require(len(load.findall("link"))==1 and not load.findall("joint") and not load.findall(".//plugin") and
            not truck.findall(".//plugin"),"Carton or truck is constrained by a plugin")
    link=load.find("link[@name='parcel']")
    box=link.find("collision[@name='box']")
    dims=numbers(box.findtext("geometry/box/size"))
    require(len(link.findall("collision"))==1 and not any(offset(box)) and
            all(near(a,b,1e-6) for a,b in zip(dims,stock["size_m"],strict=True)) and
            math.dist([a+b for a,b in zip(offset(load),offset(link))],stock["center_xyz_m"])<1e-6,
            "Free carton identity, optical size or absolute slot position")
    inertia=link.find("inertial");mass=float(inertia.findtext("mass"))
    require(near(mass,12.) and not any(offset(inertia)) and all(near(float(inertia.findtext("inertia/i"+axis+axis)),
            mass/12*(dims[(i+1)%3]**2+dims[(i+2)%3]**2),1e-6) for i,axis in enumerate("xyz")) and
            all(near(float(inertia.findtext("inertia/"+k)),0) for k in ("ixy","ixz","iyz")),"Free carton mass / inertia")
    require(not any(j.findtext("parent") in ("world","selected_carton") for j in truck.findall("joint")),
            "Truck must move freely on wheels")
    radii=[]
    for name in WHEELS:
        spin=truck.find("joint[@name='spin_"+name+"']")
        require(spin is not None and spin.get("type") in ("revolute","continuous") and
                spin.findtext("parent")=="knuckle_"+name and spin.findtext("child")=="wheel_"+name and
                numbers(spin.findtext("axis/xyz"))==[0.,1.,0.],"Driven wheel articulation")
        tire=truck.find("link[@name='wheel_"+name+"']/collision[@name='tire']/geometry")
        r=tire.findtext("sphere/radius") or tire.findtext("cylinder/radius")
        require(r is not None and float(r)>0,"Physical tire radius")
        radii.append(float(r))
    fork=truck.find("link[@name='fork']")
    tines=[vertices(fork.find("collision[@name='tine_"+side+"']")) for side in ("left","right")]
    mast=truck.find("joint[@name='lift']")
    require(mast is not None and mast.get("type")=="prismatic" and mast.findtext("child")=="fork" and
            numbers(mast.findtext("axis/xyz"))==[0.,0.,1.],"Finite mast assembly")
    effort=float(mast.findtext("axis/limit/effort"));stroke=float(mast.findtext("axis/limit/upper"))
    require(math.isfinite(effort) and effort>0 and 0<stroke<1.,"Bounded modeled mast")
    donor=static_support(scene.find("model[@name='donor']"))
    receiver=static_support(scene.find("model[@name='receiver']"))
    donor_boxes=[b for n,b in donor.items() if n=="flat" or n.startswith("strip_")]
    edges=[n for n in ("edge_left","edge_right") if n in receiver]
    require(donor_boxes and len(edges)==2,"Registered independent donor and receiver edges")
    sx,sy,_=stock["center_xyz_m"]
    fork_lanes=[(sx-max(pt[1] for pt in pts),sx-min(pt[1] for pt in pts)) for pts in tines]
    beneath=[b[2][1] for b in donor.values() if any(a<b[0][1] and z>b[0][0] for a,z in fork_lanes)]
    entry=stock["bottom_m"]-max(beneath)
    tyre_reach=max(abs(offset(truck.find("link[@name='wheel_"+tag+"']"))[1])+r for tag,r in zip(WHEELS,radii))
    half_width=max(tyre_reach,dims[0]/2)
    start_pose=numbers(truck.findtext("pose"))
    require(near(start_pose[0],sx,1e-6) and near(start_pose[5],math.pi/2,1e-6),"Truck not aligned to surveyed bay")
    fixtures={}
    for fixture in scene.findall("model"):
        link=fixture.find("link[@name='footprint']")
        if link is None:continue
        require(fixture.findtext("static")=="true","Movable obstruction")
        center=offset(fixture);parts=[bounds(project([*center,0,0,0,1],vertices(c))) for c in link.findall("collision")]
        bb=union(parts);fixtures[fixture.get("name")]=bb
    require(set(fixtures)=={"f_sort_bed","f_manifest"},"Missing surveyed approach obstacles")
    blocked_by={n:max(bb[0][0]-sx,sx-bb[0][1])-half_width for n,bb in fixtures.items() if
                bb[1][1]>=start_pose[1]-1. and bb[1][0]<=sy}
    require(blocked_by,"No relevant fixture in approach sweep")
    ground=scene.find("model[@name='ground']/link[@name='floor']/collision[@name='ground']")
    body_boxes={label:[vertices(c) for c in truck.find("link[@name='"+label+"']").findall("collision")]
                for label in ("base","mast_assembly","fork")}
    return dict(load=vertices(box),tines=tines,donor=union(donor_boxes),receiver=union([receiver[n] for n in edges]),
                radii=radii,mass=mass,mast_effort=effort,mast_stroke=stroke,aperture=entry,
                fork_max_top=stroke+min(max(v[2] for v in side) for side in tines),
                approach_gap=min(blocked_by.values()),obstacle_gaps=blocked_by,
                ground_top_m=max(p[2] for p in vertices(ground)),body_boxes=body_boxes,
                masses={m:{l.get("name"):float(l.findtext("inertial/mass")) for l in obj.findall("link")} for m,obj in dynamic.items()})


def history(packets):
    contacts=defaultdict(set)
    updates=[]
    for packet in packets:
        seen={}
        for item in decode(base64.b64decode(packet,validate=True)):
            if not item["points"]:continue
            pair={item["collision1"]["name"],item["collision2"]["name"]}
            t=item["sim_s"]
            require(math.isfinite(t) and t>=0.,"Solver contact timestamp")
            if CARTON in pair:
                name=(pair-{CARTON}).pop()
                if name in ("rover::fork::tine_left","rover::fork::tine_right"):label=name.split("_")[-1]
                elif name in ("receiver::shelf::edge_left","receiver::shelf::edge_right"):
                    label="receiver_"+name.split("_")[-1]
                elif name.startswith("donor::shelf::strip_") or name=="donor::shelf::flat":label="donor"
                else:raise ValueError("Free carton hit unexpected collision "+name)
            else:
                wheels=[k for k in WHEELS if "rover::wheel_"+k+"::tire" in pair]
                if any(n.startswith("ground::") for n in pair) and any(n.startswith("rover::") for n in pair):
                    require(wheels,"A non-wheel truck part scraped the floor")
                if not wheels:continue
                require(len(wheels)==1 and any(n.startswith("ground::") for n in pair),"Tire hit a fixture or second body")
                label="wheel_"+wheels[0]
            contacts[label].add(round(t,8))
            aggregate="receiver" if label.startswith("receiver_") else label
            seen[aggregate]=max(t,seen.get(aggregate,-1.))
        updates.append(seen)
    contacts["receiver"]=contacts["receiver_left"]|contacts["receiver_right"]
    return {k:sorted(contacts[k]) for k in ("donor","left","right","receiver","receiver_left","receiver_right",
                                             *("wheel_"+tag for tag in WHEELS))},updates


def wheel_transport(epochs,contacts,shape,gates):
    """Co-travel requires measured free cargo, two local tines and a rolling chassis in the same interval."""
    first_contact=min(t for k in ("left","right") for t in contacts[k])
    pre_contact=next(e for e in epochs if e["t"]>=first_contact)
    approach=math.dist(pre_contact["base"][:2],epochs[0]["base"][:2])
    require(approach>=gates["min_approach_before_tine_contact_m"],"No independently measured mobile approach")
    cumulative=[0.]*len(WHEELS);best=None;start=None
    for i,e in enumerate(epochs):
        if i:
            prev=epochs[i-1]
            for j,(a,b) in enumerate(zip(prev["rot"],e["rot"])):
                cumulative[j]+=wheel_delta(a,b)
        t=e["t"];lo=t-gates["contact_association_window_s"]
        on_wheels=sum(count_in(contacts["wheel_"+k],lo,t)>0 for k in WHEELS)
        supported=(all(count_in(contacts[k],lo,t)>0 for k in ("left","right"))
                   and not any(count_in(contacts[k],lo,t) for k in ("receiver","donor"))
                   and on_wheels>=gates["minimum_supported_drive_wheels"]
                   and e["bottom"]-shape["donor"][2][1]>=gates["min_lift_above_donor_m"]
                   and e["max_tine_gap"]<=gates["max_terminal_surface_error_m"])
        if not supported:
            start=None
            continue
        if start is None:start=(i,list(cumulative))
        j,begin=start;base=epochs[j]
        drive=math.dist(base["base"][:2],e["base"][:2])
        load=math.dist(base["load"][:2],e["load"][:2])
        if not best or min(drive,load)>best[0]:
            best=(min(drive,load),drive,load,[abs(a-b) for a,b in zip(cumulative,begin)],base["t"],t)
    require(best and best[1]>=gates["min_loaded_chassis_travel_m"] and best[2]>=gates["min_carried_travel_m"],
            "No substantial mobile carry on grounded tires and two contacting tines")
    _,drive,load,angles,ta,tb=best
    min_overlap=min(e["min_tine_underlap_m"] for e in epochs if ta<=e["t"]<=tb)
    ratios=[ang*r/drive for ang,r in zip(angles,shape["radii"])]
    good=[k for k,ang,ratio in zip(WHEELS,angles,ratios) if ang/(2*math.pi)>=gates["minimum_wheel_revolutions_per_rolling_wheel"] and
          gates["min_rolling_distance_ratio"]<=ratio<=gates["max_rolling_distance_ratio"]]
    require(len(good)>=gates["minimum_supported_drive_wheels"],"Wheel rotation did not account for chassis travel")
    release=max(t for k in ("left","right") for t in contacts[k])
    when=next(e for e in epochs if e["t"]>=release)
    withdraw=math.dist(when["base"][:2],epochs[-1]["base"][:2])
    require(withdraw>=gates["min_postrelease_chassis_travel_m"],"Truck did not withdraw after unloading")
    end=epochs[-1]["t"];terminal=end-gates["min_terminal_window_s"]
    for side in ("receiver_left","receiver_right"):
        require(count_in(contacts[side],terminal,end)>=gates["min_timestamps_per_support"],"Missing final receiver edge support")
    return dict(pre_contact_chassis_approach_m=approach,loaded_interval_s=[ta,tb],loaded_chassis_motion_m=drive,
                concurrent_carton_motion_m=load,minimum_loaded_longitudinal_tine_overlap_m=min_overlap,
                loaded_wheel_revolutions=dict(zip(WHEELS,(a/(2*math.pi) for a in angles))),
                loaded_roll_to_translation_ratio=dict(zip(WHEELS,ratios)),rolling_wheels=good,
                postrelease_chassis_withdrawal_m=withdraw)


def read_case(folder,condition,plan,stock):
    from gazebo_bridge.shipping_mobile_world import registration,world
    from runtime.shipping_mobile import header
    tr=read(folder/"trial.json");rid=tr["run_id"];native=tr["mode"]=="QNX"
    identity_name="native.json" if native else "controller.json"
    expected={"world.sdf",identity_name,"wire.json.gz","poses.json.gz","actuation.json.gz","contact-packets.json.gz","trace.csv"}
    require(set(tr["files"])==expected and all(digest(folder/n)==h for n,h in tr["files"].items()),"Raw artifact digest")
    require(tr["schema"]=="loadwise-shipping-mobile-trial/1" and tr["model_id"]==plan["model_id"] and
            tr["engine"]=="Gazebo Sim 8 / DART" and tr["case"]==condition["case"] and tr["slot"]==stock["id"]==condition["slot"] and
            tr["registration"]==registration(tr["case"]) and tr["plan_sha256"]==digest(RESULTS/"plan.json") and
            tr["acceptance_sha256"]==digest(GATES) and tr["slots_acceptance_sha256"]==digest(RESULTS/"slots-acceptance.json"),
            "Survey, frozen gates or case identity changed")
    sources=tr["source_sha256_lf"]
    require({"gazebo_bridge/shipping_mobile.py","gazebo_bridge/shipping_mobile_world.py","gazebo_bridge/crossing_contacts.py",
             "sim/forklift_world.py","runtime/shipping_mobile.cpp","runtime/shipping_mobile.py"}.issubset(sources) and
            all(source_sha256(ROOT/n)==sha for n,sha in sources.items()),"Unregistered source revision")
    sdf=(folder/"world.sdf").read_bytes()
    require(sdf==world(tr["step_s"],tr["case"]) and tr["world_sha256"]==digest(folder/"world.sdf"),"Generated and sampled world disagree")
    scene=ET.fromstring(sdf).find("world")
    shape=source_shape(scene,stock)
    reg=tr["registration"]
    require(near(float(scene.findtext("physics/max_step_size")),tr["step_s"]) and
            near(shape["aperture"],reg["channel_free_m"]) and near(shape["approach_gap"],reg["corridor_gap_m"]) and
            near(shape["fork_max_top"],plan["maximum_fork_top_m"]) and near(shape["mast_effort"],plan["mast_force_limit_n"]),
            "Independent physical clearance, stroke or limits differ from registered measurements")
    require(all(set(vals)==set(tr["mass_readback_kg"][model]) and all(near(m,tr["mass_readback_kg"][model][k])
            for k,m in vals.items()) for model,vals in shape["masses"].items()),"Imported mass and declared SDF disagree")
    identity=read(folder/identity_name);build=identity["build"];include,registry=header()
    require(identity["status"]=="complete" and identity["world_sha256"]==tr["world_sha256"] and identity["run_id"]==rid and
            identity["mode"]==tr["mode"] and identity["ready"].split()[:4]==["LWMP1","READY",rid,tr["world_sha256"]] and
            identity["wrong_world_exit"]==6 and identity["end"]==f"LWMP1 END {rid} {tr['samples']}" and
            build["header_sha256"]==hashlib.sha256(include).hexdigest() and build["registrations"]==registry and
            build["source_sha256_lf"]==source_sha256(ROOT/"runtime/shipping_mobile.cpp") and build["plan_sha256"]==tr["plan_sha256"] and
            any(r["world_sha256"]==tr["world_sha256"] and r["slot"]==stock["id"] and r["case"]==tr["case"] and
                near(r["step_s"],tr["step_s"]) for r in registry),"Controller registration and session boundaries")
    if native:
        from runtime.check_scout_arm import PROOF
        sys=identity["guest_identity"]
        require(build["target"]=="QNX x86_64" and sys["system"]=="QNX" and sys["release"]=="8.0.0" and
                sys["processor"]=="x86_64" and identity["pid"]>1 and identity["guest_elf_sha256"]==build["elf_sha256"] and
                identity["proof_sha256"]==digest(PROOF),"Guest binary and OS attestation")
    else:require(tr["mode"]=="HOST" and build["target"]=="host","Host-only calibration identity")
    frames=compressed(folder/"poses.json.gz");wire=compressed(folder/"wire.json.gz");applied=compressed(folder/"actuation.json.gz")
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as stream:trace=list(csv.DictReader(stream))
    packets=compressed(folder/"contact-packets.json.gz")
    contacts,updates=history(packets)
    columns=["iteration","source_seq",*("wheel_"+tag+"_nm" for tag in WHEELS),*("steer_"+tag+"_nm" for tag in WHEELS),"mast_force_n"]
    require(len(wire)==len(trace)==len(frames["frames"])==tr["samples"]==round(plan["duration_s"]/plan["control_s"]) and
            frames["run_id"]==rid and len(applied["rows"])==tr["physics_steps"]==round(plan["duration_s"]/tr["step_s"]) and
            applied["columns"]==columns and len(packets)==tr["contact_packets"]<=tr["received_contact_packets"],
            "Raw stream lengths and applied channel order")
    return dict(trial=tr,shape=shape,wire=wire,trace=trace,contacts=contacts,updates=updates,frames=frames,
                applied=applied["rows"],elf=build["elf_sha256"])


def inspect(data,condition,stock,plan,gates):
    tr,shape,contacts=data["trial"],data["shape"],data["contacts"]
    rid=tr["run_id"];dt=plan["control_s"];step=tr["step_s"]
    dt_ratio=round(dt/step)
    require(near(dt,tr["control_s"]) and near(dt/step,dt_ratio),"Actuator and observation clock")
    order=data["frames"]["link_order"]
    keys=order["rover"]
    require(set(keys)==set(shape["masses"]["rover"]) and order["selected_carton"]==["parcel"],"Recorded link ownership")
    phases=[];efforts=[(0.,0.)];epochs=[];idx=0;last=defaultdict(lambda:-1.)
    for n,(frame,row,msg) in enumerate(zip(data["frames"]["frames"],data["trace"],data["wire"],strict=True),1):
        t=frame["time_s"];poses=frame["poses"];parcel=poses["selected_carton"][0]
        require(n==frame["seq"]==int(row["seq"])==msg["seq"] and near(t,dt*n) and near(t,float(row["time_s"])),
                "Physical and native observation clocks differ")
        for p in [parcel,*poses["rover"]]:check_pose(p)
        links=dict(zip(keys,poses["rover"],strict=True));bp,fp=links["base"],links["fork"]
        bb=bounds(project(parcel,shape["load"]));tine_boxes=[bounds(project(fp,pts)) for pts in shape["tines"]]
        fg=[gap(bb,b) for b in tine_boxes]
        underlap=min(max(0.,min(bb[1][1],b[1][1])-max(bb[1][0],b[1][0])) for b in tine_boxes)
        floor_gaps={label:min(v[2] for pts in local for v in project(links[label],pts))-shape["ground_top_m"]
                    for label,local in shape["body_boxes"].items()}
        rot=[multiply(conjugate(links["knuckle_"+tag][3:]),links["wheel_"+tag][3:]) for tag in WHEELS]
        epochs.append(dict(t=t,base=bp,load=parcel,load_bounds=bb,bottom=bb[2][0],min_tine_gap=min(fg),max_tine_gap=max(fg),
                           min_tine_underlap_m=underlap,rot=rot,floor_gaps=floor_gaps))
        req,cmd=msg["request"].split(),msg["command"].split()
        require(len(req)==21 and len(cmd)==9 and req[:4]==["LWMP1",rid,tr["world_sha256"],str(n)] and
                cmd[:4]==["LWMP1","C",rid,str(n)] and near(float(req[4]),t) and req[5]==row["slot"]==stock["id"] and
                msg["host_roundtrip_ns"]>=0,"Row contains a command for another slot, time or run")
        aperture,x,y,speed,yaw,q,dq,bx,by,bottom=map(float,req[6:16])
        checkrow=("channel_free_m","base_x_m","base_y_m","forward_mps","yaw_rad","mast_m","mast_mps","box_x_m","box_y_m","box_bottom_m")
        require(all(near(float(row[k]),v) for k,v in zip(checkrow,map(float,req[6:16]),strict=True)) and
                near(aperture,shape["aperture"]) and near(bp[0],x) and near(bp[1],y) and near(parcel[0],bx) and
                near(parcel[1],by) and near(parcel[2],float(row["box_z_m"])) and near(bottom,bb[2][0],1e-5) and
                near(q,body(bp,[fp[:3]])[0][2],1e-5),"Simulator poses and registered native observations differ")
        a,b,c,w=bp[3:]
        require(near(yaw,math.atan2(2*(w*c+a*b),1-2*(b*b+c*c)),1e-6),"Truck orientation disagrees with claimed heading")
        upto=int(row["contact_packets_seen"])
        require(idx<=upto<=len(data["updates"]),"Contact feedback chronology")
        for delta in data["updates"][idx:upto]:
            for k,v in delta.items():last[k]=max(last[k],v)
        idx=upto
        def recent(k):
            age=round(t*1e9)-round(last[k]*1e9)
            return int(0<=age<=round(plan["contact_memory_s"]*1e9))
        labels=("left","right","donor","receiver")
        require(all(str(recent(k))==v and data_flag(row[k+"_contact"])==bool(recent(k)) for k,v in zip(labels,req[16:20])) and
                sum(recent("wheel_"+tag)<<j for j,tag in enumerate(WHEELS))==int(req[20])==int(row["wheel_mask"]),
                "Native support or tire bits lack their recorded contact evidence")
        gy,gz,drive,mast=map(float,cmd[5:])
        require(cmd[4]==row["phase"] and all(near(float(row[k]),v) for k,v in zip(("base_goal_y_m","mast_goal_m","drive_force_n","mast_force_n"),(gy,gz,drive,mast))) and
                abs(mast)<=shape["mast_effort"]+1e-8 and abs(drive)<=plan["brake_force_limit_n" if drive*speed<0 else "drive_force_limit_n"]+1e-8,
                "Actuator authorization / finite limits")
        if not phases or phases[-1]!=cmd[4]:phases.append(cmd[4])
        efforts.append((drive,mast))
    impulses=[0.]*4
    for n,packet in enumerate(data["applied"],1):
        it,seq=packet[:2];drive,mast=efforts[seq]
        require(it==n and seq==n//dt_ratio and len(packet)==11 and all(near(v,drive*r/4)
                for v,r in zip(packet[2:6],shape["radii"])) and all(math.isfinite(v) and abs(v)<=2.+1e-8 for v in packet[6:10]) and
                near(packet[10],mast),"Finite drive/steering/mast applied on each solver step")
        for j,v in enumerate(packet[2:6]):impulses[j]+=abs(v)*step
    refused=condition["endpoint"]!="placed"
    result=motion_outcome(epochs,shape,contacts,gates,stock,refused)
    if refused:
        require(phases in ([condition["endpoint"]],["CHECK",condition["endpoint"]]) and max(impulses)<=1e-8,
                "Denied mission moved under drive authority or QNX reported a different refusal")
        reasons={"CLEARANCE_HOLD":shape["aperture"]<plan["channel_min_m"],
                 "HEIGHT_HOLD":stock["bottom_m"]>shape["fork_max_top"],
                 "AISLE_HOLD":shape["approach_gap"]<plan["minimum_aisle_gap_m"]}
        require(reasons[condition["endpoint"]],"Refusal is not supported by the physical world")
    else:
        require(phases==["CHECK","PRELIFT","APPROACH","LIFT","CARRY","LOWER","WITHDRAW","STOW","PARKED"] and
                min(impulses)>=gates["min_torque_impulse_per_wheel_nm_s"],"Wheel-driven station sequence incomplete")
        result.update(wheel_transport(epochs,contacts,shape,gates))
    return dict(case=tr["case"],slot=stock["id"],run_id=rid,mode=tr["mode"],step_s=step,samples=len(epochs),
                physics_steps=tr["physics_steps"],contact_packets=tr["contact_packets"],world_sha256=tr["world_sha256"],
                control_elf_sha256=data["elf"],phases=phases,channel_clearance_m=shape["aperture"],
                static_corridor_gap_m=shape["approach_gap"],kinematic_maximum_fork_top_m=shape["fork_max_top"],
                source_bottom_m=stock["bottom_m"],source_dimensions_m=stock["size_m"],carton_mass_kg=shape["mass"],
                min_sampled_floor_clearance_m={k:min(e["floor_gaps"][k] for e in epochs) for k in shape["body_boxes"]},
                wheel_absolute_torque_impulse_nm_s=dict(zip(WHEELS,impulses)),**result)


def challenge(data,condition,stock,plan,gates):
    rejected={}
    def run(name,alter,restore):
        alter()
        try:
            inspect(data,condition,stock,plan,gates)
        except ValueError as exc:
            rejected[name]=str(exc)
        else:
            raise ValueError("Corrupted mobile evidence passed: "+name)
        finally:restore()
    def replace(name,row,key,value):
        original=row[key]
        run(name,lambda:row.__setitem__(key,value),lambda:row.__setitem__(key,original))
    replace("wrong wheel torque",data["applied"][1],2,data["applied"][1][2]+1.)
    msg=data["wire"][len(data["wire"])//2]
    replace("another address",msg,"request",msg["request"].replace(stock["id"],"wrong-slot"))
    replace("one receiving edge missing",data["contacts"],"receiver_right",[])
    # Freeze relative wheel spin but preserve every measured hub position and knuckle angle.
    order=data["frames"]["link_order"]["rover"];frozen=[]
    for frame in data["frames"]["frames"]:
        links=frame["poses"]["rover"]
        for tag in WHEELS:
            wheel=links[order.index("wheel_"+tag)]
            frozen.append((wheel,wheel[3:],links[order.index("knuckle_"+tag)][3:]))
    def turn(which):
        for row,original,without_spin in frozen:row[3:]=original if which else without_spin
    run("nonrotating tires",lambda:turn(False),lambda:turn(True))
    return rejected


def run(root,one=None,case_override=None):
    gates=read(GATES);roster=read(RESULTS/"slots-acceptance.json");plan=read(RESULTS/"plan.json")
    require(roster["physical_acceptance_sha256"]==digest(GATES),"Physical gates have changed since registration")
    stock={item["id"]:item for item in read(ROOT/gates["reference_stock"])["slots"]}
    result={}
    for name,condition in roster["cases"].items():
        if one and name!=one:continue
        cargo=stock[condition["slot"]]
        data=read_case(case_override or root/name,condition,plan,cargo)
        result[name]=inspect(data,condition,cargo,plan,gates)
        if name=="native" and not one:rejected=challenge(data,condition,cargo,plan,gates)
    if one:
        require(one in result,"Unknown registered case "+one)
        return result[one]
    baseline,fine=result["native"],result["host-fine"]
    require(len({r["run_id"] for r in result.values()})==len(result)==len({r["world_sha256"] for r in result.values()}) and
            len({r["control_elf_sha256"] for k,r in result.items() if k!="host-fine"})==1 and
            all(r["mode"]=="QNX" and r["step_s"]==baseline["step_s"] for k,r in result.items() if k!="host-fine") and
            fine["mode"]=="HOST" and fine["step_s"]<baseline["step_s"],"Independent run, model, step and controller identities")
    return dict(schema="loadwise-shipping-mobile-audit/1",plan_sha256=digest(RESULTS/"plan.json"),acceptance_sha256=digest(GATES),
                slots_acceptance_sha256=digest(RESULTS/"slots-acceptance.json"),cases=result,rejected_mutations=rejected,
                finer_b1=dict(native_step_s=baseline["step_s"],host_step_s=fine["step_s"],
                              terminal_center_difference_m=math.dist(baseline["final_center_m"],fine["final_center_m"]),
                              absolute_peak_lift_difference_m=abs(baseline["peak_bottom_above_nominal_donor_m"]-
                                                                   fine["peak_bottom_above_nominal_donor_m"])))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--case",help="Inspect one registered case")
    group.add_argument("--check",action="store_true")
    group.add_argument("--write",action="store_true")
    parser.add_argument("--folder",type=Path,help="Optional location of a single commissioning trial")
    args=parser.parse_args()
    if args.folder and not args.case:parser.error("--folder requires --case")
    report=run(RESULTS,args.case,args.folder)
    if args.case:print(json.dumps(report,indent=2))
    else:
        destination=RESULTS/"report.json"
        if args.write:
            destination.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
        else:require(matches(report,read(destination)),"Reconstructed and archived mobile audit differ")
        for k,r in report["cases"].items():
            print(k,r["run_id"],r["slot"],r["phases"][-1],f"{r['measured_horizontal_travel_m']:.4f} m",r["samples"],"native/host observations")
