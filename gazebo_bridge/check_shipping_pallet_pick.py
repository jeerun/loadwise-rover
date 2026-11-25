"""Audit the intact orange rack, independently moving pallet and carton, and wheeled B4 pickup."""
import argparse
import base64
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import body,world as project
from gazebo_bridge.check_lift_cycle import matches
from gazebo_bridge.check_shipping_mobile_pick import (
    CARTON, WHEELS, conjugate, multiply, source_shape, wheel_transport,
)
from gazebo_bridge.check_shipping_pick import (
    ROOT,bounds,check_pose,compressed,count_in,data_flag,digest,gap,motion_outcome,near,numbers,
    offset,read,require,static_support,union,vertices,
)
from gazebo_bridge.crossing_contacts import decode
from scripts.provenance import source_sha256

RAW=ROOT/"results/endurance-v2/shipping-pallet-pick"
MOBILE=ROOT/"results/endurance-v2/shipping-mobile-pick"
BOARD="donor::shelf::board_L1"
DECK="pallet::load::deck"
RUNNERS={"pallet::load::runner_"+k for k in ("left","center","right")}


def centered(bound):
    return [(a+b)/2 for a,b in bound]


def world_geometry(scene,stock,all_stock,p,g,present):
    """The original photographed rack has full-length boards; check every tier, beam and neighbor."""
    from gazebo_bridge.shipping_mobile_world import world as previous_world
    old=ET.fromstring(previous_world(.001,"east")).find("world")
    inherited=source_shape(old,next(s for s in all_stock if s["id"]=="F-N1-L1-B5"))
    for name in ("rover","ground"):
        a=old.find("model[@name='"+name+"']");b=scene.find("model[@name='"+name+"']")
        if name=="rover":
            a.find("pose").text=b.findtext("pose")
            require(numbers(b.findtext("pose"))[:2]==p["start_xy_m"],"B4 prealigned forklift spawn")
            # Sensors change observation, while existing wheels, masses, and actuator limits must still be identical.
            for node in (a,b):
                for link in node.findall("link"):
                    for sensor in link.findall("sensor"):link.remove(sensor)
                for setting in node.findall("allow_auto_disable"):node.remove(setting)
        require(ET.tostring(a)==ET.tostring(b),"Independent wheeled plant or ground has changed")
    dynamic={m.get("name"):m for m in scene.findall("model") if m.findtext("static","false") not in ("true","1")}
    require(set(dynamic)==({"rover","selected_carton","pallet"} if present else {"rover","selected_carton"}) and
            not scene.findall("joint"),"Unexpected fixed constraint or hidden body")
    fixed={m.get("name"):m for m in scene.findall("model") if m.get("name") not in dynamic}
    shelf=static_support(fixed["donor"]);rails=static_support(fixed["receiver"])
    site={f["id"]:f for f in read(ROOT/p["shipping_site"])["fixtures"]}
    canonical=site["f_rack_n1"];cx,cy=canonical["center_xy_m"];w,d,h=canonical["size_m"]
    def part(name,ctr,size):
        got=shelf[name]
        require(all(near(mid,c,1e-5) and near(hi-lo,sz,1e-5) for mid,(lo,hi),c,sz in
                    zip(centered(got),got,ctr,size,strict=True)),"Original rack geometry differs: "+name)
    for lev,z in enumerate((.24,1.41,2.61),1):
        part("board_L"+str(lev),[cx,cy,z+.076],[w-.14,d-.11,.040])
        for sign,side in ((-1,"front"),(1,"rear")):
            part(f"beam_{side}_L{lev}",[cx,cy+sign*(d/2-.053),z],[w,.085,.125])
    for i,sx in enumerate((-1,1)):
        for j,sy in enumerate((-1,1)):part(f"post_{i}_{j}",[cx+sx*(w/2-.06),cy+sy*(d/2-.04),h/2],[.095,.08,h])
    nearby=[s for s in all_stock if s["rack_id"]==canonical["id"] and s["id"]!=stock["id"]]
    require(len(nearby)==14,"Unexpected number of neighbors on original rack")
    for s in nearby:part("stock_"+s["id"].replace("-","_"),s["center_xyz_m"],s["size_m"])
    require(len(shelf)==3+6+4+len(nearby) and near(shelf["board_L1"][2][1],g["original_shelf_top_m"])
            and near(shelf["beam_front_L1"][2][1],g["original_front_beam_top_m"]),"Slotted or obstructed source board")
    for k in ("f_manifest","f_sort_bed"):
        model=fixed[k];center=offset(model);original=site[k]
        target=[a+b for a,b in zip(original["center_xy_m"],p["bench_delta_xy_m"] if k=="f_manifest" else [0.,0.])]
        require(math.dist(center[:2],target)<1e-5 and numbers(model.findtext("link/collision/geometry/box/size"))==original["size_m"],
                "Unreported change to the registered fixture "+k)
    require(p["bench_delta_xy_m"]==[0,-2.02],"B4 manifest-bench relocation")
    for name,node in dynamic.items():
        if name!="rover":
            require(len(node.findall("link"))==1 and not node.findall("joint") and not node.findall(".//plugin"),
                    "Pallet and carton must be independently free")
    c=dynamic["selected_carton"];link=c.find("link");coll=link.find("collision[@name='box']")
    boxdims=numbers(coll.findtext("geometry/box/size"));ctr=offset(c)
    require(len(link.findall("collision"))==1 and list(ctr[:2])==g["carton_survey_xy_m"] and
            math.dist(ctr[:2],stock["center_xyz_m"][:2])<1e-6 and boxdims==g["carton_survey_size_m"]==stock["size_m"] and
            not any(offset(link)) and not any(offset(coll)),"Carton address, geometry or origin")
    mass=float(link.findtext("inertial/mass"));require(near(mass,g["carton_mass_kg"]),"Carton mass assumption")
    for i,k in enumerate(("ixx","iyy","izz")):
        require(near(float(link.findtext("inertial/inertia/"+k)),mass/12*(boxdims[(i+1)%3]**2+boxdims[(i+2)%3]**2),
                     1e-6),"Real carton tensor")
    shape=dict(inherited,carton=vertices(coll),donor=shelf["board_L1"],rack=shelf,
               receiver=union([rails["edge_left"],rails["edge_right"]]),carton_center=ctr,
               board_top=shelf["board_L1"][2][1],pallet=None,neighbors=len(nearby))
    shape["masses"]={n:{l.get("name"):float(l.findtext("inertial/mass")) for l in v.findall("link")} for n,v in dynamic.items()}
    shape["carton_initial_bottom"]=ctr[2]-boxdims[2]/2
    if present:
        pallet=dynamic["pallet"];link=pallet.find("link");raw={x.get("name"):x for x in link.findall("collision")}
        require(set(raw)=={"deck","runner_left","runner_center","runner_right"} and not any(offset(link)) and
                near(float(link.findtext("inertial/mass")),g["pallet_mass_kg"]),"Loose pallet shapes and mass")
        parts={n:vertices(e) for n,e in raw.items()};pal=offset(pallet);local={n:bounds(v) for n,v in parts.items()}
        masses={k:(2.2 if k=="deck" else .6) for k in parts}
        centers={k:centered(v) for k,v in local.items()}
        com=[sum(centers[k][i]*m for k,m in masses.items())/sum(masses.values()) for i in range(3)]
        require(math.dist(com,offset(link.find("inertial"))[:3])<1e-6,"Pallet component center of mass")
        for i,j,key in ((0,0,"ixx"),(1,1,"iyy"),(2,2,"izz"),(0,1,"ixy"),(0,2,"ixz"),(1,2,"iyz")):
            value=0.
            for k,m in masses.items():
                extent=[hi-lo for lo,hi in local[k]];delta=[c-o for c,o in zip(centers[k],com)]
                value+=m*(sum(extent[a]**2/12+delta[a]**2 for a in range(3) if a!=i) if i==j else -delta[i]*delta[j])
            require(near(float(link.findtext("inertial/inertia/"+key)),value,1e-6),"Pallet component tensor "+key)
        require(math.dist(pal[:2],ctr[:2])<1e-8 and near(pal[2],shape["board_top"]+.001) and
                near(shape["carton_initial_bottom"],pal[2]+local["deck"][2][1]+.001) and
                near(local["deck"][2][1]-local["deck"][2][0],p["deck_thickness_m"]),"Starting support stack has wrong height")
        lanes=[(-max(v[1] for v in pts),-min(v[1] for v in pts)) for pts in shape["tines"]]
        for k in ("runner_left","runner_center","runner_right"):
            require(all(hi<=local[k][0][0] or lo>=local[k][0][1] for lo,hi in lanes) and
                    near(local[k][2][0],0.) and near(local[k][2][1],local["deck"][2][0]),"Tines must fit between physical runners")
        shape.update(pallet=parts,pallet_center=pal,aperture=local["deck"][2][0])
    else:
        require(math.dist(ctr,stock["center_xyz_m"])<1e-6,"Bare control moved the surveyed carton")
        shape["aperture"]=shape["carton_initial_bottom"]-shape["board_top"]
    return shape


