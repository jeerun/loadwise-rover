"""Measure impact, captive free-cargo containment and active self-righting in the Gazebo solver."""
import argparse
import gzip
import itertools
import json
import math
import os
import secrets
from pathlib import Path
from gazebo_bridge import industrial_floor_course as io
from gazebo_bridge.industrial_control import arm_forces, derive_plant, wheel_command
from sim import industrial_retention as design
from sim import scout_industrial_pickup as rig

SIGNS=tuple(itertools.product((-1,1),repeat=3))


def axes(q):
    x,y,z,w=q
    return ((1-2*y*y-2*z*z,2*(x*y+z*w),2*(x*z-y*w)),
            (2*(x*y-z*w),1-2*x*x-2*z*z,2*(y*z+x*w)),
            (2*(x*z+y*w),2*(y*z-x*w),1-2*x*x-2*y*y))


def specimen_clearance(body,case):
    ba,ca=axes(body[3:]),axes(case[3:])
    delta=[case[i]-body[i] for i in range(3)]
    position=[sum(b*d for b,d in zip(axis,delta)) for axis in ba]
    # Absolute projection of each physical case half-extent on each measured
    # body axis gives exactly the two extreme corner coordinates on that axis.
    margins=[]
    for axis,coord,center,dimension in zip(ba,position,design.CENTER,design.INSIDE):
        half=sum(abs(sum(a*b for a,b in zip(axis,other)))*extent/2. for other,extent in zip(ca,rig.CASE_SIZE))
        margins.extend(((coord-half)-(center-dimension/2.),(center+dimension/2.)-(coord+half)))
    ground=case[2]-sum(abs(axis[2])*extent/2. for axis,extent in zip(ca,rig.CASE_SIZE))
    return min(margins),ground,position


def pair_times(contacts,*required):
    return {s for key,seq in contacts.items() if all(word in key for word in required) for s in seq}


def assess(rows,contacts):
    g=design.GATE
    impact=pair_times(contacts,"impact_cart::","balance_scout::body::")
    wheel={s:pair_times(contacts,"ground::","balance_scout::"+s+"::tire") for s in ("left","right")}
    bottom=pair_times(contacts,"ground::","specimen::")
    foot=pair_times(contacts,"ground::","_lever::foot")
    protected=pair_times(contacts,"specimen::","keeper_")
    fallen_contact=pair_times(contacts,"ground::","balance_scout::body::")|pair_times(contacts,"ground::","balance_scout::upper_")
    end=[r for r in rows if r["t"]>=design.DURATION-g["final_window_s"]]
    close=lambda r,times:any(round(r["t"]+d,6) in times for d in (-.001,-.0005,0.))
    support_fraction={k:sum(close(r,ts) for r in end)/len(end) for k,ts in wheel.items()}
    before=[r for r in rows if impact and min(impact)-.10<=r["t"]<=min(impact)]
    last_entry=next((r["t"] for r in reversed(rows) if abs(r["pitch_deg"])>g["upright_deg"] or
                    abs(r["axle_vx"])>g["max_terminal_speed_mps"] or max(map(abs,r["strut_angles_rad"]))>g["max_folded_angle_rad"]),None)
    summary=dict(max_abs_tilt_deg=max(abs(r["pitch_deg"]) for r in rows),impact_s=min(impact) if impact else None,
                 maximum_preimpact_cart_speed_mps=max((abs(r["cart_vx_mps"]) for r in before),default=0.),
                 first_settled_fall_s=next((r["t"] for r in rows if r["phase"] in ("deploy","passive")),None),
                 first_wheel_catch_s=next((r["t"] for r in rows if r["phase"]=="catch"),None),
                 continuous_qualified_upright_from_s=round(last_entry+.01,6) if last_entry is not None and last_entry<design.DURATION else None,
                 final_pitch_deg=rows[-1]["pitch_deg"],terminal_max_abs_pitch_deg=max(abs(r["pitch_deg"]) for r in end),
                 max_terminal_speed_mps=max(abs(r["axle_vx"]) for r in end),min_case_floor_clearance_m=min(r["minimum_case_ground_m"] for r in rows),
                 minimum_case_to_envelope_margin_m=min(r["minimum_keeper_margin_m"] for r in rows),
                 max_case_center_motion_body_frame_m=max(math.dist(r["case_local_m"],rows[0]["case_local_m"]) for r in rows),
                 case_floor_contact_steps=len(bottom),case_keeper_contact_steps=len(protected),foot_floor_contact_steps=len(foot),
                 wheel_support_fraction=support_fraction,max_applied_strut_torque_nm=max(max(map(abs,r["strut_torques_nm"])) for r in rows))
    gates=dict(impact=bool(impact) and summary["maximum_preimpact_cart_speed_mps"]>=g["minimum_preimpact_speed_mps"],
               fallen=summary["max_abs_tilt_deg"]>=g["min_fall_deg"] and summary["first_settled_fall_s"] is not None and bool(fallen_contact),
               contained=bool(protected) and not bottom and summary["min_case_floor_clearance_m"]>=g["minimum_case_floor_clearance_m"] and
                         summary["minimum_case_to_envelope_margin_m"]>=-g["max_case_envelope_excursion_m"],
               recovered=bool(foot) and summary["continuous_qualified_upright_from_s"] is not None and
                         summary["continuous_qualified_upright_from_s"]<=design.DURATION-g["final_window_s"] and
                         min(support_fraction.values())>=g["min_tyre_contact_fraction"] and
                         min(r["foot_gap_m"] for r in end)>=g["min_unsupported_pad_height_m"])
    return gates,summary


