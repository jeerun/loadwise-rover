"""Test a dedicated finite-force prismatic foot module on the unloaded factory Scout."""
import argparse
import base64
import gzip
import json
import math
import os
import secrets
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge import industrial_floor_course as files
from gazebo_bridge.industrial_control import arm_forces, derive_plant, wheel_command
from gazebo_bridge.industrial_push_off import ground_gaps, shapes
from sim import scout_industrial_pickup as base
from sim.balancing_scout import add_shape
from sim.industrial_retention import model_joint
from sim.scout_world import box, contact_sensor


MODEL="industrial-scout-linear-foot-v1"
DEST=base.ROOT/"results/industrial-linear-hop"
T_END=6.
STROKE=.185
RATED_N=1100.
POWER_W=850.
SLEW_NPS=12500.
DRIVE_N=750.
PLAN=dict(model=MODEL,base=base.MODEL,free_payload_kg=0.,setup="Two guided linear feet outside the cylindrical drive wheels, free chassis on a flat collision floor.",
          orientation="World +Z upward, slider extension downward. Opposed lateral mounting. Zero longitudinal joint offset.",
          effort_per_foot_n=RATED_N,commanded_push_per_foot_n=DRIVE_N,max_abs_mechanical_power_per_foot_w=POWER_W,
          force_slew_n_per_s=SLEW_NPS,travel_m=STROKE,spring="none",initial_state="resting upright, sliders retracted",
          launch="At 1.55 s request one push only if both measured feet touch the floor. Retract once each slider has extended through 137 mm or after 0.24 s.",
          gates=dict(min_consecutive_flight_s=.020,min_full_vehicle_clearance_m=.002,terminal_window_s=.5,max_terminal_pitch_deg=4.,
                     max_terminal_axle_speed_mps=.07,min_end_wheel_contact_fraction=.95,max_final_extension_m=.008,
                     min_terminal_foot_clearance_m=.020,repeat_apex_delta_m=.010,repeat_flight_duration_delta_s=.016),
          sensor="Positive ground contacts sampled at every solver step, all moving collider clearances checked independently at 500 Hz.",
          control="100Hz longitudinal wheel feedback, coast while both wheels clear the floor; torque-limited neutral arm servos. Host reference controller.",
          comparison="Same assembled SDF with launch disabled. Active runs at 1.0 and 0.5 ms with identical motor limits and schedule.")


def world(step,keep_source=False):
    root=ET.fromstring(base.make_world(step));scene=root.find("world");scene.set("name","linear_foot_study")
    if not keep_source:
        for name in ("specimen","source_table"):scene.remove(scene.find(f"model[@name='{name}']"))
    floor=scene.find("model[@name='ground']/link");contact_sensor(floor,"ground")
    robot=scene.find("model[@name='balance_scout']");body=robot.find("link[@name='body']")
    fixed=[]
    for label,sign in (("left",1),("right",-1)):
        y=sign*.423
        fixed.extend([(label+"_mount",.82,(0.,sign*.346,.185),(.095,.174,.045)),
                      (label+"_front_guide",1.12,(.041,y,.119),(.029,.072,.205)),
                      (label+"_rear_guide",1.12,(-.041,y,.119),(.029,.072,.205)),
                      (label+"_motor_head",.68,(0.,y,.239),(.111,.082,.043))])
        slider=ET.SubElement(robot,"link",name=label+"_foot")
        ET.SubElement(slider,"pose").text=base.numbers((0.,y,.065,0.,0.,0.))
        moving=[("shoe",.48,(0.,0.,-.080),(.104,.076,.016)),("shaft",.62,(0.,0.,.015),(.039,.034,.174))]
        for name,mass,p,dim in moving:add_shape(slider,name,box(dim),p,".35 .39 .41" if name=="shaft" else ".13 .15 .16",.85)
        # The shared inertia writer accepts an SDF inertial node with the standard six entries.
        import copy
        slider.insert(0,copy.deepcopy(body.find("inertial")));base.inertia(slider,*base.box_group(moving))
        model_joint(robot,label+"_extension","prismatic","body",label+"_foot","0 0 -1",0.,STROKE,RATED_N,1.6)
    for name,mass,p,dim in fixed:add_shape(body,name,box(dim),p,".31 .39 .42",.72)
    base.inertia(body,*base.box_group((*base.CHASSIS,*fixed)))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


