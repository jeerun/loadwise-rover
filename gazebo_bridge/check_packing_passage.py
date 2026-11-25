"""Independently inspect the recorded four-carrier doorway trial using standard Python."""
import csv
import argparse
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_endurance_traffic import corners, require, separation
from sim.endurance import CORNERS, MODEL_ID, SPEC, model_sha256, parameters, wheel_center
from sim.gazebo_world import world_sdf

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "low_centered"
DEFAULT = ROOT/"results/endurance-v2/portal-fleet"
VEHICLES = ("transfer", "standby_1", "standby_2", "standby_3")
GROSS_KG = parameters(PROFILE)["mass_kg"]
PRODUCERS = {"gazebo_bridge/packing_passage.py","gazebo_bridge/endurance_traffic.py",
             "gazebo_bridge/endurance_plant.py","operator_ui/factory_plan.py"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def close(actual, expected, tolerance=2e-7):
    return math.isclose(float(actual), float(expected), rel_tol=0., abs_tol=tolerance)


def registered_inputs(folder, seal):
    """Future edits to the shared factory layout or producer must not change historical trials."""
    trial=read_json(folder/"trial.json")
    require(set(trial["sources"])==PRODUCERS,"Unregistered producer")
    dependencies=[(ROOT/"operator_ui/factory_annex.json",folder/"layout.json",trial["layout_sha256"],False)]
    for name,digest in trial["sources"].items():
        require(isinstance(digest,str) and len(digest)==64 and all(c in "0123456789abcdef" for c in digest),
                "Malformed source fingerprint")
        dependencies.append((ROOT/name,folder/"sources"/(Path(name).stem+"-"+digest[:16]+".gz"),digest,True))
    for current,archived,digest,compress in dependencies:
        if not archived.exists():
            require(seal,"Missing archived input: "+archived.name)
            raw=current.read_bytes()
            if compress:raw=raw.replace(b"\r\n",b"\n")
            require(hashlib.sha256(raw).hexdigest()==digest,"Refusing to seal different historical input: "+current.name)
            archived.parent.mkdir(exist_ok=True)
            with archived.open("xb") as fp:fp.write(gzip.compress(raw,mtime=0) if compress else raw)
        stored=archived.read_bytes()
        if compress:stored=gzip.decompress(stored)
        require(hashlib.sha256(stored).hexdigest()==digest,"Changed registered input: "+archived.name)


def same_element(actual, expected):
    """Compare SDF fields numerically, allowing SDK-independent float serialization."""
    if actual is None or expected is None:
        return actual is expected
    if actual.tag != expected.tag or actual.attrib != expected.attrib or len(actual) != len(expected):
        return False
    first, second = (actual.text or "").split(), (expected.text or "").split()
    if first != second:
        try:
            if len(first) != len(second) or not all(close(a, b, 1e-11) for a, b in zip(first, second)):
                return False
        except ValueError:
            return False
    return all(same_element(a, b) for a, b in zip(actual, expected))


def validate_plant(model, reference):
    require(model.findtext("static", "false").lower() in ("false", "0"), "Carrier was fixed to the world")
    for tag in ("link", "joint"):
        real = {e.get("name"): e for e in model.findall(tag)}
        standard = {e.get("name"): e for e in reference.findall(tag)}
        require(len(model.findall(tag)) == len(real) and real.keys() == standard.keys(), "Invalid articulated assembly")
        for name, original in standard.items():
            used = real[name]
            if tag == "joint":
                require(same_element(used, original), "Joint/limit differs from the approved plant: " + name)
                continue
            for field in ("pose", "inertial"):
                require(same_element(used.find(field), original.find(field)), "Link registration or inertia changed: " + name)
            actual = {e.get("name"): e for e in used.findall("collision")}
            target = {e.get("name"): e for e in original.findall("collision")}
            require(actual.keys() == target.keys() and len(actual) == len(used.findall("collision"))
                    and all(same_element(actual[key], target[key]) for key in target), "Collision geometry changed: " + name)
    mass = sum(float(link.findtext("inertial/mass")) for link in model.findall("link"))
    require(close(mass, parameters(PROFILE)["mass_kg"]), "Gross mass from SDF")
    require(parameters(PROFILE)["payload_mass_kg"] == 30., "Known equipment load")
    return mass


def rotate(q, point):
    x, y, z, w = q
    a, b, c = point
    u, v, t = 2*(y*c-z*b), 2*(z*a-x*c), 2*(x*b-y*a)
    return a+w*u+y*t-z*v, b+w*v+z*u-x*t, c+w*t+x*v-y*u


def surface_under(x, y, features):
    for item in features:
        if abs(y-item["center_y_m"])>item["width_y_m"]/2:
            continue
        knots=item["profile_xz_m"]
        for (a,za),(b,zb) in zip(knots,knots[1:]):
            if a<=x<=b:
                return za+(zb-za)*(x-a)/(b-a),item["id"]
    return 0.,None


def check_links(links, names, features):
    require(len(links) == len(names) == 9 and len(set(names)) == 9, "Incomplete nine-link state")
    for p in links:
        require(len(p) == 7 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p)
                and close(sum(v*v for v in p[3:]), 1., 2e-6), "Invalid measured world transform")
    state = dict(zip(names, links))
    base = state["base"]
    gaps = {}
    for tag in CORNERS:
        offset = wheel_center(tag)
        predicted = [a+b for a, b in zip(base, rotate(base[3:], offset))]
        wheel = state["wheel_"+tag]
        for link in (wheel, state["knuckle_"+tag]):
            require(math.dist(predicted, link[:3]) < .002, "Wheel or knuckle detached from its load carrier")
        # The cylinder axis is local Y. Its lowest point includes its tilted sidewall.
        uz = rotate(wheel[3:], (0.,1.,0.))[2]
        elevation,_=surface_under(*wheel[:2],features)
        gaps[tag] = wheel[2] - SPEC["wheel_radius_m"]*math.sqrt(max(0., 1-uz*uz)) - SPEC["wheel_width_m"]*abs(uz)/2 - elevation
    return base, gaps