def run(out,step,keeper,policy):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_floor_live import bind_world_links
    from sim.scout_floor_scene import scene_from_world
    if json.loads((design.DEST/"plan.json").read_bytes())!=json.loads(json.dumps(design.plan())):raise ValueError("Changed frozen recovery gates")
    out.mkdir(parents=True,exist_ok=False)
    sid="industrial-recovery-"+secrets.token_hex(8);os.environ["GZ_PARTITION"]=sid
    world=design.make_world(step,keeper);path=out/"world.sdf";path.write_bytes(world)
    geo=scene_from_world(world);geo["scenarios"]=["protected-recovery"];geo.pop("trajectory",None);io.write(out/"geometry.json",geo)
    base=derive_plant(rig.make_world(step))
    fixture=gz.TestFixture(str(path.resolve()));recorder=ContactRecorder()
    arm_names=[k+"_"+s for s in ("l","r") for k in ("shoulder","elbow","wrist_pitch","close")]
    g=design.GATE;links={};joints={};forces={};samples=[];frames=[];errors=[]
    phase="armed";command=0.;wheel=0.;xref=0.;settled=0;worst_margin=math.inf;worst_floor=math.inf
    def tick(info,ecm):
        nonlocal phase,command,wheel,xref,settled,worst_margin,worst_floor
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not links:
                links.update(bind_world_links(world,ecm))
                scene=gz.World(gz.world_entity(ecm))
                robot=gz.Model(scene.model_by_name(ecm,"balance_scout"))
                cart=gz.Model(scene.model_by_name(ecm,"impact_cart"))
                for name in ("body","left","right","bumper_cart"):links[name].enable_velocity_checks(ecm)
                for name in ("left_drive","right_drive","left_hinge","right_hinge",*arm_names):
                    joints[name]=joint_handle(robot,name,ecm)
                joints["launch_guide"]=joint_handle(cart,"launch_guide",ecm)
            if not joints["launch_guide"].velocity(ecm) or not joints["left_drive"].velocity(ecm):return
            body=pose_vector(links["body"],ecm);case=pose_vector(links["specimen"],ecm)
            margin,ground,rel=specimen_clearance(body,case)
            worst_margin=min(worst_margin,margin);worst_floor=min(worst_floor,ground)
            up=axes(body[3:])[2];pitch=math.atan2(up[0],up[2]);deg=math.degrees(pitch)
            ang=[joints[s+"_hinge"].position(ecm)[0] for s in ("left","right")]
            vel=[joints[s+"_hinge"].velocity(ecm)[0] for s in ("left","right")]
            arm_state={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arm_names}
            forces.update(arm_forces(base,arm_state,pitch,0.,0.))
            cart_x=links["bumper_cart"].world_pose(ecm).pos().x()
            cart_v=links["bumper_cart"].world_linear_velocity(ecm).x()
            target_v=0. if t<.5 else -2.45 if t<1.33 else max(-.75,min(1.5,3*(design.CART_X-cart_x)))
            forces["launch_guide"]=max(-240.,min(240.,160.*(target_v-cart_v)))
            every=round(.01/step)
            if n and n%every==0:
                i=n//every
                all_poses={k:pose_vector(v,ecm) for k,v in links.items()}
                x=(all_poses["left"][0]+all_poses["right"][0])/2.
                vx=sum(links[s].world_linear_velocity(ecm).x() for s in ("left","right"))/2.
                rate=links["body"].world_angular_velocity(ecm).y()
                if phase=="armed" and t>.5 and (abs(vx)>.28 or abs(deg)>12.):phase="tripped"
                if phase=="tripped":
                    settled=settled+1 if abs(deg)>=g["min_fall_deg"] and abs(rate)<=g["settled_rate_radps"] else 0
                    if settled*.01>=g["min_settled_s"]:
                        phase="deploy" if policy=="active" else "passive";xref=x
                if phase=="deploy":
                    command=max(-2.75,command-.009)
                    if abs(deg)<19.:
                        phase="catch";xref=x
                if phase=="catch":command=min(0.,command+.012)
                wheel=wheel_command(base.config,x,vx,links["body"].world_pose(ecm).rot().pitch(),rate,xref,0.) if phase in ("armed","catch","passive") else 0.
                gap=min(all_poses[s+"_lever"][2]+design.LENGTH*axes(all_poses[s+"_lever"][3:])[2][2]-design.PAD for s in ("left","right"))
            for j,side in enumerate(("left","right")):
                forces[side+"_hinge"]=max(-design.HINGE_NM,min(design.HINGE_NM,400.*(command-ang[j])-25.*vel[j]))
                forces[side+"_drive"]=wheel
            for k,effort in forces.items():joints[k].set_force(ecm,[effort])
            if n and n%every==0:
                r=dict(t=t,tick=i,phase=phase,pitch_deg=deg,pitch_rate_radps=rate,axle_x_m=x,axle_vx=vx,
                       cart_x_m=cart_x,cart_vx_mps=cart_v,cart_force_n=forces["launch_guide"],strut_target_rad=command,
                       strut_angles_rad=ang,strut_torques_nm=[forces[s+"_hinge"] for s in ("left","right")],
                       wheel_torque_nm=wheel,foot_gap_m=gap,minimum_keeper_margin_m=worst_margin,
                       minimum_case_ground_m=worst_floor,case_local_m=rel)
                samples.append(r);worst_margin=worst_floor=math.inf
                if i%4==0:frames.append(dict(time_s=t,seq=i//4,session_id=sid,links=list(all_poses),poses=list(all_poses.values()),telemetry=r))
        except Exception as e:errors.append(e)
    fixture.on_pre_update(tick);fixture.finalize()
    done=fixture.server().run(True,round(design.DURATION/step)+1,False)
    raw=recorder.finish(out)
    if errors:raise errors[0]
    if not done or len(samples)!=round(design.DURATION/.01):raise ValueError("Incomplete solver trace")
    contacts=io.pairs(raw["contacts"])
    (out/"contact-times.json.gz").write_bytes(gzip.compress(json.dumps(contacts,separators=(",",":")).encode(),mtime=0))
    (out/"contacts.json").unlink()
    io.save_rows(out/"control.ndjson.gz",samples);io.save_rows(out/"frames.ndjson.gz",frames)
    gates,summary=assess(samples,contacts)
    receipt=dict(schema="loadwise-industrial-retention/1",model=design.MODEL,base_model=rig.MODEL,mode="HOST REFERENCE",run_id=sid,step_s=step,
                 engine="Gazebo Sim 8.10.0, DART 6.19.5",keeper=keeper,recovery=policy,pose_count=len(frames),control_samples=len(samples),
                 gates=gates,summary=summary,plan_sha256=io.sha(design.DEST/"plan.json"),
                 source_sha256_lf={k:io.source_sha256(rig.ROOT/k) for k in ("sim/industrial_retention.py","gazebo_bridge/industrial_retention.py","gazebo_bridge/industrial_control.py","sim/scout_industrial_pickup.py")},
                 recorded_sha256={p.name:io.sha(p) for p in out.iterdir() if p.is_file()})
    io.write(out/"receipt.json",receipt);print(json.dumps(dict(run_id=sid,gates=gates,summary=summary)),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--keeper",choices=("closed","open","contact-ablation"),default="closed")
    cli.add_argument("--policy",choices=("active","off"),default="active")
    cli.add_argument("--step",type=float,choices=(.001,.0005),default=.001)
    options=cli.parse_args();run(options.out,options.step,options.keeper,options.policy)