def evaluate(rows,events,dt):
    hits={round(t/dt) for pair,ts in events.items() if "ground::" in pair and "balance_scout::" in pair for t in ts}
    sensors={}
    for side in ("left","right"):
        for suffix,target in (("tire",side+"::tire"),("shoe",side+"_foot::shoe")):
            sensors[side+"_"+suffix]={round(t/dt) for pair,ts in events.items() if "ground::" in pair and "::"+target in pair for t in ts}
    limit=PLAN["gates"];runs=[];start=None;lasttime=None;minlast=0.
    for r in rows:
        t=r["t"];tick=round(t/dt);interval=round(.002/dt)
        clear=(t>=1.55 and min(minlast,r["minimum_collider_z_m"])>limit["min_full_vehicle_clearance_m"] and
               all(i not in hits for i in range(tick-interval+1,tick+1)))
        if clear and start is None:start=round(t-.002,6)
        if not clear and start is not None:runs.append([start,lasttime]);start=None
        lasttime=t;minlast=r["minimum_collider_z_m"]
    if start is not None:runs.append([start,lasttime])
    longest=max((round(b-a,6) for a,b in runs),default=0.)
    end=[r for r in rows if r["t"]>=T_END-limit["terminal_window_s"]]
    frac={s:sum(round(r["t"]/dt) in sensors[s+"_tire"] for r in end)/len(end) for s in ("left","right")}
    landed=all((min(frac.values())>=limit["min_end_wheel_contact_fraction"],
                max(abs(r["pitch_deg"]) for r in end)<=limit["max_terminal_pitch_deg"],
                max(abs(r["vx_mps"]) for r in end)<=limit["max_terminal_axle_speed_mps"],
                max(max(r["slider_m"]) for r in end)<=limit["max_final_extension_m"],
                min(r["min_foot_z_m"] for r in end)>=limit["min_terminal_foot_clearance_m"]))
    eligible=[r for r in rows if r["t"]>=1.55]
    apex=max(eligible,key=lambda r:r["minimum_collider_z_m"])
    return dict(whole_machine_airborne=longest>=limit["min_consecutive_flight_s"],terminal_balance=landed,
                full_vehicle_airborne_intervals_s=runs,longest_full_vehicle_airborne_s=longest,
                max_minimum_whole_machine_gap_m=apex["minimum_collider_z_m"],apex_time_s=apex["t"],
                maximum_lower_tyre_floor_gap_m=max(r["min_tire_z_m"] for r in eligible),
                maximum_foot_force_n=max(max(map(abs,r["slider_force_n"])) for r in rows),
                peak_abs_motor_power_w=max(max(map(abs,r["mechanical_power_w"])) for r in rows),
                peak_abs_pitch_deg=max(abs(r["pitch_deg"]) for r in rows),end_wheel_contact_fraction=frac,
                end_max_abs_speed_mps=max(abs(r["vx_mps"]) for r in end),
                first_shoe_ground_contact_s={s:(min(sensors[s+"_shoe"])*dt if sensors[s+"_shoe"] else None) for s in ("left","right")},
                first_drive_s=next((r["t"] for r in rows if r["phase"]=="push"),None))


