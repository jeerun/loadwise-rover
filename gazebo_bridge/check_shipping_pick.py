"""Audit one Shipping F carton using solver contacts, free-body poses and recorded forces."""
import argparse
import base64
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import world as transform_points
from gazebo_bridge.check_lift_cycle import matches
from gazebo_bridge.crossing_contacts import decode
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/endurance-v2/shipping-pick"
GATES = RESULTS / "acceptance.json"
CARTON = "selected_carton::parcel::box"
TINES = ("station::fork::tine_left", "station::fork::tine_right")


def require(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def compressed(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def near(a, b, tolerance=1e-8):
    return math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tolerance


def numbers(value):
    return [float(n) for n in value.split()]


def offset(element):
    pose = element.find("pose")
    if pose is None:
        return (0., 0., 0.)
    require(not pose.get("relative_to"), "This verifier expects parent-frame SDF poses")
    data = numbers(pose.text)
    require(len(data) == 6 and data[3:] == [0., 0., 0.], "Rotated local SDF geometry requires an updated bounds check")
    return data[:3]


def vertices(box):
    x, y, z = offset(box)
    w, d, h = numbers(box.findtext("geometry/box/size"))
    return [(x+i*w/2, y+j*d/2, z+k*h/2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]


def bounds(points):
    return [(min(axis), max(axis)) for axis in zip(*points)]


def gap(a, b):
    # Separation of enclosing axis-aligned boxes is a lower bound on the real separation.
    return math.sqrt(sum(max(0., low_a-high_b, low_b-high_a)**2
                         for (low_a,high_a),(low_b,high_b) in zip(a,b)))


def union(parts):
    return [(min(lo for lo,_ in axis), max(hi for _,hi in axis)) for axis in zip(*parts)]


def static_support(model):
    require(model is not None and model.findtext("static") in ("true", "1"), "Expected a fixed workcell support")
    origin = offset(model)
    shelf = model.find("link[@name='shelf']")
    shift = [a+b for a,b in zip(origin,offset(shelf))]
    return {c.get("name"): bounds(transform_points([*shift,0.,0.,0.,1.], vertices(c)))
            for c in shelf.findall("collision")}


def check_world(sdf, stock, flat):
    scene = ET.fromstring(sdf).find("world")
    dynamics = {m.get("name"): m for m in scene.findall("model") if m.findtext("static","false") not in ("true","1")}
    require(set(dynamics) == {"station", "selected_carton"} and not scene.findall("joint"),
            "Unexpected dynamic bodies or a constraint between the carton and carrier")
    load = dynamics["selected_carton"]
    require(len(load.findall("link")) == 1 and not load.findall("joint") and not load.findall(".//plugin"),
            "Carton must be a single unconstrained body")
    link = load.find("link[@name='parcel']")
    collision = link.find("collision[@name='box']")
    require(collision is not None and len(link.findall("collision")) == 1 and not any(offset(collision)),
            "Independent centered carton contact geometry")
    dims = numbers(collision.findtext("geometry/box/size"))
    require(all(near(d, recorded, .00001) for d,recorded in zip(dims,stock["size_m"])) and len(dims) == 3,
            "Carton geometry differs from selected inventory")
    initial = [a+b for a,b in zip(offset(load), offset(link))]
    require(math.dist(initial,stock["center_xyz_m"]) < .00001, "Initial SDF pose differs from the photographed carton")
    inertia = link.find("inertial")
    m = float(inertia.findtext("mass"))
    require(near(m, 12.) and not any(offset(inertia)), "Free carton mass/center differs from declared assumption")
    for i,label in enumerate(("ixx","iyy","izz")):
        expected = m/12*(dims[(i+1)%3]**2 + dims[(i+2)%3]**2)
        require(near(float(inertia.findtext("inertia/"+label)),expected,1e-6), "Wrong carton inertia")
    for label in ("ixy","ixz","iyz"):
        require(near(float(inertia.findtext("inertia/"+label)),0.), "Wrong carton products of inertia")
    station = dynamics["station"]
    joints = [j for j in station.findall("joint") if j.get("type") != "fixed"]
    require(len(joints)==2 and all(j.get("type")=="prismatic" for j in joints), "Expected two force-driven guide axes")
    limits = {}
    for j in joints:
        xyz = numbers(j.findtext("axis/xyz"))
        require(xyz in ([0.,1.,0.], [0.,0.,1.]), "Unexpected driven axis")
        key = "reach" if xyz[1] else "mast"
        limits[key] = float(j.findtext("axis/limit/effort"))
    require(set(limits)=={"reach","mast"} and all(math.isfinite(v) and v>0 for v in limits.values()),"Unbounded actuator")
    geometry = [vertices(station.find("link[@name='fork']/collision[@name='"+s.split("::")[-1]+"']")) for s in TINES]
    donor = static_support(scene.find("model[@name='donor']"))
    receiver = static_support(scene.find("model[@name='receiver']"))
    strip_names={"strip_left","strip_mid","strip_right"}
    require(strip_names.issubset(receiver) and ("flat" in donor if flat else strip_names.issubset(donor)),
            "Donor and receiver collisions do not register the shelf configuration")
    selected_donor= [donor["flat"]] if flat else [donor[n] for n in sorted(strip_names)]
    selected_receiver=[receiver[n] for n in sorted(strip_names)]
    zero=offset(station)
    fork_origin=[a+b for a,b in zip(zero,offset(station.find("link[@name='fork']")))]
    tine_x=[bounds(transform_points([*fork_origin,0.,0.,0.,1.],points))[0] for points in geometry]
    obstructions=[b[2][1] for b in donor.values() if any(lo<b[0][1] and hi>b[0][0] for lo,hi in tine_x)]
    aperture=initial[2]-dims[2]/2-max(obstructions)
    return dict(load=vertices(collision),tines=geometry,donor=union(selected_donor),receiver=union(selected_receiver),
                limits=limits,mass_kg=m,aperture=aperture,fork_origin=fork_origin,
                step=float(scene.findtext("physics/max_step_size")))


def contact_history(packets):
    events = defaultdict(set)
    packet_updates=[]
    for raw in packets:
        updates={}
        for contact in decode(base64.b64decode(raw,validate=True)):
            if not contact["points"]:
                continue
            a,b = (contact[k]["name"] for k in ("collision1","collision2"))
            if CARTON not in (a,b):
                continue
            other = b if a==CARTON else a
            if other in TINES:
                label = "left" if other == TINES[0] else "right"
            elif other in {"donor::shelf::"+n for n in ("flat","strip_left","strip_mid","strip_right")}:
                label = "donor"
            elif other in {"receiver::shelf::"+n for n in ("strip_left","strip_mid","strip_right")}:
                label = "receiver"
            else:
                raise ValueError("Carton contacted an unexpected collision: "+other)
            require(math.isfinite(contact["sim_s"]) and contact["sim_s"]>=0,"Invalid positive solver contact time")
            events[label].add(round(contact["sim_s"],8))
            updates[label]=max(updates.get(label,-1.),contact["sim_s"])
        packet_updates.append(updates)
    return {k:sorted(events[k]) for k in ("left","right","donor","receiver")}, packet_updates


def count_in(times, first, last):
    return bisect_left(times,last+1e-8)-bisect_left(times,first-1e-8)


def check_pose(pose):
    require(len(pose)==7 and all(math.isfinite(v) for v in pose) and near(sum(q*q for q in pose[3:]),1.,1e-5),
            "Missing or invalid simulator pose")


def motion_outcome(epochs, shape, contact, gates, stock, flat):
    start, end = epochs[0], epochs[-1]
    x0, y0, z0 = stock["center_xyz_m"]
    heights = [e["bottom"] for e in epochs]
    initial = (x0,y0,z0)
    motion = [math.dist(e["load"][:3],initial) for e in epochs]
    require(motion[0] <= gates["initial_registration_tolerance_m"],"Carton started outside registered stock")
    max_step=max(math.dist(a["load"][:3],b["load"][:3]) for a,b in zip(epochs,epochs[1:]))
    require(max_step <= gates["max_pose_step_m"],"Free-body pose discontinuity")
    tilt=max(math.degrees(math.acos(max(-1.,min(1.,1.-2*(e["load"][3]**2+e["load"][4]**2))))) for e in epochs)
    require(tilt <= gates["max_transfer_roll_pitch_deg"],"Excessive carton tilt")
    first_fork=min((*contact["left"][:1],*contact["right"][:1],end["t"]))
    require(count_in(contact["donor"],0.,first_fork) >= gates["min_timestamps_per_support"],
            "No measured donor-only support before fork insertion")
    counts={k:len(v) for k,v in contact.items()}
    terminal_start=end["t"]-gates["min_terminal_window_s"]
    terminal=[e for e in epochs if e["t"]>=terminal_start-1e-8]
    require(len(terminal)>=2 and terminal[-1]["t"]-terminal[0]["t"] >= gates["min_terminal_window_s"]-1e-8,
            "Missing terminal stability window")
    drift = max(math.dist(e["load"][:3],terminal[0]["load"][:3]) for e in terminal)
    require(drift <= gates["max_terminal_center_drift_m"],"Terminal carton not settled")
    lift=max(heights)-stock["bottom_m"]
    xy=math.dist(start["load"][:2],end["load"][:2])
    base=dict(measured_horizontal_travel_m=xy,peak_bottom_above_nominal_donor_m=lift,peak_tilt_deg=tilt,
              max_carton_step_m=max_step,terminal_center_drift_m=drift,contact_times=counts,
              initial_center_m=start["load"][:3],final_center_m=end["load"][:3],terminal_bottom_m=end["bottom"],
              first_last_contact_s={name:[times[0],times[-1]] for name,times in contact.items() if times})
    if flat:
        require(max(motion)<=gates["max_denied_carton_shift_m"] and count_in(contact["donor"],terminal_start,end["t"])
                >=gates["min_timestamps_per_support"] and not any(contact[k] for k in ("receiver","left","right")),
                "Refused carton left donor or contacted fork/receiver")
        return dict(**base,transferred=False)
    require(lift>=gates["min_lift_above_donor_m"] and xy>=gates["min_horizontal_travel_m"],
            "Insufficient measured extraction and carry")
    # Only count contiguous travel while each fork has acquired a named contact,
    # both physically overlap the carton, and the carton has cleared the shelf.
    span=0.; first=None
    for e in epochs:
        t=e["t"];recent=t-gates["contact_association_window_s"]
        on_forks=all(count_in(contact[k],recent,t)>0 for k in ("left","right"))
        supported=(on_forks and e["max_tine_gap"]<=gates["max_terminal_surface_error_m"]
                   and e["bottom"]>shape["donor"][2][1]+gates["min_lift_above_donor_m"])
        if supported:
            if first is None:
                first=e["load"][:2]
            span=max(span,math.dist(first,e["load"][:2]))
        else:
            first=None
    require(span>=gates["min_carried_travel_m"],"No measured two-tine-supported withdrawal")
    shelf=shape["receiver"]
    target=[(lo+hi)/2 for lo,hi in shelf[:2]]
    err=math.dist(end["load"][:2],target)
    surface=max(abs(e["bottom"]-shelf[2][1]) for e in terminal)
    clearance=min(e["min_tine_gap"] for e in terminal)
    require(err<=gates["max_terminal_center_error_m"] and surface<=gates["max_terminal_surface_error_m"] and
            min(gap(shape["donor"],e["load_bounds"]) for e in terminal)>0,
            "Carton did not reach a separate receiving shelf")
    require(clearance>=gates["min_final_fork_separation_m"] and
            count_in(contact["receiver"],terminal_start,end["t"])>=gates["min_timestamps_per_support"] and
            all(count_in(contact[k],terminal_start,end["t"])==0 for k in ("left","right","donor")),
            "Missing receiver-only support after release")
    return dict(**base,transferred=True,two_tine_carried_span_m=span,receiver_center_error_m=err,
                terminal_surface_error_m=surface,terminal_min_separation_from_fork_m=clearance)


def load_case(folder, stock, flat):
    trial=read(folder/"trial.json")
    native=trial["mode"]=="QNX"
    require(trial["schema"]=="loadwise-shipping-pick-trial/1" and trial["engine"]=="Gazebo Sim 8 / DART" and
            trial["slot"]==stock["id"] and trial["model_id"]==read(RESULTS/"plan.json")["model_id"] and
            trial["acceptance_sha256"]==digest(GATES),"Trial identity or frozen acceptance changed")
    reg="native.json" if native else "controller.json"
    required={"world.sdf","poses.json.gz","trace.csv","wire.json.gz","actuation.json.gz","contact-packets.json.gz",reg}
    require(required.issubset(trial["files"]) and all(Path(name).name==name and
            digest(folder/name)==value for name,value in trial["files"].items()),"Recorded file digest")
    critical_sources={"gazebo_bridge/shipping_pick.py","gazebo_bridge/shipping_pick_world.py",
                      "runtime/shipping_pick.cpp","runtime/shipping_pick.py","gazebo_bridge/crossing_contacts.py"}
    require(trial["plan_sha256"]==digest(RESULTS/"plan.json") and critical_sources.issubset(trial["source_sha256_lf"]) and
            all(source_sha256(ROOT/k)==h for k,h in trial["source_sha256_lf"].items()),"Acquisition and plan versions")
    from gazebo_bridge.shipping_pick_world import world
    from runtime.shipping_pick import header
    sdf=(folder/"world.sdf").read_bytes()
    kind="flat" if flat else "adapter"
    require(sdf==world(trial["step_s"],kind) and trial["case"]==kind,"World differs from surveyed shipping-pick revision")
    shape=check_world(sdf,stock,flat)
    plan=read(RESULTS/"plan.json")
    require(near(shape["step"],trial["step_s"]) and near(trial["control_s"],plan["control_s"]) and
            shape["limits"]=={"reach":plan["reach_force_limit_n"],"mast":plan["mast_force_limit_n"]},
            "Recorded update periods or finite joint limits differ from the plant")
    identity=read(folder/reg)
    build=identity["build"]
    rid=trial["run_id"]
    model=digest(folder/"world.sdf")
    require(trial["world_sha256"]==model and near(trial["channel_free_m"],shape["aperture"],1e-6) and
            trial["mass_readback_kg"]=={"selected_carton":{"parcel":shape["mass_kg"]},"station":{"travel":18.,"fork":7.}},
            "Instantiated masses, model or physical opening differ")
    include,registrations=header()
    require(identity["status"]=="complete" and identity["run_id"]==rid and identity["world_sha256"]==model and
            build["registrations"]==registrations and build["header_sha256"]==hashlib.sha256(include).hexdigest() and
            dict(case=kind,step_s=trial["step_s"],world_sha256=model) in registrations and build["plan_sha256"]==trial["plan_sha256"] and
            build["source_sha256_lf"]==source_sha256(ROOT/"runtime/shipping_pick.cpp") and
            identity["wrong_world_exit"]==6 and identity["ready"].split()[:4]==["LWSP1","READY",rid,model] and
            identity["end"]==f"LWSP1 END {rid} {trial['samples']}","Compiled model registration and native session")
    if native:
        from runtime.check_scout_arm import PROOF
        require(identity["guest_identity"]["system"]=="QNX" and identity["guest_identity"]["release"]=="8.0.0" and
                identity["guest_identity"]["processor"]=="x86_64" and build["target"]=="QNX x86_64" and
                identity["guest_elf_sha256"]==build["elf_sha256"] and identity["pid"]>1 and
                identity["proof_sha256"]==digest(PROOF),"QNX guest attestation")
    else:
        require(build["target"]=="host","Host calibration must identify its actual controller")
    frames=compressed(folder/"poses.json.gz")
    wire=compressed(folder/"wire.json.gz")
    forces=compressed(folder/"actuation.json.gz")["rows"]
    packets=compressed(folder/"contact-packets.json.gz")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as stream:
        trace=list(csv.DictReader(stream))
    require(frames["run_id"]==rid and len(frames["frames"])==len(wire)==len(trace)==trial["samples"] and
            len(forces)==trial["physics_steps"] and len(packets)==trial["contact_packets"],"Acquisition sample lengths")
    contact,updates=contact_history(packets)
    return dict(trial=trial, identity=identity, shape=shape, frames=frames, trace=trace, wire=wire,
                forces=forces, contact=contact, packet_updates=updates, sdf_sha256=model)


def data_flag(text):
    require(text in ("1","0","True","False"),"Invalid trace Boolean")
    return text in ("1","True")


def inspect(data, stock, gates, flat):
    trial,shape=data["trial"],data["shape"]
    plan=read(RESULTS/"plan.json")
    rid=trial["run_id"];dt=plan["control_s"];step=trial["step_s"]
    order=data["frames"]["link_order"]
    require(order["selected_carton"]==["parcel"] and {"travel","fork"}.issubset(order["station"]),"Link pose registration")
    require(len(data["wire"])==round(plan["duration_s"]/dt) and near(dt/step,round(dt/step)) and
            len(data["forces"])==round(plan["duration_s"]/step),"Physical clock registration")
    have=set();sequence=[];epochs=[];efforts=[(0.,0.)];reasons=Counter()
    contacts=data["contact"]
    packet_index=0;last_seen={name:-1. for name in contacts}
    for seq,(frame,row,msg) in enumerate(zip(data["frames"]["frames"],data["trace"],data["wire"]),1):
        t=frame["time_s"]
        require(seq==frame["seq"]==int(row["seq"])==msg["seq"] and near(t,seq*dt) and near(t,float(row["time_s"])),
                "Shared sample sequence or simulated time")
        ps=frame["poses"]; box=ps["selected_carton"][0]
        fork=ps["station"][order["station"].index("fork")]
        travel=ps["station"][order["station"].index("travel")]
        for p in (box,travel,fork):check_pose(p)
        box_limits=bounds(transform_points(box,shape["load"]))
        tine_gaps=[gap(box_limits,bounds(transform_points(fork,b))) for b in shape["tines"]]
        epochs.append(dict(t=t,load=box,load_bounds=box_limits,bottom=box_limits[2][0],
                           min_tine_gap=min(tine_gaps),max_tine_gap=max(tine_gaps)))
        req=msg["request"].split();reply=msg["command"].split()
        require(len(req)==18 and req[:4]==["LWSP1",rid,data["sdf_sha256"],str(seq)] and near(float(req[4]),t) and
                req[5]==stock["id"] and len(reply)==9 and reply[:4]==["LWSP1","C",rid,str(seq)] and
                msg["host_roundtrip_ns"]>=0,"Request, actual reply or world identity mismatch")
        aperture,q,dq,z,dz,bx,by,bottom=map(float,req[6:14])
        require(all(math.isfinite(v) for v in (aperture,q,dq,z,dz,bx,by,bottom)) and
                near(aperture,shape["aperture"],1e-6) and (aperture<plan["channel_min_m"] if flat else aperture>=plan["channel_min_m"]),
                "Declared insertion aperture has wrong sign or size")
        require(all(near(a,float(row[key])) for a,key in ((q,"reach_m"),(dq,"reach_mps"),(z,"mast_m"),(dz,"mast_mps"))) and
                near(bx,box[0]) and near(by,box[1]) and near(bottom,box_limits[2][0],1e-5) and
                all(near(float(row["box_"+axis+"_m"]),v) for axis,v in zip("xyz",box)),"Controller state and measured poses differ")
        require(near(q,travel[1]-shape["fork_origin"][1],1e-5) and near(z,fork[2]-shape["fork_origin"][2],1e-5),
                "Joint travel does not match measured link pose")
        next_packet=int(row["contact_packets_seen"])
        require(packet_index<=next_packet<=len(data["packet_updates"]), "Invalid count of solver messages consumed")
        for update in data["packet_updates"][packet_index:next_packet]:
            for name,stamp in update.items():
                last_seen[name]=max(last_seen[name],stamp)
        packet_index=next_packet
        for token,label in zip(req[14:],("left","right","donor","receiver")):
            age_ns=round(t*1e9)-round(last_seen[label]*1e9)
            recent=0<=age_ns<=round(plan["contact_memory_s"]*1e9)
            require(token in ("0","1") and bool(int(token))==data_flag(row[label+"_contact"])==recent and
                    near(float(row[label+"_last_s"]),last_seen[label]),
                    "Wire contact bits differ from acquisition")
            if token=="1":
                require(count_in(contacts[label],t-plan["contact_memory_s"]-dt,t+step)>0,
                        "Positive controller feedback lacks a recent named solver contact")
        phase=reply[4];gq,gz,fy,fz=map(float,reply[5:])
        require(phase==row["phase"] and near(gq,float(row["reach_goal_m"])) and near(gz,float(row["mast_goal_m"])) and
                all(math.isfinite(v) for v in (gq,gz,fy,fz)) and
                abs(fy)<=shape["limits"]["reach"]+1e-8 and abs(fz)<=shape["limits"]["mast"]+1e-8 and
                near(fy,float(row["reach_force_n"])) and near(fz,float(row["mast_force_n"])),"Finite native command or trace mismatch")
        efforts.append((fy,fz));reasons[phase]+=1
        if phase not in have:sequence.append(phase);have.add(phase)
        if flat:
            require(abs(gq)<.01 and abs(gz)<.01 and abs(q)<.01 and abs(z)<.01,"Refused station actuated its axes")
    stride=round(dt/step)
    for n,(iteration,source_seq,fy,fz) in enumerate(data["forces"],1):
        require(n==iteration and source_seq==n//stride and (fy,fz)==efforts[source_seq],
                "Actual per-step actuator effort differs from its own controller reply")
    phases=set(reasons)
    if flat:
        require("CLEARANCE_HOLD" in phases and phases.issubset({"CHECK","CLEARANCE_HOLD"}),"Flat donor should refuse")
    else:
        expected=["INSERT","LIFT","RETRACT","LOWER","WITHDRAW","PLACED"]
        require([p for p in sequence if p in expected]==expected and data["wire"][-1]["command"].split()[4]=="PLACED",
                "Station sequence did not reach recorded release")
    result=motion_outcome(epochs,shape,contacts,gates,stock,flat)
    return dict(run_id=rid,mode=trial["mode"],case=trial["case"],step_s=step,samples=len(epochs),world_sha256=data["sdf_sha256"],
                control_elf_sha256=data["identity"]["build"]["elf_sha256"],slot=stock["id"],carton_mass_kg=shape["mass_kg"],
                physics_steps=len(data["forces"]),phases=sequence,phase_counts=dict(reasons),
                insertion_clearance_m=shape["aperture"],contact_packet_count=trial["contact_packets"],
                peak_abs_reach_effort_n=max(abs(f[0]) for f in efforts),peak_abs_mast_effort_n=max(abs(f[1]) for f in efforts),**result)


def challenge(data,stock,gates):
    # Alter decoded evidence after digest checking to exercise the independent physical and wire joins.
    index=len(data["wire"])//2
    changes=[
        ("applied force",data["forces"][index],2,data["forces"][index][2]+1.),
        ("foreign reply",data["wire"][index],"command",data["wire"][index]["command"].replace(data["trial"]["run_id"],"another-run",1)),
        ("frozen carton",data["frames"]["frames"][index]["poses"]["selected_carton"],0,data["frames"]["frames"][0]["poses"]["selected_carton"][0]),
        ("missing left-tine contacts",data["contact"],"left",[]),
    ]
    rejected=[]
    for name,container,key,replacement in changes:
        original=container[key]
        container[key]=replacement
        try:
            inspect(data,stock,gates,False)
        except ValueError as exc:
            rejected.append(dict(mutation=name,reason=str(exc)))
        else:
            raise ValueError("Altered evidence passed: "+name)
        finally:
            container[key]=original
    return rejected


def stock_record(gates):
    return next(row for row in read(ROOT/gates["reference_stock"])["slots"] if row["id"]==gates["slot"])


def audit(root):
    gates=read(GATES);stock=stock_record(gates);cases={}
    for name in ("native","native-flat","host-fine"):
        flat=name=="native-flat"
        data=load_case(root/name,stock,flat)
        cases[name]=inspect(data,stock,gates,flat)
        if name=="native":
            rejected=challenge(data,stock,gates)
    require(cases["native"]["mode"]==cases["native-flat"]["mode"]=="QNX" and cases["host-fine"]["mode"]=="HOST" and
            cases["native"]["step_s"]==cases["native-flat"]["step_s"]>cases["host-fine"]["step_s"] and
            len({v["run_id"] for v in cases.values()})==len(cases) and
            cases["native"]["control_elf_sha256"]==cases["native-flat"]["control_elf_sha256"],"Comparison identity")
    standard,finer=cases["native"],cases["host-fine"]
    comparison=dict(native_step_s=standard["step_s"],host_step_s=finer["step_s"],
                    terminal_center_distance_m=math.dist(standard["final_center_m"],finer["final_center_m"]),
                    absolute_peak_lift_difference_m=abs(standard["peak_bottom_above_nominal_donor_m"]-
                                                        finer["peak_bottom_above_nominal_donor_m"]))
    return dict(schema="loadwise-shipping-pick-audit/1",slot=stock["id"],acceptance_sha256=digest(GATES),
                plan_sha256=digest(RESULTS/"plan.json"),cases=cases,finer_step_comparison=comparison,
                rejected_mutations=rejected)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=RESULTS)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write",action="store_true")
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--case",help="Inspect a single trial directory under --root")
    args=parser.parse_args()
    if args.case:
        gates=read(GATES);stock=stock_record(gates);folder=args.root/args.case
        flat=read(folder/"trial.json")["case"]=="flat"
        print(json.dumps(inspect(load_case(folder,stock,flat),stock,gates,flat),indent=2))
    else:
        result=audit(args.root);report=args.root/"report.json"
        if args.write:
            report.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
        else:
            require(matches(result,read(report)),"Archived physical summary differs from raw inputs")
        for key,r in result["cases"].items():
            print(key, r["run_id"],"transferred="+str(r["transferred"]),f"{r['measured_horizontal_travel_m']:.4f} m",r["samples"],"decisions")