def classify(pair,present,board=BOARD):
    if "ground::floor::ground" in pair:
        for k in WHEELS:
            if "rover::wheel_"+k+"::tire" in pair:return "wheel_"+k
    if pair=={CARTON,DECK}:return "carton_on_pallet"
    if not present and pair=={CARTON,board}:return "donor"
    if present:
        if (pair&RUNNERS) and board in pair:return "donor"
        for side in ("left","right"):
            if pair=={DECK,"rover::fork::tine_"+side}:return side
            if (pair&RUNNERS) and "receiver::shelf::edge_"+side in pair:return "receiver_"+side
    if CARTON in pair or DECK in pair or pair&RUNNERS or (
        any(n.startswith("rover::") for n in pair) and any(not n.startswith("rover::") for n in pair)):
        raise ValueError("Unexpected contact involving freight or truck: "+str(sorted(pair)))
    return None


def contact_stream(packets,present,board=BOARD):
    events=defaultdict(set);updates=[]
    for raw in packets:
        seen={}
        for item in decode(base64.b64decode(raw,validate=True)):
            if not item["points"]:continue
            label=classify({item[k]["name"] for k in ("collision1","collision2")},present,board)
            if not label:continue
            t=item["sim_s"];require(math.isfinite(t) and t>=0,"Bad solver time")
            events[label].add(round(t,8))
            key="receiver" if label.startswith("receiver_") else label;seen[key]=max(t,seen.get(key,-1.))
        updates.append(seen)
    events["receiver"]=events["receiver_left"]|events["receiver_right"]
    keys=["left","right","donor","receiver","receiver_left","receiver_right","carton_on_pallet",*("wheel_"+k for k in WHEELS)]
    return {k:sorted(events[k]) for k in keys},updates