def passage_clearance(base, opening):
    """Side clearance while the oriented enclosing footprint straddles the surveyed wall plane."""
    outline = corners(base)
    if min(p[0] for p in outline) <= opening[0] <= max(p[0] for p in outline):
        return min(min(p[1] for p in outline) - opening[1], opening[2] - max(p[1] for p in outline))
    return None


def box_bounds(model):
    link = model.find("link")
    collisions = link.findall("collision")
    require(len(collisions)==1 and model.findtext("static","false").lower() in ("true","1"), "Expected a single static box")
    collision = collisions[0]
    center = [0.,0.,0.]
    for node in (model,link,collision):
        pose = list(map(float,node.findtext("pose","0 0 0 0 0 0").split()))
        require(len(pose)==6 and max(map(abs,pose[3:]))<1e-9, "Expected an axis-aligned facility fixture")
        center = [a+b for a,b in zip(center,pose)]
    sizes = list(map(float,collision.findtext("geometry/box/size").split()))
    require(len(sizes)==3 and min(sizes)>0, "Invalid obstacle size")
    return [[c-d/2,c+d/2] for c,d in zip(center,sizes)]


def world_evidence(folder,plan,layout):
    world = ET.parse(folder/"world.sdf").find("world")
    require(close(world.findtext("physics/max_step_size"),plan["step_s"]), "Different physical step size")
    models = {m.get("name"):m for m in world.findall("model")}
    require(len(models)==len(world.findall("model")), "Duplicated entity")
    dynamic = {name for name,m in models.items() if m.findtext("static","false").lower() not in ("true","1")}
    require(dynamic==set(VEHICLES), "Expected four independent dynamic vehicles in one world")
    reference = ET.fromstring(world_sdf(PROFILE,plan["step_s"],model_id=MODEL_ID)).find(".//model[@name='rover']")
    masses = {}
    for name in VEHICLES:
        model = models[name]
        masses[name] = validate_plant(model,reference)
        position = tuple(map(float,model.findtext("pose").split()[:2]))
        require(math.dist(position,plan["spawn_xy_m"][name])<1e-7, "Different initial placement: "+name)
    seam = layout["entry_xy_m"][0]
    ymin,ymax = layout["transfer_aisle_bounds_xy_m"][2:]
    jambs = sorted([box_bounds(models[k]) for k in ("wall_left","wall_right")],key=lambda b:b[1][0])
    require(all(b[0][0] <= seam <= b[0][1] for b in jambs)
            and close(jambs[0][1][1],ymin) and close(jambs[1][1][0],ymax), "Doorway walls disagree with the floor plan")
    beam = box_bounds(models["lintel"])
    require(beam[0][0]<=seam<=beam[0][1] and close(beam[2][0],layout["clear_height_m"]), "Doorway height")
    floor_shapes=[]
    for fixture in layout["fixtures"]:
        bounds = box_bounds(models[fixture["id"]])
        for dim,(center,size) in enumerate(zip(fixture["center_xy_m"],fixture["size_xy_m"])):
            require(close(bounds[dim][0],center-size/2) and close(bounds[dim][1],center+size/2),
                    "Wrong world placement: "+fixture["id"])
        floor_shapes.append(bounds)
    for f in layout["floor_features"]:
        model=models[f["id"]];link=model.find("link[@name='surface']")
        require(link is not None and model.findtext("static","false").lower() in ("true","1"), "Terrain support is not fixed")
        sections=link.findall("collision");knots=f["profile_xz_m"]
        require(len(sections)==len(knots)-1,"Missing physical portion of "+f["id"])
        origin=[0.,0.,0.]
        for parent in (model,link):
            position=list(map(float,parent.findtext("pose","0 0 0 0 0 0").split()))
            require(max(map(abs,position[3:]))<1e-9,"Unexpected terrain model frame rotation")
            origin=[v+c for v,c in zip(origin,position)]
        for j,(p1,p2) in enumerate(zip(knots,knots[1:])):
            section=link.find(f"collision[@name='section_{j}']")
            require(section is not None,"Missing physical terrain segment")
            x,y,z,roll,pitch,yaw=map(float,section.findtext("pose").split())
            length,width,height=map(float,section.findtext("geometry/box/size").split())
            require(close(roll,0) and close(yaw,0) and close(width,f["width_y_m"]) and close(y+origin[1],f["center_y_m"])
                    and close(height,.012), "Terrain solid's width, thickness or registration changed")
            for sign,point in [(-1,p1),(1,p2)]:
                ex=x+origin[0]+math.cos(pitch)*sign*length/2+math.sin(pitch)*height/2
                ez=z+origin[2]-math.sin(pitch)*sign*length/2+math.cos(pitch)*height/2
                require(math.dist((ex,ez),point)<2e-6,"Observed physical support top differs from plan")
    obstacles = [list(itertools.product(*b[:2])) for b in [*jambs,*floor_shapes]]
    return masses,(seam,ymin,ymax),obstacles


