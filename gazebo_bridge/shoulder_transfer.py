"""Run a free-contact, wheel-driven 1 kg station transfer with finite Scout actuators."""
import argparse
import json
import math
import os
from pathlib import Path
import secrets
from gazebo_bridge.industrial_control import wheel_command
from gazebo_bridge.industrial_floor_course import pairs,save_rows,write as save,sha as digest
from gazebo_bridge.scout_shoulder_control import arm_forces,derive_plant
from scripts.provenance import source_sha256
from sim.shoulder_transfer import PLAN,DISTANCE,DESTINATION_X,MODEL,world_sdf

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"results/shoulder-transfer"
SOURCES=("sim/shoulder_transfer.py","sim/scout_shoulder_v2.py","sim/scout_industrial_pickup.py",
         "gazebo_bridge/shoulder_transfer.py","gazebo_bridge/scout_shoulder_control.py",
         "gazebo_bridge/industrial_control.py","gazebo_bridge/scout_shoulder_pickup.py","gazebo_bridge/crossing_contacts.py")


def displacement(t,start,end,travel):
    u=min(1.,max(0.,(t-start)/(end-start)))
    return travel*u*u*(3-2*u),travel*6*u*(1-u)/(end-start)


def evaluate(samples,hits):
    def contacts(needle):
        return {t for pair,times in hits.items() if "specimen::" in pair and needle in pair for t in times}
    source=contacts("source_table::");receiver=contacts(PLAN["receiver_selection"]);floor=contacts("ground::")
    pad={k:contacts("::pad_"+k+"::face") for k in ("l","r")}
    all_jaws=contacts("::pad_l::")|contacts("::pad_r::")
    window=lambda span:[r for r in samples if span[0]<=r["time_s"]<=span[1]]
    held=window(PLAN["transport_window_s"]);end=window(PLAN["terminal_window_s"])
    def ratio(rows,keys):return sum(round(s["time_s"],6) in keys for s in rows)/len(rows)
    carry_times={round(r["time_s"],6) for r in held}
    start=samples[0];last=end[-1]
    travel=held[0]["axle_x_m"]-held[-1]["axle_x_m"]
    case_travel=start["case_x_m"]-last["case_x_m"]
    withdrawal=samples[round(22/.01)-1]["axle_x_m"]-last["axle_x_m"]
    movement=math.dist(end[0]["case_xyz_m"],end[-1]["case_xyz_m"])
    bilateral=ratio(held,pad["l"]&pad["r"])
    receiving=ratio(end,receiver-source-all_jaws-floor)
    clearance=min(s["case_clearance_m"] for s in held)
    pitch=max(abs(r["pitch_deg"]) for r in samples)
    wheel=max(r["wheel_radius_error_m"] for r in samples)
    gates=dict(source_supported=ratio(window((.1,.8)),source)>.95,
        bilateral_in_transit=bilateral>=PLAN["minimum_contact_fraction"],
        clear_of_both_stations=not bool(carry_times&(source|receiver)),
        completely_lifted=clearance>=PLAN["minimum_transport_clearance_m"],
        axle_carried=travel>=PLAN["min_axle_travel_during_transport_m"],
        payload_transferred=case_travel>=PLAN["minimum_case_travel_m"],
        independent_receiver_support=receiving>=PLAN["minimum_contact_fraction"],
        receiver_position=abs(last["case_x_m"]-DESTINATION_X)<=PLAN["receiver_axial_tolerance_m"],
        released_and_withdrawn=withdrawal>=PLAN["minimum_withdrawal_m"] and not bool({round(r["time_s"],6) for r in end}&all_jaws),
        terminal_case_settled=movement<PLAN["max_terminal_case_motion_m"],
        never_hit_floor=not floor,balanced=pitch<=PLAN["max_pitch_deg"],wheels_supported=wheel<=PLAN["max_wheel_radius_error_m"])
    metrics=dict(axle_transport_m=travel,case_transport_m=case_travel,axle_withdrawal_m=withdrawal,terminal_case_motion_m=movement,
        min_carry_clearance_m=clearance,bilateral_fraction=bilateral,receiver_only_fraction=receiving,
        final_case_xyz_m=last["case_xyz_m"],peak_pitch_deg=pitch,max_wheel_radius_error_m=wheel,
        source_final_contact_s=max(source,default=None),receiver_first_contact_s=min(receiver,default=None),
        last_pad_contact_s=max(all_jaws,default=None),grip_first_bilateral_s=min(pad["l"]&pad["r"],default=None))
    return gates,metrics