def gravity_probe(g):
    directory=RAW/"free-drop";probe=read(directory/"receipt.json")
    scene=ET.fromstring((directory/"drop.sdf").read_bytes()).find("world")
    bodies={m.get("name"):m for m in scene.findall("model")}
    require(set(bodies)==set(probe["measured_vz_mps"])=={"pallet","selected_carton","implicit_reference"} and
            all(m.findtext("link/gravity")==("true" if k=="implicit_reference" else "false") for k,m in bodies.items()) and
            probe["world_sha256"]==digest(directory/"drop.sdf") and near(probe["elapsed_s"],.1) and near(probe["step_s"],.001)
            and near(probe["gravity_mps2"],g) and near(probe["expected_vz_mps"],-g*.1) and
            all(near(v,-g*.1,1e-6) for v in probe["measured_vz_mps"].values()),"Independent implicit/explicit free fall calibration")
    return probe


def gravity_history(record,scene,shape,trial,g):
    bodies=record["bodies"]
    require(numbers(scene.findtext("gravity"))==[0.,0.,-g] and set(bodies)==set(shape["masses"])-{"rover"} and
            record["run_id"]==trial["run_id"] and record["step_s"]==trial["step_s"] and record["first_iteration"]==0 and
            record["last_iteration"]==trial["physics_steps"] and record["application_count"]==trial["physics_steps"]+1 and
            record["frame"]=="world force applied at link center of mass","Invalid free-body weight source or timing")
    for name,fields in bodies.items():
        model=scene.find(f"model[@name='{name}']");link=model.find("link")
        mass=next(iter(shape["masses"][name].values()))
        world_com=[p+l+c for p,l,c in zip(offset(model)[:3],offset(link)[:3],offset(link.find("inertial"))[:3])]
        require(link.findtext("gravity")=="false" and near(fields["mass_kg"],mass) and
                fields["world_force_n"]==[0.,0.,-mass*g] and math.dist(fields["initial_world_com_m"],world_com)<1e-5,
                "Free-body force differs from its uniform weight at center of mass: "+name)