def native_witness(folder,run):
    deployment = ROOT/"results/endurance-v2/native-build.json"
    proof = ROOT/"results/native-recheck-20261124/proof02/proof.json"
    registration,native = read_json(deployment),read_json(folder/"native.json")
    guest=native["guest_identity"]
    require(native["run_id"]==run and native["status"].lower() in ("pass","passed")
            and guest==registration["guest_identity"]==read_json(proof)["guest_identity"]
            and guest["system"]=="QNX" and guest["release"]=="8.0.0" and guest["processor"]=="x86_64"
            and sha(proof)==registration["original_guest_proof_sha256"]==native["proof_sha256"]
            and native["deployment_sha256"]==sha(deployment)
            and native["elf_sha256"]==registration["local_elf_sha256"]["route_governord"]==registration["guest_roundtrip_sha256"]["route_governord"],
            "Native target, model or deployment identity")
    governor,receiver=native["governor_pid"],native["receiver_pid"]
    require(min(governor,receiver)>1 and governor!=receiver and registration["model_sha256"]==model_sha256()
            and f"{run} qnx-pulse governor={governor} receiver={receiver}" in native["ready_line"]
            and native["exit_line"].startswith(f"LWEXIT {run} {governor} "), "Unverified native service lifetime")
    wire=json.loads(gzip.decompress((folder/"wire.json.gz").read_bytes()))
    states,commands={},{}
    last=-math.inf
    for direction,ascii_text,host_time in wire:
        require(math.isfinite(host_time) and host_time>=last,"Host monotonic wire capture order")
        last=host_time
        fields=ascii_text.split()
        require(len(fields)>=3 and fields[:1]==["LW3"] and fields[2]==run,"Wrong wire protocol or session")
        kind=fields[1]
        if kind in ("S","C"):
            require((direction,len(fields))==(("tx",24) if kind=="S" else ("rx",19))
                    and fields[-2:]==[MODEL_ID,model_sha256()],"Wrong wire direction/model")
            key=int(fields[3]); rows=states if kind=="S" else commands
            require(key>0 and key not in rows,"Repeated wire record")
            rows[key]=(fields,host_time)
        else:
            require((direction,kind) in {("tx","H"),("rx","P")},"Unexpected packet")
    return native,states,commands