def run(out,step,opened,authority=None):
    import gzip
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_floor_live import bind_world_links
    from gazebo_bridge.scout_shoulder_pickup import ramp
    from gazebo_bridge.scout_place_trial import half_z
    from sim.scout_floor_scene import scene_from_world
    assert json.loads((DEST/"plan.json").read_bytes())==PLAN
    out.mkdir(parents=True,exist_ok=False)
    rid=authority.run_id if authority else "shoulder-transfer-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=rid
    world=world_sdf(step);plant=derive_plant(world)
    path=out/"world.sdf";path.write_bytes(world)
    scene=scene_from_world(world);scene["scenarios"]=["shoulder-transfer"];scene.pop("trajectory",None);save(out/"geometry.json",scene)
    fixture=gz.TestFixture(str(path.resolve()));monitor=ContactRecorder()
    frames=[];samples=[];joints={};links={};efforts={};errors=[];applied_steps=[]
    arm_names=[key+"_"+side for side in ("l","r") for key in ("shoulder","deck_pivot","elbow","wrist_pitch","close")]
    cadence=round(.01/step)
    def advance(info,ecm):
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not joints:
                links.update(bind_world_links(world,ecm));body=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"balance_scout"))
                for k in ("body","left","right","specimen"):links[k].enable_velocity_checks(ecm)
                for key in ("left_drive","right_drive",*arm_names):joints[key]=joint_handle(body,key,ecm)
            if not joints["left_drive"].velocity(ecm):return
            pitch=links["body"].world_pose(ecm).rot().pitch()
            arm={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arm_names}
            sampled = bool(n and n%cadence==0)
            if authority:
                authority.advance(t)
            else:
                lift=ramp(t,PLAN["lift_schedule_s"]);grip=0. if opened else ramp(t,PLAN["grip_schedule_s"])
                efforts.update(arm_forces(plant,arm,pitch,lift,grip))
            if sampled:
                poses={k:pose_vector(v,ecm) for k,v in links.items()};case=poses["specimen"]
                axle=sum(poses[k][0] for k in ("left","right"))/2
                vx=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                omega=links["body"].world_angular_velocity(ecm).y()
                move,vel=displacement(t,*PLAN["wheel_travel_s"],-DISTANCE)
                depart,depart_v=displacement(t,*PLAN["withdrawal_s"],-PLAN["withdrawal_m"])
                clearance=case[2]-half_z(case,plant.specimen_size)-plant.support_top
                goal,goal_v=move+depart,vel+depart_v
                if authority:
                    authority.observe(dict(tick=n//cadence,time_s=t,axle_x_m=axle,axle_speed_mps=vx,
                        pitch_rad=pitch,pitch_rate_radps=omega,case_x_m=case[0],case_clearance_m=clearance))
                else:
                    torque=wheel_command(plant.config,axle,vx,pitch,omega,goal,goal_v)
                    efforts["left_drive"]=efforts["right_drive"]=torque
            if authority:
                authority.mark_application()
                lift,grip=authority.arm_targets
                efforts.update(arm_forces(plant,arm,pitch,lift,grip))
                for side in ("left_drive","right_drive"):
                    efforts[side]=authority.motor(joints[side].velocity(ecm)[0],plant.limits[side])
                if sampled:
                    goal,goal_v=authority.position_reference
                    torque=efforts["left_drive"]
            if sampled:
                telemetry=dict(axle_x_m=axle,axle_speed_mps=vx,axle_goal_m=goal,axle_reference_velocity_mps=goal_v,
                    pitch_deg=math.degrees(pitch),wheel_torque_nm=torque,case_x_m=case[0],case_xyz_m=case[:3],
                    case_clearance_m=clearance,
                    wheel_radius_error_m=max(abs(poses[k][2]-plant.wheel_radius) for k in ("left","right")),
                    lift_fraction=lift,grip_fraction=grip,applied_efforts=dict(efforts))
                if authority:
                    telemetry.update(authority.fields(),pitch_rad=pitch,pitch_rate_radps=omega,
                                     wheel_rates_radps=[joints[k].velocity(ecm)[0] for k in ("left_drive","right_drive")])
                tick=n//cadence;samples.append(dict(tick=tick,time_s=t,**telemetry))
                if tick%4==0:frames.append(dict(seq=len(frames)+1,time_s=t,session_id=rid,links=list(poses),poses=list(poses.values()),telemetry=telemetry))
            for k,value in efforts.items():joints[k].set_force(ecm,[value])
            if authority:
                applied_steps.append(dict(iteration=n,time_s=t,host_actuation_ns=authority.applied_ns,
                    command_tick=None if authority.latched or not authority.current else authority.last_tick,
                    wheel_authority=authority.owner, lift_fraction=lift,grip_fraction=grip,pitch_rad=pitch,
                    arm_joint_state=arm,wheel_rates_radps=[joints[k].velocity(ecm)[0] for k in ("left_drive","right_drive")],
                    applied_efforts=dict(efforts)))
        except Exception as exc:errors.append(exc)
    fixture.on_pre_update(advance);fixture.finalize()
    success=fixture.server().run(True,round(PLAN["duration_s"]/step)+1,False)
    raw=monitor.finish(out)
    if authority:
        # The complete original protobuf packets remain the independent contact oracle.
        (out/"contacts.json").unlink()
    if errors:raise errors[0]
    assert success and len(samples)==round(PLAN["duration_s"]/.01) and len(frames)==len(samples)//4
    for k,rows in (("frames",frames),("control",samples)):save_rows(out/(k+".ndjson.gz"),rows)
    if authority:
        save_rows(out/"actuation.ndjson.gz",applied_steps)
    hits=pairs(raw["contacts"]);(out/"contact-times.json.gz").write_bytes(gzip.compress(json.dumps(hits,separators=(",",":")).encode(),mtime=0))
    gates,metrics=evaluate(samples,hits)
    receipt=dict(schema="loadwise-shoulder-transfer/1",run_id=rid,model=MODEL,mode=authority.mode if authority else "HOST REFERENCE",
                 status="PASS" if all(gates.values()) else "FAIL",policy="open-gripper" if opened else "opposed-grip",
                 timestep_s=step,physics="Gazebo Sim 8 / DART",plant=plant.mechanics,frames=len(frames),control_samples=len(samples),
                 plan_sha256=digest(DEST/"plan.json"),source_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},
                 files_sha256={p.name:digest(p) for p in out.iterdir() if p.is_file()},gates=gates,metrics=metrics)
    if authority:
        import platform
        import sys
        import subprocess
        packages={}
        for pattern in ("gz-sim8-*.json","dartsim-cpp-*.json","gz-physics7-*.json"):
            for file in (Path(sys.prefix)/"conda-meta").glob(pattern):
                package=json.loads(file.read_bytes())
                packages[package["name"]]=[package["version"],package["build"]]
        git=lambda *args:subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
        receipt.update(host_os=platform.platform(),python=sys.version,physics_packages=packages,
            git_revision=git("rev-parse","HEAD"),dirty=bool(git("status","--porcelain","--untracked-files=no")),
            physics_samples=len(applied_steps),authority=authority.summary(),policy="registered-transfer",source_sha256_lf={**receipt["source_sha256_lf"],
            "gazebo_bridge/transfer_authority.py":source_sha256(ROOT/"gazebo_bridge/transfer_authority.py")})
    save(out/"receipt.json",receipt)
    print(json.dumps({k:receipt[k] for k in ("run_id","status","policy","gates","metrics")}),flush=True)
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--step",type=float,choices=(.001,.0005),default=.001);p.add_argument("--open-gripper",action="store_true")
    a=p.parse_args();run(a.out,a.step,a.open_gripper)