def verify_case(folder,case,g,p,stock,survey,mobile_gates,mutate=None):
    from gazebo_bridge.shipping_pallet_world import world,registration
    from runtime.shipping_pallet import header
    tr=read(folder/"trial.json");kind=case["condition"];present=kind=="pallet";native=tr["mode"]=="QNX"
    file="native.json" if native else "controller.json"
    expected={"world.sdf","trace.csv","poses.json.gz","wire.json.gz","contact-packets.json.gz","actuation.json.gz","gravity.json",file}
    require(expected==set(tr["files"]) and all(digest(folder/n)==h for n,h in tr["files"].items()) and
            tr["schema"]=="loadwise-shipping-pallet-trial/1" and tr["engine"]=="Gazebo Sim 8 / DART" and
            tr["case"]==kind and tr["model_id"]==p["model_id"] and tr["slot"]==stock["id"]==g["slot"] and
            tr["acceptance_sha256"]==digest(RAW/"acceptance.json") and tr["plan_sha256"]==digest(RAW/"plan.json"),
            "Physical identities, registration or raw digest differ")
    src=tr["source_sha256_lf"];critical={"gazebo_bridge/shipping_pallet_pick.py","gazebo_bridge/shipping_pallet_world.py","gazebo_bridge/pallet_weight.py",
        "runtime/shipping_pallet.cpp","runtime/shipping_pallet.py","operator_ui/static/shipping_f_optics.js","sim/shipping_f.json"}
    require(critical.issubset(src) and all(source_sha256(ROOT/n)==h for n,h in src.items()),"Source identity")
    sdf=(folder/"world.sdf").read_bytes();model=hashlib.sha256(sdf).hexdigest()
    require(tr["world_sha256"]==model and sdf==world(tr["step_s"],kind),"SDF is not the archived registered configuration")
    scene=ET.fromstring(sdf).find("world")
    if mutate=="glued":
        weld=ET.SubElement(scene,"joint",name="latch",type="fixed")
        ET.SubElement(weld,"parent").text="rover::fork";ET.SubElement(weld,"child").text="pallet::load"
    if mutate=="cut":scene.find(".//collision[@name='board_L1']/geometry/box/size").text=".035 .70 .04"
    shape=world_geometry(scene,stock,survey,p,g,present)
    grav=read(folder/"gravity.json")
    if mutate=="push":grav["bodies"]["pallet"]["world_force_n"][1]=1
    gravity_history(grav,scene,shape,tr,p["gravity_mps2"])
    reg=tr["registration"]
    require(reg==registration(kind) and near(reg["channel_free_m"],shape["aperture"]) and
            near(reg["initial_carton_bottom_m"],shape["carton_initial_bottom"]) and
            set(tr["mass_readback_kg"])==set(shape["masses"]) and all(set(vals)==set(tr["mass_readback_kg"][n]) and
            all(near(tr["mass_readback_kg"][n][k],m) for k,m in vals.items()) for n,vals in shape["masses"].items()),
            "Generated, projected and Gazebo-imported plant properties disagree")
    identity=read(folder/file);build=identity["build"];inc,models=header();rid=tr["run_id"]
    require(identity["mode"]==tr["mode"] and identity["run_id"]==rid and identity["status"]=="complete" and
            identity["world_sha256"]==model and build["registrations"]==models and build["header_sha256"]==hashlib.sha256(inc).hexdigest() and
            build["source_sha256_lf"]==src["runtime/shipping_pallet.cpp"] and build["plan_sha256"]==tr["plan_sha256"] and
            any(v["case"]==kind and v["slot"]==stock["id"] and v["world_sha256"]==model for v in models) and
            identity["wrong_world_exit"]==6 and identity["ready"].split()[:4]==["LWPP1","READY",rid,model] and
            identity["end"]==f"LWPP1 END {rid} {tr['samples']}","Wrong binary registration/session")
    if native:
        from runtime.check_scout_arm import PROOF
        target=identity["guest_identity"]
        require(build["target"]=="QNX x86_64" and identity["guest_elf_sha256"]==build["elf_sha256"] and
                target["system"]=="QNX" and target["release"]=="8.0.0" and target["processor"]=="x86_64" and
                identity["proof_sha256"]==digest(PROOF) and identity["pid"]>1,"QNX guest verification")
    else:require(tr["mode"]=="HOST" and build["target"]=="host","Host calibration identity")
    return inspect_motion(folder,tr,identity,shape,p,stock,g,mobile_gates,present,mutate=mutate)