def native_sample(row,states,commands,run,remaining,accept_host_stop=False):
    state,source,command=map(int,(row["state_seq"],row["source_seq"],row["command_seq"]))
    if state>0:
        message,observed=states[state]
        require(int(message[4])==int(row["tick"]) and message[12]==PROFILE and message[10]=="1"
                and close(message[14],abs(float(row["speed_mps"]))) and close(message[15],remaining)
                and close(message[16],row["nominal_mps"]) and close(message[17],row["speed_mps"]),
                "Governor observation disagrees with its plant row")
    if source==0:
        require(command==0 and close(row["approved_mps"],0.) and float(row["force_n"])*float(row["speed_mps"])<=1e-8,
                "Motion without initial native permit")
        return False
    permit,received=commands[command]
    original,sent=states[source]
    applied=float(row["apply_elapsed_s"]);age=applied-sent
    require(int(permit[4])==source<=state and int(permit[5])==int(original[4])
            and permit[2]==run and permit[16]=="adaptive" and int(permit[7])==100
            and sent<=received<=applied and 0<=age<.100 and 0<=observed-sent<.100
            and 0<float(row["lease_remaining_ms"])<=100
            and abs(float(row["lease_remaining_ms"])-(100.-1000*age))<2.,
            "Command is not associated with a fresh observation and response")
    if accept_host_stop and row["reason"]=="HOST_REARM":
        speed=float(row["speed_mps"])
        brake=GROSS_KG*max(-2.,min(2.,-speed/.06))
        require(close(row["approved_mps"],0.) and close(row["curvature_1pm"],0.) and close(row["force_n"],brake,2e-5),
                "Latched host fallback did not apply its finite stopping command")
        return False
    require(close(row["approved_mps"],permit[8]) and row["reason"]==permit[9]
            and close(row["curvature_1pm"],permit[11]), "Applied speed/steer differs from guest response")
    # The plant uses signed forward speed, while the shared wire reports its magnitude.
    speed=float(row.get("forward_mps",row["speed_mps"]));target=float(permit[8])
    delta=(target-speed)/.060;command_a=float(permit[14])
    if target==0 and speed<0:
        permitted=min(2.,-speed/.060)
    else:
        permitted=min(abs(delta),abs(command_a))*math.copysign(1.,command_a) if command_a*delta>0 else 0.
        permitted=max(-float(permit[13]),min(float(permit[12]),permitted))
    force=max(-SPEC["brake_force_n"],min(SPEC["drive_force_n"],GROSS_KG*permitted))
    require(close(row["force_n"],force,2e-5),"Physical effort does not implement the native signed command")
    return True


