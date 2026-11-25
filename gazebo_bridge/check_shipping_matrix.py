"""Independently audit the two complete palletized racks and every world-bound native retrieval."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from functools import lru_cache

from gazebo_bridge.check_lift_cycle import matches
from gazebo_bridge.check_shipping_mobile_pick import WHEELS
from gazebo_bridge.check_shipping_pallet_pick import MOBILE, RAW as B4, centered, gravity_history, gravity_probe, inspect_motion
from gazebo_bridge.check_shipping_pick import ROOT,bounds,digest,gap,near,numbers,offset,read,require,static_support,union,vertices
from scripts.provenance import source_sha256

RAW=ROOT/"results/endurance-v2/shipping-pallet-matrix"
PHASES=("CHECK","PRELIFT","APPROACH","LIFT","RETRACT","TRAVEL_HEIGHT","CARRY","LOWER","WITHDRAW","STOW","PARKED")


def block(point,size):
    return [(v-s/2,v+s/2) for v,s in zip(point,size,strict=True)]


def same_box(actual,wanted,label,tolerance=1e-5):
    require(all(near(x,y,tolerance) for pair,other in zip(actual,wanted,strict=True)
                for x,y in zip(pair,other,strict=True)),"Unexpected position or dimensions of "+label)


def matrix_geometry(scene,selected,survey,gate):
    rack_id=selected["rack_id"]
    active={m.get("name"):m for m in scene.findall("model") if m.findtext("static","false") not in ("1","true")}
    require(set(active)=={"rover","pallet","selected_carton"} and not scene.findall("joint")
            and all(not b.findall(".//plugin") for b in active.values()),"Selected freight/plant must be independently simulated")
    truck=active["rover"]
    for k in ("pallet","selected_carton"):
        require(len(active[k].findall("link"))==1 and not active[k].findall("joint"),"Freight constraint: "+k)
    pallet=active["pallet"];carton=active["selected_carton"];pal_link=pallet.find("link[@name='load']");box_link=carton.find("link[@name='parcel']")
    require(not any(offset(pal_link)) and not any(offset(box_link)),"Free freight link frame")
    true_parts={c.get("name"):vertices(c) for c in pal_link.findall("collision")}
    selected_box=box_link.find("collision[@name='box']")
    require(set(true_parts)=={"deck","runner_left","runner_center","runner_right"} and
            len(box_link.findall("collision"))==1 and not any(offset(selected_box)),"Forkable free pallet/cargo shapes")
    source_top=gate["board_top_by_level_m"][int(selected["id"].split("-")[2][1:])-1]
    site={f["id"]:f for f in read(ROOT/gate["site"])["fixtures"]}
    rack_bounds={};all_stock={};selected_rack=None
    for source in ("f_rack_n1","f_rack_n2"):
        fixture=site[source];cx,cy=fixture["center_xy_m"];w,d,h=fixture["size_m"]
        name="donor" if source==rack_id else "adjacent_rack";parts=static_support(scene.find("model[@name='"+name+"']"))
        if name=="donor":selected_rack=parts
        for tier,boardtop in enumerate(gate["board_top_by_level_m"],1):
            same_box(parts[f"board_L{tier}"],block((cx,cy,boardtop-.02),(w-.14,d-.11,.04)),f"{source} board {tier}")
            top=gate["front_beam_top_by_level_m"][tier-1]
            for sign,label in ((-1,"front"),(1,"rear")):
                same_box(parts[f"beam_{label}_L{tier}"],block((cx,cy+sign*(d/2-.053),top-.0625),(w,.085,.125)),f"{source} beam {label} {tier}")
        for i,sx in enumerate((-1,1)):
            for j,sy in enumerate((-1,1)):
                same_box(parts[f"post_{i}_{j}"],block((cx+sx*(w/2-.06),cy+sy*(d/2-.04),h/2),(.095,.08,h)),source+" post")
        consumed=13
        for entry in (v for v in survey if v["rack_id"]==source):
            id_=entry["id"];suffix=id_.replace("-","_");x,y,_=entry["center_xyz_m"];dims=entry["size_m"]
            top=gate["board_top_by_level_m"][int(id_.split("-")[2][1:])-1]
            if id_==selected["id"]:
                origin=offset(pallet)
                freight={k:[(lo+origin[i],hi+origin[i]) for i,(lo,hi) in enumerate(bounds(pts))] for k,pts in true_parts.items()}
                box=block(offset(carton),numbers(selected_box.findtext("geometry/box/size")))
            else:
                box=parts["stock_"+suffix];freight={k:parts["pallet_"+suffix+"_"+k] for k in true_parts}
                consumed+=5
            h=gate["runner_height_m"];t=gate["deck_thickness_m"]
            same_box(freight["deck"],block((x,y,top+h+t/2),(gate["deck_width_m"],gate["deck_depth_m"],t)),id_+" deck",.004)
            same_box(box,block((x,y,top+h+t+dims[2]/2),dims),id_+" carton",.004)
            for dx,n in zip(gate["runner_center_x_m"],("left","center","right"),strict=True):
                same_box(freight["runner_"+n],block((x+dx,y,top+h/2),(gate["runner_width_m"],gate["deck_depth_m"],h)),id_+" runner "+n,.004)
            all_stock[id_]=union([box,*freight.values()])
        require(len(parts)==consumed,"Missing or extra warehouse stock collider on "+source)
        rack_bounds[source]=parts
    assert selected_rack is not None
    minimum=min(gap(a,b) for id_,a in all_stock.items() for other,b in all_stock.items() if other!=id_)
    require(len(all_stock)==gate["required_unique_inventory_addresses"] and minimum>=gate["min_separation_from_other_shelved_inventory_m"],
            "Adjacent inventory overlaps or is missing")
    radii=[]
    for k in WHEELS:
        spin=truck.find(f"joint[@name='spin_{k}']");steer=truck.find(f"joint[@name='steer_{k}']")
        tire=truck.find(f"link[@name='wheel_{k}']/collision[@name='tire']/geometry")
        require(spin.findtext("child")=="wheel_"+k and spin.findtext("parent")=="knuckle_"+k and
                numbers(spin.findtext("axis/xyz"))==[0,1,0] and steer.findtext("child")=="knuckle_"+k,"Independent driven wheel "+k)
        radii.append(float(tire.findtext("sphere/radius") or tire.findtext("cylinder/radius")))
    fork=truck.find("link[@name='fork']");tines=[vertices(fork.find(f"collision[@name='tine_{side}']")) for side in ("left","right")]
    lift=truck.find("joint[@name='lift']");stroke=float(lift.findtext("axis/limit/upper"));force=float(lift.findtext("axis/limit/effort"))
    require(lift.get("type")=="prismatic" and lift.findtext("child")=="fork" and numbers(lift.findtext("axis/xyz"))==[0,0,1] and
            math.isfinite(force) and force>0 and math.isfinite(stroke) and stroke>0,"Finite real lift joint")
    rails=static_support(scene.find("model[@name='receiver']"));level=int(selected["id"].split("-")[2][1:])
    masses={n:{l.get("name"):float(l.findtext("inertial/mass")) for l in v.findall("link")} for n,v in active.items()}
    require(near(masses["pallet"]["load"],gate["pallet_mass_kg"]) and near(masses["selected_carton"]["parcel"],gate["carton_mass_kg"]),
            "Changed freight mass")
    # Check the loose solid inertia and its coupling-free link pose vs the validated pallet construction.
    b4=ET.fromstring((B4/"native/world.sdf").read_bytes()).find("world/model[@name='pallet']/link/inertial")
    inert=pal_link.find("inertial")
    require(math.dist(offset(inert),offset(b4))<1e-6 and all(near(float(inert.findtext("inertia/"+k)),
            float(b4.findtext("inertia/"+k)),1e-6) for k in ("ixx","ixy","ixz","iyy","iyz","izz")),"Changed pallet COM/tensor")
    for i,k in enumerate(("ixx","iyy","izz")):
        dims=selected["size_m"];m=masses["selected_carton"]["parcel"]
        require(near(float(box_link.findtext("inertial/inertia/"+k)),m/12*(dims[(i+1)%3]**2+dims[(i+2)%3]**2),1e-6),
                "Carton inertia "+k)
    return dict(carton=vertices(selected_box),pallet=true_parts,radii=radii,tines=tines,donor=selected_rack[f"board_L{level}"],
                rack=selected_rack,receiver=union([rails["edge_left"],rails["edge_right"]]),pallet_center=offset(pallet),
                carton_center=offset(carton),carton_initial_bottom=offset(carton)[2]-dims[2]/2,board_top=source_top,
                aperture=min(v[2] for v in true_parts["deck"]),neighbors=len(all_stock)-1,inventory_gap_m=minimum,masses=masses,
                stroke_m=stroke,mast_force_n=force,inventory=all_stock,all_racks=rack_bounds)


def registry():
    gate=read(RAW/"acceptance.json");p=read(RAW/"plan.json")
    require(digest(MOBILE/"acceptance.json")==gate["inherited_mobile_gates_sha256"] and
            digest(B4/"acceptance.json")==gate["inherited_pallet_gates_sha256"],"Pre-registered transfer limits changed")
    survey=read(ROOT/gate["survey"])["slots"];ids=[f"F-{r}-L{l}-B{b}" for r in gate["racks"] for l in gate["tiers"] for b in gate["bays"]]
    require(len(set(ids))==gate["required_unique_inventory_addresses"] and ids==p["conditions"]==[s["id"] for s in survey],
            "Missing, duplicated or relabeled inventory address")
    return gate,p,survey


def stage_evidence(epochs,shape,contacts,slot,level,plan,gate):
    mobile=read(MOBILE/"acceptance.json");margin=mobile["contact_association_window_s"]
    from gazebo_bridge.check_shipping_pick import count_in
    require(all(e["phase"] in PHASES for e in epochs),"Unregistered native transfer phase")
    down=[e for e in epochs if e["phase"]=="TRAVEL_HEIGHT"]
    carry=[e for e in epochs if e["phase"]=="CARRY"]
    require(down and carry,"Missing source extraction or low travel")
    face=plan["rack_front_y_m"]
    rack_gap=min(face-max(e["load_bounds"][1][1],e["carton_bounds"][1][1],*(t[1][1] for t in e["tines"])) for e in down)
    require(rack_gap>0 and max(e["mast"] for e in epochs)<=shape["stroke_m"]+.002 and
            max(e["mast"] for e in carry)<=plan["travel_mast_m"]+.012,"Rack plane breached during descent or high load transported")
    supports=[e for e in epochs if e["phase"] in ("RETRACT","TRAVEL_HEIGHT","CARRY")]
    for e in supports:
        require(all(count_in(contacts[k],e["t"]-margin,e["t"])>0 for k in ("left","right","carton_on_pallet")) and
                e["max_tine_gap"]<=mobile["max_terminal_surface_error_m"],"Missing measured support during extraction and descent")
    nearby=[b for k,b in shape["inventory"].items() if k!=slot and abs(centered(b)[0]-centered(shape["inventory"][slot])[0])<1.6]
    min_neighbor=min(gap(part,b) for e in epochs for part in (e["load_bounds"],e["carton_bounds"]) for b in nearby)
    min_tine_neighbor=min(gap(t,b) for e in epochs for t in e["tines"] for b in nearby)
    parts=shape["rack"];shelf=[b for k,b in parts.items() if k.startswith(("board_","beam_"))]
    min_rack=min(gap(t,b) for e in epochs for t in e["tines"] for b in shelf)
    require(min(min_neighbor,min_tine_neighbor)>=gate["min_separation_from_other_shelved_inventory_m"] and
            min_rack>=gate["min_tine_to_board_or_beam_m"],"Fork or free load overlaps neighboring stock or intact shelf")
    stable=min(e["ground_wheels"] for e in supports)
    require(stable>=mobile["minimum_supported_drive_wheels"],"Insufficient tire-ground evidence in loaded handling")
    return dict(tier=level,receiving_shelf_top_m=shape["receiver"][2][1],source_board_top_m=shape["board_top"],
                maximum_measured_mast_m=max(e["mast"] for e in epochs),maximum_loaded_travel_mast_m=max(e["mast"] for e in carry),
                minimum_loaded_wheel_contact_count=stable,minimum_rack_clearance_while_lowering_m=rack_gap,
                lowering_base_travel_m=math.dist(down[0]["base"][:2],down[-1]["base"][:2]),minimum_tine_to_any_shelf_m=min_rack,
                minimum_freight_to_neighbor_m=min_neighbor,minimum_tine_to_neighbor_m=min_tine_neighbor,
                passive_inventory_pairs=shape["neighbors"],static_inventory_separation_m=shape["inventory_gap_m"])


def scene_check(scene,slot,survey,gate,plan):
    row=next(s for s in survey if s["id"]==slot);shape=matrix_geometry(scene,row,survey,gate)
    truck=scene.find("model[@name='rover']");base=numbers(truck.findtext("pose"));x,y,_=row["center_xyz_m"]
    require(near(base[0],x) and near(base[1],plan["start_base_y_m"]) and near(base[5],math.pi/2) and
            near(sum(shape["masses"]["rover"].values()),plan["truck_mass_kg"]) and near(shape["masses"]["rover"]["fork"],plan["fork_mass_kg"])
            and near(shape["stroke_m"],plan["maximum_mast_travel_m"]) and near(shape["mast_force_n"],plan["mast_force_limit_n"]) and
            all(near(r,plan["wheel_radius_m"]) for r in shape["radii"]),"Prealigned truck or finite high mast differs from specification")
    obstacles=[f for f in read(ROOT/gate["site"])["fixtures"] if f["kind"]!="rack"];clearance={}
    for f in obstacles:
        node=scene.find(f"model[@name='{f['id']}']");to=plan["relocated_fixtures_xy_m"].get(f["id"],f["center_xy_m"])
        require(node.findtext("static")=="true" and math.dist(offset(node)[:2],to)<1e-5 and
                all(near(a,b) for a,b in zip(numbers(node.findtext("link/collision/geometry/box/size")),f["size_m"],strict=True)),
                "Unregistered fixture move or resize: "+f["id"])
        w,d,_=f["size_m"]
        sweep=block((x,(plan["retire_base_y_m"]-.4+y+.395)/2,0),(.685,y+.395-(plan["retire_base_y_m"]-.4),1))
        clearance[f["id"]]=gap(sweep[:2],block((*to,0),(w,d,1))[:2])
    shape["independent_corridor_gap_m"]=min(clearance.values())
    return row,shape


def confirm_geometry():
    from gazebo_bridge.shipping_matrix_world import world
    gate,p,survey=registry();unique=set()
    for id_ in p["conditions"]:
        sdf=world(.001,id_);scene=ET.fromstring(sdf).find("world");row,shape=scene_check(scene,id_,survey,gate,p)
        unique.add(hashlib.sha256(sdf).hexdigest())
    require(len(unique)==30,"Model registration is not unique for all thirty selectors")
    return len(unique)


def challenge_geometry(survey,gate,plan):
    from gazebo_bridge.shipping_matrix_world import world
    s="F-N2-L3-B5";row=next(r for r in survey if r["id"]==s)
    original=world(.001,s);passed=[]
    for change in ("missing_neighbor_runner","wrong_shipping_bay","fixed_load","shortened_top_board"):
        scene=ET.fromstring(original).find("world")
        if change=="missing_neighbor_runner":
            neighbor=scene.find("model[@name='adjacent_rack']/link")
            neighbor.remove(neighbor.find("collision[@name='pallet_F_N1_L2_B3_runner_center']"))
        elif change=="wrong_shipping_bay":
            model=scene.find("model[@name='selected_carton']");loc=numbers(model.findtext("pose"));loc[0]-=.81
            model.find("pose").text=" ".join(map(str,loc))
        elif change=="fixed_load":
            joint=ET.SubElement(scene,"joint",name="glued_box",type="fixed")
            ET.SubElement(joint,"parent").text="rover::fork";ET.SubElement(joint,"child").text="selected_carton::parcel"
        else:scene.find(".//collision[@name='board_L3']/geometry/box/size").text=".4 1.25 .04"
        try:matrix_geometry(scene,row,survey,gate)
        except (KeyError,ValueError):passed.append(change)
        else:raise ValueError("Changed source passed the matrix check: "+change)
    return passed


@lru_cache(maxsize=1)
def native_registry():
    from runtime.shipping_matrix import header
    blob,rows=header()
    require(len(rows)==len({r["world_sha256"] for r in rows})==60 and
            len({(r["slot"],r["step_s"]) for r in rows})==60,"Missing signed timestep/address pair")
    return hashlib.sha256(blob).hexdigest(),rows


def case_result(directory,slot,gate,plan,survey):
    from gazebo_bridge.shipping_matrix_world import registration,world
    from runtime.check_scout_arm import PROOF
    trial=read(directory/"trial.json");native=trial["mode"]=="QNX";step=trial["step_s"];rid=trial["run_id"]
    file="native.json" if native else "controller.json"
    expected={file,"world.sdf","gravity.json","wire.json.gz","poses.json.gz","trace.csv","actuation.json.gz","contact-packets.json.gz"}
    require(set(trial["files"])==expected and all(trial["files"][f]==digest(directory/f) for f in expected) and
            (trial["schema"],trial["engine"])==("loadwise-shipping-matrix-trial/1","Gazebo Sim 8 / DART") and
            trial["case"]==trial["slot"]==slot and trial["model_id"]==plan["model_id"] and
            trial["acceptance_sha256"]==digest(RAW/"acceptance.json") and trial["plan_sha256"]==digest(RAW/"plan.json"),
            "Matrix trial identity, address, frozen plan or source streams differ: "+slot)
    critical={"gazebo_bridge/shipping_matrix_pick.py","gazebo_bridge/shipping_matrix_world.py","gazebo_bridge/pallet_weight.py",
              "runtime/shipping_matrix.cpp","runtime/shipping_matrix.py","sim/shipping_f.json"}
    sources=trial["source_sha256_lf"]
    require(critical.issubset(sources) and all(source_sha256(ROOT/n)==h for n,h in sources.items()),"Unmatched physical producer")
    sdf=(directory/"world.sdf").read_bytes();model=trial["world_sha256"]
    require(sdf==world(step,slot) and model==trial["files"]["world.sdf"],"World rebuilt for a different address or step")
    scene=ET.fromstring(sdf).find("world");row,shape=scene_check(scene,slot,survey,gate,plan);reg=trial["registration"]
    require(reg==registration(slot) and near(reg["channel_free_m"],shape["aperture"]) and
            near(reg["board_top_m"],shape["board_top"]) and near(reg["corridor_gap_m"],shape["independent_corridor_gap_m"]) and
            set(trial["mass_readback_kg"])==set(shape["masses"]) and all(set(v)==set(trial["mass_readback_kg"][n]) and
            all(near(m,trial["mass_readback_kg"][n][k]) for k,m in v.items()) for n,v in shape["masses"].items()),
            "Registered aisle or actual imported mass mismatch")
    gravity_history(read(directory/"gravity.json"),scene,shape,trial,plan["gravity_mps2"])
    identity=read(directory/file);build=identity["build"];signature,models=native_registry()
    require(identity["mode"]==trial["mode"] and identity["run_id"]==rid and identity["world_sha256"]==model and
            identity["status"]=="complete" and identity["wrong_world_exit"]==6 and
            identity["ready"].split()[:4]==["LWPM1","READY",rid,model] and identity["end"]==f"LWPM1 END {rid} {trial['samples']}" and
            build["header_sha256"]==signature and build["registrations"]==models and
            build["plan_sha256"]==trial["plan_sha256"] and build["source_sha256_lf"]==sources["runtime/shipping_matrix.cpp"] and
            any(r["slot"]==slot and r["world_sha256"]==model and near(r["board"],shape["board_top"]) for r in models),
            "Mismatched native binary, station or completed command journal")
    if native:
        target=identity["guest_identity"]
        require(build["target"]=="QNX x86_64" and identity["pid"]>1 and target["system"]=="QNX" and target["release"]=="8.0.0" and
                target["processor"]=="x86_64" and identity["guest_elf_sha256"]==build["elf_sha256"] and
                identity["proof_sha256"]==digest(PROOF),"QNX target/ELF mismatch")
    else:require(trial["mode"]=="HOST" and build["target"]=="host","Host trial represented as target")
    level=reg["tier"];limits=read(B4/"acceptance.json");mobile=read(MOBILE/"acceptance.json")
    refuse=None
    if reg["carry_mast_m"]>shape["stroke_m"]-.01:refuse="HEIGHT_HOLD"
    elif reg["corridor_gap_m"]<plan["minimum_aisle_gap_m"]:refuse="AISLE_HOLD"
    def stages(epochs,state,contacts):return stage_evidence(epochs,state,contacts,slot,level,plan,gate)
    result=inspect_motion(directory,trial,identity,shape,plan,row,limits,mobile,True,prefix="LWPM1",
                          level=level,sequence=PHASES,refusal=refuse,validate_stages=None if refuse else stages)
    result.update(signed_registration_sha256=signature,trial_sha256=digest(directory/"trial.json"),board_level=level,
                  free_body_names=["selected_carton","pallet"],bay_stock_count=len(shape["inventory"]),
                  received_corridor_gap_m=reg["corridor_gap_m"],truck_mass_kg=sum(shape["masses"]["rover"].values()),
                  maximum_mast_travel_m=shape["stroke_m"],source_survey=gate["survey"])
    return result


def run(folder=None,slot=None):
    gate,p,survey=registry()
    if slot:return case_result(folder or RAW/slot,slot,gate,p,survey)
    cases={s:case_result(RAW/s,s,gate,p,survey) for s in p["conditions"]}
    for key in ("run_id","world_sha256","trial_sha256"):
        require(len({c[key] for c in cases.values()})==gate["required_independent_native_address_trials"],
                "Reused recorded evidence between addresses: "+key)
    require(all(c["mode"]=="QNX" and c["step_s"]==.001 for c in cases.values()) and
            len({c["control_elf_sha256"] for c in cases.values()})==1,"Missing matched native command owner")
    finer={}
    for path in sorted(RAW.glob("host-fine*")):
        if not path.is_dir():continue
        t=read(path/"trial.json");s=t["slot"];r=case_result(path,s,gate,p,survey)
        require(r["mode"]=="HOST" and r["step_s"]<cases[s]["step_s"] and r["transferred"]==cases[s]["transferred"],
                "Finer-step boundary differs or was mislabeled")
        finer[s]=dict(run_id=r["run_id"],step_s=r["step_s"],trial_sha256=r["trial_sha256"],
                      final_carton_center_difference_m=math.dist(r["final_center_m"],cases[s]["final_center_m"]))
    return dict(schema="loadwise-pallet-matrix-audit/1",model_id=p["model_id"],plan_sha256=digest(RAW/"plan.json"),
                acceptance_sha256=digest(RAW/"acceptance.json"),survey_sha256=digest(ROOT/gate["survey"]),
                negative_controls=challenge_geometry(survey,gate,p),implicit_gravity_calibration=gravity_probe(p["gravity_mps2"]),native_trials=len(cases),
                completed_addresses=sum(c["transferred"] for c in cases.values()),cases=cases,finer=finer)


def check_repetitions():
    """Recheck the three launches with ambiguous concurrent-host exits, without changing the initial cohort."""
    directory=RAW/"repetitions"
    primary=read(RAW/"report.json")
    launch=read(directory/"batch.json")
    original=read(directory/"original-launch.json")
    slots={"F-N1-L1-B4","F-N1-L3-B1","F-N2-L2-B3"}
    entries=launch["processes"]
    require(original["schema"]=="loadwise-matrix-original-launch/1" and original["jobs"]==3 and
            original["batch_exit_code"]==1 and original["child_exit_codes"] is None and
            set(original["affected_slots"])==slots,"Incorrect claim about the initial parallel launcher exits")
    require(primary["native_trials"]==30 and launch["schema"]=="loadwise-shipping-matrix-launcher/1" and
            launch["jobs"]==1 and len(entries)==len(slots) and {item["slot"] for item in entries}==slots,
            "Missing or unexpected serialized repeat launch")
    cases={}
    for entry in entries:
        slot=entry["slot"];initial=primary["cases"][slot]
        repeat=run(directory/slot,slot)
        require(repeat["run_id"]!=initial["run_id"] and repeat["mode"]==initial["mode"]=="QNX" and
                all(repeat[k]==initial[k] for k in ("world_sha256","control_elf_sha256","samples","physics_steps","step_s","slot")) and
                repeat["trial_sha256"]!=initial["trial_sha256"],"Unmatched independent repeat: "+slot)
        prefix=repeat["run_id"]+" "+slot+" "+repeat["phases"][-1]
        require(entry["existing"] is False and type(entry["exit_code"]) is int and
                any(line.startswith(prefix) for line in entry["stdout"]),"Launcher stdout does not identify repeat: "+slot)
        cases[slot]=dict(original_run_id=initial["run_id"],repeated_run_id=repeat["run_id"],
                         original_trial_sha256=initial["trial_sha256"],repeated_trial_sha256=repeat["trial_sha256"],
                         world_sha256=repeat["world_sha256"],elf_sha256=repeat["control_elf_sha256"],
                         host_process_exit_code=entry["exit_code"],native_commands=repeat["samples"],
                         physics_steps=repeat["physics_steps"],original_phase=initial["phases"][-1],
                         repeated_phase=repeat["phases"][-1],original_transferred=initial["transferred"],
                         repeat_transferred=repeat["transferred"],receiver_center_error_m=repeat["receiver_center_error_m"],
                         final_center_difference_m=math.dist(repeat["final_center_m"],initial["final_center_m"]))
    return dict(schema="loadwise-pallet-matrix-repetitions/1",primary_report_sha256=digest(RAW/"report.json"),
                original_launcher_sha256=digest(directory/"original-launch.json"),
                original_batch_exit_code=original["batch_exit_code"],original_child_exit_codes=original["child_exit_codes"],
                launcher_sha256=digest(directory/"batch.json"),repeat_count=len(cases),cases=cases)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--geometry",action="store_true");action.add_argument("--case");action.add_argument("--check",action="store_true")
    action.add_argument("--write",action="store_true");parser.add_argument("--folder",type=Path)
    parser.add_argument("--repetitions",action="store_true",help="Audit the independent serial re-runs and their host process exits")
    args=parser.parse_args()
    if args.folder and not args.case:parser.error("--folder requires --case")
    if args.repetitions and not (args.check or args.write):parser.error("--repetitions requires --check or --write")
    if args.geometry:print("PASS",confirm_geometry(),"distinct physical warehouses, each with 30 palletized addresses")
    elif args.case:print(json.dumps(run(args.folder,args.case),indent=2))
    else:
        result=check_repetitions() if args.repetitions else run()
        out=(RAW/"repetitions" if args.repetitions else RAW)/"report.json"
        if args.write:out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
        else:require(matches(result,read(out)),"Archived all-address evidence differs from raw recording")
        if args.repetitions:print("PASS",result["repeat_count"],"separate physically audited serial native repeats")
        else:print("PASS",result["native_trials"],"independent target trials,",result["completed_addresses"],"placements,",
                   len(result["finer"]),"finer-step comparisons")