def inspect_motion(folder,tr,identity,shape,p,stock,g,mobile_gates,present,*,prefix="LWPP1",mutate=None,
                   level=1,sequence=("CHECK","PRELIFT","APPROACH","LIFT","CARRY","LOWER","WITHDRAW","STOW","PARKED"),
                   refusal=None,validate_stages=None):
    """Verify one unlatched pair against actual packets, both free poses and every applied wheel command."""
    rid,model,kind,build=tr["run_id"],tr["world_sha256"],tr["case"],identity["build"]
    wire=compressed(folder/"wire.json.gz");frames=compressed(folder/"poses.json.gz");applied=compressed(folder/"actuation.json.gz")
    packets=compressed(folder/"contact-packets.json.gz");contacts,updates=contact_stream(packets,present,"donor::shelf::board_L"+str(level))
    if mutate=="unsupported":contacts["carton_on_pallet"]=[]
    if mutate=="wheel":applied["rows"][100][2]+=.25
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as stream:trace=list(csv.DictReader(stream))
    dt=p["control_s"];step=tr["step_s"];stride=round(dt/step)
    require(tr["contact_packets"]==len(packets)<=tr["received_contact_packets"] and
            tr["samples"]==len(wire)==len(trace)==len(frames["frames"])==round(p["duration_s"]/dt) and
            tr["physics_steps"]==len(applied["rows"])==round(p["duration_s"]/step) and near(dt,tr["control_s"]) and
            near(dt/step,stride) and frames["run_id"]==rid and set(frames["link_order"])==set(shape["masses"]) and
            applied["columns"]==["iteration","source_seq",*("wheel_"+k+"_nm" for k in WHEELS),
                                  *("steer_"+k+"_nm" for k in WHEELS),"mast_force_n"],"Stream lengths or linker topology")
    epochs=[];phases=[];efforts=[(0.,0.)];pos=0;last=defaultdict(lambda:-1.);gaps=[];cartons=[];slides=[];yaws=[];tops=[]
    for n,(msg,frame,row) in enumerate(zip(wire,frames["frames"],trace,strict=True),1):
        t=frame["time_s"];pose=frame["poses"]
        require(n==msg["seq"]==frame["seq"]==int(row["seq"]) and near(t,dt*n) and near(t,float(row["time_s"])),"Actual sample clocks")
        truck=dict(zip(frames["link_order"]["rover"],pose["rover"],strict=True))
        bp,fp=truck["base"],truck["fork"];box=pose["selected_carton"][0];pal=pose["pallet"][0] if present else box
        for pt in [*truck.values(),box,pal]:check_pose(pt)
        carton=bounds(project(box,shape["carton"]));cartons.append(box);tops.append(carton[2][0])
        fork=[bounds(project(fp,points)) for points in shape["tines"]]
        if present:
            pal_bits={k:bounds(project(pal,pts)) for k,pts in shape["pallet"].items()};freight=union(pal_bits.values())
            underside=freight[2][0];contact_surface=pal_bits["deck"]
            relative=body(pal,[box[:3]])[0];slides.append(relative[:2]);q=multiply(conjugate(pal[3:]),box[3:])
            yaws.append(math.degrees(math.atan2(2*(q[3]*q[2]+q[0]*q[1]),1.-2*(q[1]**2+q[2]**2))))
            gaps.append(max(0.,carton[2][0]-pal_bits["deck"][2][1]))
        else:
            freight=contact_surface=carton;underside=carton[2][0]
        rot=[multiply(conjugate(truck["knuckle_"+k][3:]),truck["wheel_"+k][3:]) for k in WHEELS]
        epochs.append(dict(t=t,base=bp,load=pal,load_bounds=freight,bottom=underside,rot=rot,
            max_tine_gap=max(gap(bb,contact_surface) for bb in fork),min_tine_gap=min(gap(bb,freight) for bb in fork),
            min_tine_underlap_m=min(max(0.,min(bb[1][1],freight[1][1])-max(bb[1][0],freight[1][0])) for bb in fork),
            min_board_gap=min(gap(b,shape["donor"]) for b in fork),min_front_beam_gap=min(gap(b,shape["rack"]["beam_front_L"+str(level)]) for b in fork)))
        req=msg["request"].split();cmd=msg["command"].split()
        require(len(req)==25 and req[:4]==[prefix,rid,model,str(n)] and req[5]==row["slot"]==stock["id"] and near(float(req[4]),t)
                and len(cmd)==9 and cmd[:4]==[prefix,"C",rid,str(n)] and msg["host_roundtrip_ns"]>=0,"Wire world / slot / sample")
        a,b,c,w=bp[3:];yaw=math.atan2(2*(w*c+a*b),1-2*(b*b+c*c))
        metric=[shape["aperture"],bp[0],bp[1],float(row["forward_mps"]),yaw,body(bp,[fp[:3]])[0][2],
                float(row["mast_mps"]),box[0],box[1],underside]
        cols=["channel_free_m","base_x_m","base_y_m","forward_mps","yaw_rad","mast_m","mast_mps","box_x_m","box_y_m","pallet_bottom_m"]
        require(all(near(float(row[k]),v,1e-5) and near(float(text),v,1e-5) for k,text,v in zip(cols,req[6:16],metric,strict=True)) and
                near(float(row["box_z_m"]),box[2]) and all(near(float(req[j]),v,1e-5) and near(float(row[k]),v,1e-5) for j,k,v in
                    ((22,"pallet_x_m",pal[0]),(23,"pallet_y_m",pal[1]),(24,"box_bottom_m",carton[2][0]))),
                "Actual native observation differs from measured truck, carton or pallet pose")
        end=int(row["contact_packets_seen"]);require(pos<=end<=len(updates),"Contact packet chronology")
        for u in updates[pos:end]:
            for k,v in u.items():last[k]=max(last[k],v)
        pos=end
        def recent(k):
            return int(0<=round(t*1e9)-round(last[k]*1e9)<=round(p["contact_memory_s"]*1e9))
        require(all(str(recent(k))==req[j] and data_flag(row[k+"_contact"])==bool(recent(k))
                    for j,k in enumerate(("left","right","donor","receiver"),16)) and
                int(req[20])==int(row["wheel_mask"])==sum(recent("wheel_"+k)<<i for i,k in enumerate(WHEELS)) and
                int(req[21])==int(row["carton_on_pallet"])==recent("carton_on_pallet"),"Support chain or tire bits lack native solver input")
        gy,gz,drive,mast=map(float,cmd[5:])
        if validate_stages:
            epochs[-1].update(phase=cmd[4],mast=metric[5],tines=fork,carton_bounds=carton,
                              ground_wheels=int(req[20]).bit_count())
        require(cmd[4]==row["phase"] and all(near(v,float(row[k])) for v,k in zip((gy,gz,drive,mast),
                ("base_goal_y_m","mast_goal_m","drive_force_n","mast_force_n"),strict=True)) and
                abs(drive)<=p["brake_force_limit_n" if drive*metric[3]<0 else "drive_force_limit_n"]+1e-8 and
                abs(mast)<=p["mast_force_limit_n"]+1e-8,"Finite native actuator bounds")
        if not phases or phases[-1]!=cmd[4]:phases.append(cmd[4])
        efforts.append((drive,mast))
    impulse=[0.]*4
    for i,pk in enumerate(applied["rows"],1):
        it,seq=pk[:2];drive,mast=efforts[seq]
        require(i==it and seq==i//stride and len(pk)==11 and
                all(near(v,r*drive/4) for v,r in zip(pk[2:6],shape["radii"])) and
                all(math.isfinite(v) and abs(v)<=2.+1e-8 for v in pk[6:10]) and near(pk[-1],mast),"Wrong actual wheel / steering / lift effort")
        for j,v in enumerate(pk[2:6]):impulse[j]+=abs(v)*step
    setup=dict(center_xyz_m=shape["pallet_center"] if present else shape["carton_center"],
               bottom_m=shape["pallet_center"][2] if present else shape["carton_initial_bottom"])
    result=motion_outcome(epochs,shape,contacts,mobile_gates,setup,not present or bool(refusal))
    carton_travel=math.dist(cartons[0][:2],cartons[-1][:2])
    carton_step=max(math.dist(a[:3],b[:3]) for a,b in zip(cartons,cartons[1:]))
    require(carton_step<=mobile_gates["max_pose_step_m"] and min(e["min_board_gap"] for e in epochs)>0
            and min(e["min_front_beam_gap"] for e in epochs)>0,"Carton discontinuity or fork penetrated original rack")
    if refusal:
        require(phases==[refusal] and max(impulse)<1e-8 and carton_travel<=mobile_gates["max_denied_carton_shift_m"] and
                len(contacts["carton_on_pallet"])>=mobile_gates["min_timestamps_per_support"],"Unsubstantiated native hold")
    elif present:
        require(phases==list(sequence) and
                min(impulse)>=mobile_gates["min_torque_impulse_per_wheel_nm_s"] and shape["aperture"]>=g["min_free_pallet_pocket_m"],
                "Pallet admission or sequence")
        moving=wheel_transport(epochs,contacts,shape,mobile_gates)
        ta,tb=moving["loaded_interval_s"];history=[i for i,e in enumerate(epochs) if ta<=e["t"]<=tb]
        drift=max(math.dist(slides[0],loc) for loc in slides)
        yaw_delta=max(abs(math.remainder(y-yaws[0],360)) for y in yaws)
        require(drift<=g["max_carton_relative_pallet_xy_shift_m"] and yaw_delta<=g["max_carton_relative_pallet_yaw_deg"] and
                all(count_in(contacts["carton_on_pallet"],epochs[i]["t"]-mobile_gates["contact_association_window_s"],epochs[i]["t"])>0
                    and gaps[i]<=mobile_gates["max_terminal_surface_error_m"] for i in history) and
                math.dist(cartons[history[0]][:2],cartons[history[-1]][:2])>=g["min_two_tine_pallet_and_carton_carry_m"] and
                min(carton_travel,result["measured_horizontal_travel_m"])>=g["min_carton_and_pallet_horizontal_travel_m"],
                "No simultaneous measured carton-on-pallet-on-tines transport")
        terminal=[i for i,e in enumerate(epochs) if e["t"]>=epochs[-1]["t"]-g["min_terminal_window_s"]-1e-8]
        require(max(math.dist(cartons[i][:3],cartons[-1][:3]) for i in terminal)<=g["max_terminal_rest_drift_m"] and
                all(count_in(contacts["carton_on_pallet"],epochs[i]["t"]-mobile_gates["contact_association_window_s"],epochs[i]["t"])>0
                    for i in terminal) and count_in(contacts["carton_on_pallet"],0.,.30)>=5,"Carton support on loose pallet at rest")
        result.update(moving,pallet_horizontal_travel_m=result["measured_horizontal_travel_m"],pallet_mass_kg=g["pallet_mass_kg"],
                      peak_pallet_lift_m=max(e["bottom"] for e in epochs)-setup["bottom_m"],max_carton_slide_on_pallet_m=drift,
                      max_carton_relative_yaw_deg=yaw_delta,pallet_final_link_xyz_m=epochs[-1]["load"][:3])
    else:
        require(phases==["CLEARANCE_HOLD"] and max(impulse)<=1e-8 and not contacts["carton_on_pallet"] and
                shape["aperture"]<g["min_free_pallet_pocket_m"],"Bare B4 must refuse without rolling or inferred pallet support")
    if validate_stages:result.update(validate_stages(epochs,shape,contacts))
    return dict(result,run_id=rid,mode=tr["mode"],case=kind,slot=stock["id"],world_sha256=model,control_elf_sha256=build["elf_sha256"],
                phases=phases,samples=len(wire),step_s=step,physics_steps=tr["physics_steps"],carton_mass_kg=g["carton_mass_kg"],
                board_neighbor_count=shape["neighbors"],original_board_top_m=shape["board_top"],source_bottom_m=shape["carton_initial_bottom"],
                difference_from_bare_survey_m=shape["carton_initial_bottom"]-stock["bottom_m"],measured_horizontal_travel_m=carton_travel,
                channel_clearance_m=shape["aperture"],peak_carton_lift_m=max(tops)-shape["carton_initial_bottom"],max_carton_step_m=carton_step,
                min_sampled_tine_to_board_m=min(e["min_board_gap"] for e in epochs),
                min_sampled_tine_to_beam_m=min(e["min_front_beam_gap"] for e in epochs),
                initial_center_m=cartons[0][:3],final_center_m=cartons[-1][:3],
                wheel_absolute_torque_impulse_nm_s=dict(zip(WHEELS,impulse)))