def run(out,dt,enabled,session=None,on_completed=None):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_floor_live import bind_world_links
    from sim.scout_floor_scene import scene_from_world
    if json.loads((DEST/"plan.json").read_bytes())!=PLAN:raise ValueError("The registered experiment has changed")
    out.mkdir(parents=True,exist_ok=False);sid="linear-hop-"+secrets.token_hex(8);os.environ["GZ_PARTITION"]=sid
    sdf=world(dt);qualified=world(dt,True)
    robot_path="world/model[@name='balance_scout']"
    if ET.tostring(ET.fromstring(sdf).find(robot_path))!=ET.tostring(ET.fromstring(qualified).find(robot_path)):
        raise ValueError("Balance model and simulated robot differ")
    plant=derive_plant(qualified);path=out/"world.sdf";path.write_bytes(sdf)
    if session is not None:session.configure("wheels",plant.config)
    scene=scene_from_world(sdf);scene["scenarios"]=["industrial-linear-hop"];scene.pop("trajectory",None);files.write(out/"geometry.json",scene)
    fixture=gz.TestFixture(str(path.resolve()));rec=ContactRecorder();solids=shapes(sdf)
    links={};joints={};forces={};rows=[];frames=[];errors=[];phase="rest";wheel=0.;launched_at=None
    native_commands=[]
    sides=("left","right");arms=[key+"_"+s for s in ("r","l") for key in ("shoulder","elbow","wrist_pitch","close")]
    def tick(info,ecm):
        nonlocal phase,wheel,launched_at
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*dt
            if not links:
                links.update(bind_world_links(sdf,ecm));robot=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"balance_scout"))
                for k in ("body","left","right"):links[k].enable_velocity_checks(ecm)
                for k in (*arms,"left_drive","right_drive","left_extension","right_extension"):joints[k]=joint_handle(robot,k,ecm)
            if not joints["left_extension"].velocity(ecm):return
            pitch=links["body"].world_pose(ecm).rot().pitch();rate=links["body"].world_angular_velocity(ecm).y()
            forces.update(arm_forces(plant,{k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arms},pitch,0.,0.))
            x=sum(links[s].world_pose(ecm).pos().x() for s in sides)/2
            vx=sum(links[s].world_linear_velocity(ecm).x() for s in sides)/2
            q=[joints[s+"_extension"].position(ecm)[0] for s in sides];v=[joints[s+"_extension"].velocity(ecm)[0] for s in sides]
            if n%round(.01/dt)==0:
                tire_gap=max(0.,min(links[s].world_pose(ecm).pos().z() for s in sides)-base.WHEEL_RADIUS)
                if session is None:
                    wheel=0. if tire_gap>.002 else wheel_command(plant.config,x,vx,pitch,rate)
                elif n:
                    measured={k:pose_vector(v,ecm) for k,v in links.items()}
                    gaps=ground_gaps(measured,solids)
                    # This model has two prismatic feet and no rotary righting hinges.
                    obs=(t,x,vx,pitch,rate,0.,0.,pitch,gaps["body"],
                         min(gaps[s+"_foot"] for s in sides),tire_gap,0.,0.)
                    cmd=session.decide(n//round(.01/dt),obs)
                    wheel=cmd["wheel_torque_nm"]
            if enabled and .45<=t<1.55:phase="place"
            if enabled and phase=="place" and t>=1.55:
                shoes=[links[s+"_foot"].world_pose(ecm).pos().z()-.088*math.cos(pitch) for s in sides]
                phase="push" if max(shoes)<.002 and max(map(abs,v))<.2 else "retract"
                if phase=="push":launched_at=t
            if phase=="push" and (min(q)>=.137 or t>=launched_at+.24):phase="retract"
            outforce=[];power=[]
            for k,s in enumerate(sides):
                joint=s+"_extension";goal=0.
                if phase=="place":goal=.106*max(0.,min(1.,(t-.45)/.72))
                desired=DRIVE_N if phase=="push" else 5200.*(goal-q[k])-90.*v[k]
                cap=min(RATED_N,POWER_W/max(.01,abs(v[k])))
                prev=forces.get(joint,0.);command=min(prev+SLEW_NPS*dt,max(prev-SLEW_NPS*dt,desired))
                forces[joint]=min(cap,max(-cap,command));forces[s+"_drive"]=wheel
                outforce.append(forces[joint]);power.append(forces[joint]*v[k])
            for key,effort in forces.items():joints[key].set_force(ecm,[effort])
            if session is not None and n and n%round(.01/dt)==0:
                native_commands.append(dict(tick=cmd["tick"],t=t,observation=obs,left_drive_nm=forces["left_drive"],
                                            right_drive_nm=forces["right_drive"],tire_gap_m=tire_gap))
            if n and n%round(.002/dt)==0:
                poses={k:pose_vector(v,ecm) for k,v in links.items()};gap=ground_gaps(poses,solids)
                r=dict(t=t,phase=phase,x_m=x,vx_mps=vx,pitch_deg=math.degrees(pitch),minimum_collider_z_m=min(gap.values()),
                       min_tire_z_m=min(gap[s] for s in sides),min_foot_z_m=min(gap[s+"_foot"] for s in sides),
                       slider_m=q,slider_rate_mps=v,slider_force_n=outforce,mechanical_power_w=power,wheel_torque_nm=wheel)
                rows.append(r)
                if n%round(.04/dt)==0:frames.append(dict(time_s=t,seq=len(frames)+1,session_id=sid,links=list(poses),poses=list(poses.values()),telemetry=r))
        except Exception as err:errors.append(err)
    fixture.on_pre_update(tick);fixture.finalize();done=fixture.server().run(True,round(T_END/dt)+1,False);raw=rec.finish(out)
    if errors:raise errors[0]
    if not done or len(rows)!=round(T_END/.002):raise ValueError("Missing physics samples")
    contacts=files.pairs(raw["contacts"]);(out/"contacts.json").unlink()
    files.save_rows(out/"control.ndjson.gz",rows);files.save_rows(out/"frames.ndjson.gz",frames)
    if session is not None:files.save_rows(out/"wheel-applications.ndjson.gz",native_commands)
    results=evaluate(rows,contacts,dt)
    r=dict(schema="loadwise-industrial-linear-hop/1",model=MODEL,mode="LIVE QNX" if session is not None else "HOST REFERENCE",run_id=sid,step_s=dt,enabled=enabled,
           mass_kg=plant.mechanics["unloaded_mass_kg"],outcome=results,poses=len(frames),control_samples=len(rows),
           plan_sha256=files.sha(DEST/"plan.json"),source_sha256_lf={k:files.source_sha256(base.ROOT/k) for k in ("gazebo_bridge/industrial_linear_hop.py","gazebo_bridge/industrial_push_off.py","sim/scout_industrial_pickup.py","gazebo_bridge/industrial_control.py")},
           recorded_sha256={p.name:files.sha(p) for p in out.iterdir() if p.is_file()})
    files.write(out/"receipt.json",r)
    # Close the native wire and persist the final guest IPC counters while the
    # Gazebo fixture and its transport subscriptions are still alive.
    if on_completed is not None:on_completed(r)
    print(json.dumps(dict(run_id=sid,mass_kg=r["mass_kg"],**results)),flush=True)
    return r


def verify():
    from gazebo_bridge.crossing_contacts import decode
    trials={}
    for name in ("active-1ms","active-0p5ms","off-1ms"):
        folder=DEST/name;r=json.loads((folder/"receipt.json").read_bytes());sdf=(folder/"world.sdf").read_bytes();dt=r["step_s"]
        if sdf!=world(dt) or files.sha(DEST/"plan.json")!=r["plan_sha256"] or any(files.sha(folder/k)!=v for k,v in r["recorded_sha256"].items()):
            raise ValueError("Source or sensor evidence changed")
        raw=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
        contacts=files.pairs(event for p in raw for event in decode(base64.b64decode(p,validate=True)))
        rows=files.load_rows(folder/"control.ndjson.gz")
        outcome=evaluate(rows,contacts,dt)
        if outcome!=r["outcome"] or outcome["maximum_foot_force_n"]>RATED_N or outcome["peak_abs_motor_power_w"]>POWER_W+.0001:
            raise ValueError("Physics gate or motor bound changed")
        solids=shapes(sdf)
        for i,f in enumerate(files.load_rows(folder/"frames.ndjson.gz"),1):
            poses=dict(zip(f["links"],f["poses"],strict=True));row=rows[20*i-1]
            if f["seq"]!=i or f["session_id"]!=r["run_id"] or f["telemetry"]!=row:raise ValueError("Pose/control source mismatch")
            gaps=ground_gaps(poses,solids)
            if abs(min(gaps.values())-row["minimum_collider_z_m"])>1e-8:raise ValueError("All-link clearance disagrees")
        trials[name]=dict(run_id=r["run_id"],step_s=dt,enabled=r["enabled"],kg=r["mass_kg"],receipt_sha256=files.sha(folder/"receipt.json"),**outcome)
    one,fine,off=[trials[k] for k in ("active-1ms","active-0p5ms","off-1ms")]
    apex=abs(one["max_minimum_whole_machine_gap_m"]-fine["max_minimum_whole_machine_gap_m"])
    flight=abs(one["longest_full_vehicle_airborne_s"]-fine["longest_full_vehicle_airborne_s"])
    return dict(schema="loadwise-industrial-linear-hop-review/1",model=MODEL,mode="HOST REFERENCE",trials=trials,
                apex_repeat_delta_m=apex,flight_repeat_delta_s=flight,
                reproduced=one["whole_machine_airborne"]==fine["whole_machine_airborne"] and one["terminal_balance"]==fine["terminal_balance"] and
                           apex<=PLAN["gates"]["repeat_apex_delta_m"] and flight<=PLAN["gates"]["repeat_flight_duration_delta_s"],
                same_mass_disabled_stays_grounded=not off["whole_machine_airborne"] and one["kg"]==off["kg"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--plan",action="store_true");parser.add_argument("--review",action="store_true")
    parser.add_argument("--check",action="store_true");parser.add_argument("--out",type=Path);parser.add_argument("--off",action="store_true")
    parser.add_argument("--step",type=float,choices=(.001,.0005),default=.001);args=parser.parse_args()
    if args.plan:DEST.mkdir(parents=True,exist_ok=True);files.write(DEST/"plan.json",PLAN)
    elif args.review:
        r=verify();p=DEST/"review.json"
        if args.check:
            if json.loads(p.read_bytes())!=r:raise ValueError("Review changed")
        else:files.write(p,r)
        print(json.dumps(r,allow_nan=False))
    elif args.out:run(args.out,args.step,not args.off)
    else:parser.error("Choose --plan, --review or --out")