def audit(folder, mutation=None, expect_host_stop=False):
    plan_path=folder/"plan.json"
    plan,trial=read_json(plan_path),read_json(folder/"trial.json")
    require(plan["schema"]=="loadwise-packing-passage-plan/1" and plan["model_id"]==MODEL_ID and plan["profile"]==PROFILE
            and plan["payload_per_carrier_kg"]==30, "Different operating plan")
    require(plan["source_layout"]=="operator_ui/factory_annex.json","Unexpected layout source")
    layout_path=folder/"layout.json";layout=read_json(layout_path)
    require(trial["model_sha256"]==model_sha256() and trial["layout_sha256"]==sha(layout_path), "Layout or vehicle fingerprint")
    if "plan_sha256" in trial:
        require(sha(plan_path)==trial["plan_sha256"], "Plan fingerprint")
    require(trial["schema"]=="loadwise-packing-passage/1" and trial["model_id"]==MODEL_ID and trial["policy"]=="adaptive"
            and trial["control"]=="QNX 8.0" and trial["plant"]=="Gazebo Harmonic Sim8/DART"
            and trial["reached_pose_goal"] == (not expect_host_stop) and close(trial["step_s"],plan["step_s"])
            and close(trial["control_period_s"],plan["control_period_s"]), "Different trial or unsuccessful goal")
    registered_inputs(folder,False)
    required={"plan.json","poses.json.gz","world.sdf","trace.csv","wire.json.gz","native.json"}
    require(required<=set(trial["files"]), "Missing artifact registration")
    for name,digest in trial["files"].items():
        require(Path(name).name==name and sha(folder/name)==digest, "Artifact SHA mismatch: "+name)
    masses,door,obstacles=world_evidence(folder,plan,layout)
    run=trial["run_id"];native,states,commands=native_witness(folder,run)
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    require(poses["run_id"]==run and poses["model_id"]==MODEL_ID and poses["model_sha256"]==model_sha256()
            and set(poses["vehicles"])==set(VEHICLES) and poses["wheel_order"]==list(CORNERS), "Pose identity")
    for name,record in poses["vehicles"].items():
        require(record["profile"]==PROFILE and record["role"]==("moving" if name=="transfer" else "parked"), "Vehicle role")
    with (folder/"trace.csv").open(newline="",encoding="utf8") as f:
        rows=list(csv.DictReader(f))
    frames=poses["frames"];require(len(rows)==len(frames)>2,"Unpaired measured samples")
    # Fault fixtures change already-hash-checked data in memory. No artifact is edited.
    if mutation=="driven-standby":
        frames[1]["wheel_torque_nm"]["standby_2"][0]=.1
    if mutation=="detached-wheel":
        frames[1]["poses"]["transfer"][poses["link_order"].index("wheel_rl")][0]+=.05
    if mutation=="unapproved-speed":
        r=next(r for r in rows if int(r["source_seq"])>0)
        r["approved_mps"]=str(float(r["approved_mps"])+.1)
    if mutation=="expired-source":
        r=next(r for r in rows if int(r["source_seq"])>0)
        r["apply_elapsed_s"]=str(float(r["apply_elapsed_s"])+.15)
    step=plan["control_period_s"];first_tick=int(rows[0]["tick"]);first_time=frames[0]["time_s"]
    require(first_tick in (0,1) and 0<=first_time<=step,"Missing initial publication")
    witnesses=0;last_command=last_source=0
    pair_min={a+"/"+b:math.inf for a,b in itertools.combinations(VEHICLES,2)}
    features=layout["floor_features"]
    require({f["id"] for f in features}=={"cable-protector","receiving-deck"},"Registered ramp and protected cable")
    thresholds={f["id"]:f["profile_xz_m"] for f in features}
    cable_top=max(z for x,z in thresholds["cable-protector"])
    cable_rise={tag:-math.inf for tag in CORNERS};ramp_pitch=0.
    crossings={tag:{} for tag in CORNERS}; axle_rise={tag:0. for tag in CORNERS}; wheel_start={}
    parked_drift=wheel_gap=parked_torque=drive_torque=0.;jamb_min=obstacle_min=math.inf
    first_latch=None;masked=0;positive_guest_targets_masked=0
    enter=leave=None;final_count=0;origin=None;last=None;travel=0.
    for i,(row,frame) in enumerate(zip(rows,frames)):
        tick=frame["tick"];t=frame["time_s"]
        require(int(row["tick"])==tick==first_tick+i and close(t,row["time_s"]) and close(t,first_time+i*step),
                "State/pose/simulation sample clock")
        require(set(frame["poses"])==set(VEHICLES) and set(frame["wheel_torque_nm"])==set(VEHICLES),"Four-way simultaneous solver snapshot")
        bodies={};shapes={};sample_gaps={}
        force=float(row["force_n"])
        require(-SPEC["brake_force_n"]-1e-8<=force<=SPEC["drive_force_n"]+1e-8,"Finite actuator force envelope")
        for name in VEHICLES:
            links=frame["poses"][name]
            p,gaps=check_links(links,poses["link_order"],features);bodies[name]=p;shapes[name]=corners(p)
            sample_gaps[name]=max(gaps.values())
            # A tiny contact penetration is normal. A large below-floor excursion is not.
            require(min(gaps.values())>=-plan["transient_gap_m"],"Wheel below physical surface")
            torques=frame["wheel_torque_nm"][name]
            require(len(torques)==4 and all(math.isfinite(n) for n in torques),"Four applied signed wheel moments required")
            if name=="transfer":
                moment=force*SPEC["wheel_radius_m"]/4
                require(all(close(q,moment) for q in torques) and close(moment,row["torque_nm"]), "Drive force differs from applied axle torque")
                drive_torque=max(drive_torque,*(abs(v) for v in torques))
                for tag in CORNERS:
                    wheel=links[poses["link_order"].index("wheel_"+tag)]
                    surface,item=surface_under(*wheel[:2],features)
                    if i==0:wheel_start[tag]=wheel[2]
                    if item and surface>0.:
                        crossings[tag].setdefault(item,t)
                    if item=="cable-protector" and close(surface,cable_top,1e-9):
                        cable_rise[tag]=max(cable_rise[tag],wheel[2]-wheel_start[tag])
                    if item=="receiving-deck":
                        axle_rise[tag]=max(axle_rise[tag],wheel[2]-wheel_start[tag])
            else:
                require(all(v==0 for v in torques),"Parked carrier received a drive command")
                require(max(abs(v) for v in gaps.values())<=plan["max_wheel_gap_m"],"Parked tire left level floor")
                parked_torque=max(parked_torque,*(abs(v) for v in torques))
                parked_drift=max(parked_drift,math.dist(p[:2],plan["spawn_xy_m"][name]))
        require(close(sample_gaps["transfer"],row["max_wheel_gap_m"])
                and close(max(sample_gaps[n] for n in VEHICLES[1:]),row["parked_max_wheel_gap_m"]),"Independent cylinder/plane gap mismatch")
        wheel_gap=max(wheel_gap,*sample_gaps.values())
        for a,b in itertools.combinations(VEHICLES,2):
            key=a+"/"+b;pair_min[key]=min(pair_min[key],separation(shapes[a],shapes[b]))
        for shape in shapes.values():
            for obstacle in obstacles:
                obstacle_min=min(obstacle_min,separation(shape,obstacle))
        current=bodies["transfer"]
        slope=thresholds["receiving-deck"]
        if slope[0][0]<=current[0]<=slope[1][0]:
            qx,qy,qz,qw=current[3:]
            ramp_pitch=max(ramp_pitch,abs(math.degrees(math.asin(max(-1.,min(1.,2*(qw*qy-qz*qx)))))))
        if origin is None:
            origin=current
            require(math.dist(current[:2],plan["spawn_xy_m"]["transfer"])<=.005
                    and max(x for x,y in shapes["transfer"])<door[0], "Active vehicle did not start fully in the west hall")
        if last is not None:
            distance=math.dist(current[:2],last[:2]);travel+=distance
            # Reject a pose jump inconsistent even with a substantial allowance for velocity sampling.
            require(distance<=(plan["cruise_mps"]+.20)*step, "Impossible one-sample displacement")
        last=current
        cross=passage_clearance(current,door)
        if cross is not None:
            jamb_min=min(jamb_min,cross)
            if enter is None:enter=t
        if enter is not None and leave is None and min(x for x,y in shapes["transfer"])>door[0]:
            leave=t
        valid=native_sample(row,states,commands,run,plan["target_x_m"]-current[0],expect_host_stop)
        masked_row=expect_host_stop and row["reason"]=="HOST_REARM"
        require(valid or witnesses==0 or masked_row,"Lost native command during nominal route")
        if masked_row:
            if first_latch is None:
                previous=rows[i-1]
                gap=(float(row["apply_elapsed_s"])-float(previous["apply_elapsed_s"]))*1000.
                lease=float(previous["lease_remaining_ms"])
                require(witnesses>0 and gap>lease>0., "Missing preceding elapsed host lease")
                first_latch=dict(tick=tick,sim_s=t,host_interval_ms=round(gap,5),prior_lease_remaining_ms=round(lease,5),
                                 measured_speed_mps=round(float(row["speed_mps"]),8))
            masked+=1
            if float(commands[int(row["command_seq"])][0][8])>0:positive_guest_targets_masked+=1
        elif first_latch is not None:
            raise ValueError("Vehicle resumed without deliberate rearm")
        witnesses+=int(valid)
        require(int(row["command_seq"])>=last_command and int(row["source_seq"])>=last_source,"Replayed an older approved command")
        last_command,last_source=int(row["command_seq"]),int(row["source_seq"])
        settled=(abs(current[0]-plan["target_x_m"])<=plan["goal_error_m"] and abs(float(row["speed_mps"]))<=plan["goal_speed_mps"]
                 and sample_gaps["transfer"]<=plan["max_wheel_gap_m"])
        final_count=final_count+1 if settled else 0
    if expect_host_stop:
        require(first_latch is not None and masked>0 and positive_guest_targets_masked>0
                and t==plan["timeout_s"] and abs(last[0]-plan["target_x_m"])>plan["goal_error_m"] and final_count==0
                and abs(float(rows[-1]["speed_mps"]))<=plan["goal_speed_mps"],
                "Did not reproduce the recorded early host stop")
        return dict(schema="loadwise-packing-stopped-audit/1",status="FAIL",audit_status="VERIFIED",
                    run_id=run,trial_sha256=sha(folder/"trial.json"),plan_sha256=sha(plan_path),
                    model_sha256=model_sha256(),layout_sha256=sha(layout_path),native_sha256=sha(folder/"native.json"),
                    physics_samples=len(rows),verified_body_poses=36*len(rows),verified_drive_torques=16*len(rows),
                    duration_s=t,host_elapsed_s=round(float(rows[-1]["apply_elapsed_s"])-float(rows[0]["apply_elapsed_s"]),8),
                    native_applied_samples=witnesses,masked_samples=masked,positive_guest_targets_masked=positive_guest_targets_masked,
                    first_host_latch=first_latch,front_at_portal_s=enter,rear_clear_s=leave,
                    final_x_m=round(last[0],8),goal_x_m=plan["target_x_m"],final_speed_mps=round(float(rows[-1]["speed_mps"]),8),
                    maximum_parked_drift_m=round(parked_drift,8),peak_parked_wheel_torque_nm=parked_torque,
                    wheel_first_surface_sample_s=crossings,goal_settled_samples=final_count)
    require(enter is not None and leave is not None and enter<leave and witnesses>0 and drive_torque>0., "No driven whole-carrier crossing")
    require(min(pair_min.values())>=plan["minimum_pair_clearance_m"] and jamb_min>=plan["minimum_jamb_clearance_m"]
            and obstacle_min>0., "Doorway, fixture or vehicle clearance violation")
    require(parked_drift<=plan["parked_motion_limit_m"] and wheel_gap<=plan["transient_gap_m"], "Parked drift or excessive geometric gap")
    height_gain=last[2]-origin[2]
    for tag,seen in crossings.items():
        require(set(seen)=={"cable-protector","receiving-deck"} and seen["cable-protector"]<seen["receiving-deck"]
                and axle_rise[tag]>=plan["minimum_base_height_gain_m"],"Wheel missed a registered obstacle: "+tag)
    require(plan["minimum_base_height_gain_m"]<=height_gain<=plan["maximum_base_height_gain_m"],"Final base rise does not match receiving deck")
    require(final_count>=plan["required_settled_samples"] and t<=plan["timeout_s"], "Did not stop inside D")
    rounded=lambda value:round(value,8)
    return dict(schema="loadwise-packing-passage-audit/1",status="PASS",run_id=run,trial_sha256=sha(folder/"trial.json"),
                plan_sha256=sha(plan_path),layout_sha256=sha(layout_path),model_sha256=model_sha256(),profile=PROFILE,
                per_vehicle_mass_kg=masses,payload_per_vehicle_kg=30.,physics_samples=len(rows),
                verified_body_poses=36*len(rows),verified_drive_torques=16*len(rows),native_applied_samples=witnesses,
                unique_applied_command_ids=len({r["command_seq"] for r in rows if int(r["source_seq"])>0}),
                guest_identity=native["guest_identity"],native_sha256=sha(folder/"native.json"),goal_settled_samples=final_count,
                crossing_front_s=enter,crossing_rear_clear_s=leave,duration_s=t,travel_m=rounded(travel),
                final_xy_m=[rounded(v) for v in last[:2]],final_speed_mps=rounded(float(rows[-1]["speed_mps"])),
                pair_min_clearance_m={k:rounded(v) for k,v in pair_min.items()},minimum_jamb_clearance_m=rounded(jamb_min),
                minimum_fixture_clearance_m=rounded(obstacle_min),maximum_geometric_tire_gap_m=rounded(wheel_gap),
                base_height_gain_m=rounded(height_gain),wheel_first_surface_sample_s=crossings,
                wheel_max_measured_axle_rise_m={k:rounded(v) for k,v in axle_rise.items()},
                wheel_measured_cable_crown_rise_m={k:rounded(v) if math.isfinite(v) else None for k,v in cable_rise.items()},
                peak_abs_base_pitch_on_rising_ramp_deg=rounded(ramp_pitch),
                peak_active_wheel_torque_nm=rounded(drive_torque),peak_parked_wheel_torque_nm=parked_torque,
                maximum_parked_drift_m=rounded(parked_drift))