def run(only=None,folder=None):
    g=read(RAW/"acceptance.json");p=read(RAW/"plan.json");base=read(MOBILE/"acceptance.json")
    require(digest(MOBILE/"acceptance.json")==g["mobile_thresholds_sha256"],"Changed mobile thresholds")
    survey=read(ROOT/g["inventory"])["slots"];stock=next(s for s in survey if s["id"]==g["slot"])
    cases={k:verify_case(folder or RAW/k,condition,g,p,stock,survey,base) for k,condition in g["cases"].items() if not only or k==only}
    if only:return cases[only]
    a,b,f=cases["native"],cases["native-bare"],cases["host-fine"]
    require(len({r["run_id"] for r in cases.values()})==len({r["world_sha256"] for r in cases.values()})==3 and
            a["control_elf_sha256"]==b["control_elf_sha256"] and a["mode"]==b["mode"]=="QNX" and
            f["mode"]=="HOST" and f["step_s"]<a["step_s"]==b["step_s"],"Model, trial or target independence")
    controls={"glued":"Unexpected fixed constraint","cut":"Original rack geometry differs","push":"Free-body force differs",
              "unsupported":"No simultaneous measured","wheel":"Wrong actual wheel"}
    for change,message in controls.items():
        try:verify_case(RAW/"native",g["cases"]["native"],g,p,stock,survey,base,change)
        except ValueError as err:require(message in str(err),"Negative control failed for unrelated reason: "+str(err))
        else:raise ValueError("Negative control failed to reject "+change)
    return dict(schema="loadwise-shipping-pallet-audit/1",plan_sha256=digest(RAW/"plan.json"),negative_controls=list(controls),
                free_drop=gravity_probe(p["gravity_mps2"]),
                acceptance_sha256=digest(RAW/"acceptance.json"),cases=cases,
                finer_carton_center_difference_m=math.dist(a["final_center_m"],f["final_center_m"]),
                finer_pallet_center_difference_m=math.dist(a["pallet_final_link_xyz_m"],f["pallet_final_link_xyz_m"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);opt=parser.add_mutually_exclusive_group(required=True)
    opt.add_argument("--case",choices=["native","native-bare","host-fine"]);opt.add_argument("--check",action="store_true")
    opt.add_argument("--write",action="store_true");parser.add_argument("--folder",type=Path)
    args=parser.parse_args()
    if args.folder and not args.case:parser.error("--folder requires --case")
    report=run(args.case,args.folder)
    if args.case:print(json.dumps(report,indent=2))
    else:
        output=RAW/"report.json"
        if args.write:output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
        else:require(matches(report,read(output)),"Archived pallet summary disagrees with physical contacts or motion")
        for k,r in report["cases"].items():print(k,r["run_id"],r["slot"],r["phases"][-1],f"{r['measured_horizontal_travel_m']:.4f} m")