def timestep_comparison(folder, result):
    criteria=read_json(folder/"criteria.json")
    require(criteria["schema"]=="loadwise-packing-refinement/1" and criteria["varied_parameter"]=="step_s",
            "Unknown refinement criteria")
    primary_plan=read_json(DEFAULT/"plan.json")
    repeat_plan=read_json(folder/"plan.json")
    require(repeat_plan==dict(primary_plan,step_s=criteria["repeat_step_s"]) and
            criteria["repeat_step_s"]*2==primary_plan["step_s"]==criteria["reference_step_s"] and
            repeat_plan["control_period_s"]==criteria["control_period_s"], "Changed more than the registered integration step")
    require(sha(DEFAULT/"report.json")==criteria["reference_report_sha256"], "Different reference audit")
    primary=audit(DEFAULT)
    require(primary==read_json(DEFAULT/"report.json") and primary["run_id"]==criteria["reference_run"]!=result["run_id"]
            and all(primary[key]==result[key] for key in ("model_sha256","layout_sha256","profile","per_vehicle_mass_kg")),
            "Unmatched vehicle, route or source between timestep runs")
    old_guest=read_json(DEFAULT/"native.json")
    repeat_guest=read_json(folder/"native.json")
    for key in ("guest_identity","elf_sha256","deployment_sha256","proof_sha256"):
        require(old_guest[key]==repeat_guest[key], "Different native authority")

    def measures(report):
        names=("duration_s","minimum_jamb_clearance_m","base_height_gain_m",
               "maximum_geometric_tire_gap_m","peak_abs_base_pitch_on_rising_ramp_deg")
        values={name:report[name] for name in names}
        values["final_x_m"]=report["final_xy_m"][0]
        values["min_active_to_parked_m"]=min(v for k,v in report["pair_min_clearance_m"].items() if k.startswith("transfer/"))
        for tire,value in report["wheel_measured_cable_crown_rise_m"].items():
            values["wheel_measured_cable_crown_rise_m/"+tire]=value
        return values

    observations={}
    limits=criteria["absolute_delta_limits"]
    old=measures(primary)
    require({n.split("/")[0] for n in old}==set(limits),"Missing registered comparison")
    for name,value in measures(result).items():
        delta=round(value-old[name],8)
        limit=limits[name.split("/")[0]]
        observations[name]=dict(reference=old[name],repeat=value,delta=delta,absolute_limit=limit,passed=abs(delta)<=limit)
    return dict(schema="loadwise-packing-refinement-result/1",reference_run=primary["run_id"],repeat_run=result["run_id"],
                criteria_sha256=sha(folder/"criteria.json"),reference_trial_sha256=primary["trial_sha256"],
                repeat_trial_sha256=result["trial_sha256"],observations=observations,
                status="PASS" if all(v["passed"] for v in observations.values()) else "FAIL")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=DEFAULT)
    parser.add_argument("--negative",action="store_true",help="Reject corrupted recorded actuation, poses, lease and approval")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--compare-step",action="store_true",help="Check the registered half-step repeat against the primary trial")
    mode.add_argument("--expect-host-stop",action="store_true",help="Verify the archived failed mission and its latched host stop")
    save=parser.add_mutually_exclusive_group()
    save.add_argument("--write",action="store_true",help="Write the independently rebuilt compact report")
    save.add_argument("--check",action="store_true",help="Also compare every metric to the archived report")
    options=parser.parse_args()
    if options.write:registered_inputs(options.dir,True)
    result=audit(options.dir,expect_host_stop=options.expect_host_stop)
    report=options.dir/"report.json"
    if options.write:
        report.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    elif options.check:
        require(read_json(report)==result,"Published physical report differs from reconstruction")
    if options.compare_step:
        comparison=timestep_comparison(options.dir,result)
        output=options.dir/"comparison.json"
        if options.write:
            output.write_text(json.dumps(comparison,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        elif options.check:
            require(read_json(output)==comparison,"Published sensitivity comparison differs")
        require(comparison["status"]=="PASS","Physical refinement exceeded a registered tolerance; see comparison.json")
    if options.negative:
        for label in ("driven-standby","detached-wheel","unapproved-speed","expired-source"):
            try:
                audit(options.dir,mutation=label,expect_host_stop=options.expect_host_stop)
            except ValueError:
                continue
            raise ValueError("Corrupted record accepted: "+label)
    print(json.dumps(result,indent=2,allow_nan=False))
