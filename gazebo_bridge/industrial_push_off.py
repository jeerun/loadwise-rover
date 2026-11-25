"""Measure whether a bounded opposed-strut push can produce real unsupported flight on level ground."""
import argparse
import base64
import gzip
import json
import math
import os
import secrets
from pathlib import Path
import xml.etree.ElementTree as ET
from gazebo_bridge import industrial_floor_course as io
from gazebo_bridge.industrial_control import arm_forces,derive_plant,wheel_command
from gazebo_bridge.industrial_retention import axes
from sim import industrial_retention as kit
from sim import scout_industrial_pickup as rig

DEST=rig.ROOT/"results/industrial-push-off"
HORIZON=7.
MW=350.
PLAN=dict(model="industrial-scout-strut-push-v1",parent=rig.MODEL,horizon_s=HORIZON,steps_s=[.001,.0005],
          case="empty carrier, two finite recovery struts, no cargo cradle",effort_ceiling_nm=kit.HINGE_NM,
          per_strut_mechanical_power_ceiling_w=MW,open_loop_target="Two opposing struts slowly move to 1.78 rad, sweep to 2.53 rad at 3 rad/s, then retract at 3 rad/s. The original finite wheel controller is enabled throughout.",
          flight="At least 20 ms of consecutive samples above 2 mm clearance for every vehicle collider with no positive ground contact in any intervening solver step.",
          stop="Both tyres contact floor in at least 95% of final 0.5s, peak absolute pitch <=4 degrees, axle speed <=0.07 m/s and strut tips >=20 mm above the floor.",
          lift="Report wheel height, whole-robot clearance, takeoff, landing and terminal balance independently.",
          negative="Same fixture and motors with both struts held folded.")


def world(step):
    root=ET.fromstring(kit.make_world(step));scene=root.find("world");scene.set("name","industrial_push_off")
    for name in ("impact_cart","specimen"):scene.remove(scene.find(f"model[@name='{name}']"))
    robot=scene.find("model[@name='balance_scout']");body=robot.find("link[@name='body']")
    for elem in list(body):
        if elem.get("name","").startswith("keeper_"):body.remove(elem)
    rig.inertia(body,*rig.box_group(rig.CHASSIS))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


def aim(t,enabled):
    if not enabled or t<.6:return 0.
    if t<2.4:return min(1.78,(t-.6)*1.1)
    if t<2.65:return 1.78+(t-2.4)*3.
    return max(0.,2.53-(t-2.65)*3.)


def shapes(data):
    robot=ET.fromstring(data).find("world/model[@name='balance_scout']");out=[]
    for link in robot.findall("link"):
        for shape in link.findall("collision"):
            a,b,c,r,p,y=rig.values(shape.findtext("pose","0 0 0 0 0 0"))
            cr,sr,cp,sp,cy,sy=math.cos(r),math.sin(r),math.cos(p),math.sin(p),math.cos(y),math.sin(y)
            ax=((cy*cp,sy*cp,-sp),(cy*sp*sr-sy*cr,sy*sp*sr+cy*cr,cp*sr),
                (cy*sp*cr+sy*sr,sy*sp*cr-cy*sr,cp*cr))
            geo=shape.find("geometry")
            if geo.find("sphere") is not None:kind="sphere";dims=(float(geo.findtext("sphere/radius")),)
            elif geo.find("cylinder") is not None:kind="cylinder";dims=(float(geo.findtext("cylinder/radius")),float(geo.findtext("cylinder/length")))
            else:kind="box";dims=rig.values(geo.findtext("box/size"))
            out.append((link.get("name"),shape.get("name"),(a,b,c),ax,kind,dims))
    return out


def ground_gaps(poses,solids):
    projected={name:tuple(v[2] for v in axes(pose[3:])) for name,pose in poses.items()}
    by_link={}
    for name,tag,p,ax,kind,dims in solids:
        up=projected[name]
        z=poses[name][2]+sum(a*b for a,b in zip(up,p))
        cosine=[sum(a*b for a,b in zip(up,axis)) for axis in ax]
        if kind=="sphere":extent=dims[0]
        elif kind=="box":extent=sum(abs(a)*b/2 for a,b in zip(cosine,dims))
        else:extent=abs(cosine[2])*dims[1]/2+dims[0]*math.sqrt(max(0.,1-cosine[2]**2))
        by_link[name]=min(by_link.get(name,math.inf),z-extent)
    return by_link


def evaluate(rows,contacts,dt):
    hits={round(t/dt) for pair,ts in contacts.items() if "ground::" in pair and "balance_scout::" in pair for t in ts}
    tyres={side:{round(t/dt) for pair,ts in contacts.items() if "ground::" in pair and f"::{side}::tire" in pair for t in ts} for side in ("left","right")}
    dt_s=.002
    valid=[];span=0.;best=0.;end_time=None
    for r in rows:
        tick=round(r["t"]/dt);count=round(dt_s/dt)
        if r["t"]>=2.35 and r["min_gap_m"]>.002 and all(s not in hits for s in range(tick-count+1,tick+1)):
            span+=dt_s
            if span>best:best,end_time=span,r["t"]
        else:span=0.
    end=[r for r in rows if r["t"]>=HORIZON-.5]
    fraction={k:sum(round(s["t"]/dt) in ts for s in end)/len(end) for k,ts in tyres.items()}
    stop=(min(fraction.values())>=.95 and max(abs(s["pitch_deg"]) for s in end)<=4. and max(abs(s["vx_mps"]) for s in end)<=.07 and
          min(s["min_strut_gap_m"] for s in end)>=.02)
    during=[r for r in rows if r["t"]>=2.35]
    return dict(whole_machine_airborne=best>=.019999,terminal_balance=stop,
                longest_contact_free_and_clear_s=round(best,6),longest_start_s=round(end_time-best,6) if end_time else None,
                longest_end_s=end_time,max_lower_tire_floor_gap_m=max(r["min_tire_gap_m"] for r in during),
                max_minimum_whole_machine_gap_m=max(r["min_gap_m"] for r in during),max_abs_pitch_deg=max(abs(r["pitch_deg"]) for r in rows),
                max_measured_strut_power_w=max(r["peak_shaft_w"] for r in rows),max_measured_strut_torque_nm=max(r["peak_strut_nm"] for r in rows),
                final_tyre_contact_fraction=fraction,final_peak_speed_mps=max(abs(r["vx_mps"]) for r in end))


def run(out,dt,enabled):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_floor_live import bind_world_links
    from sim.scout_floor_scene import scene_from_world
    if json.loads((DEST/"plan.json").read_bytes())!=PLAN:raise ValueError("Different frozen flight gates")
    out.mkdir(parents=True,exist_ok=False);sid="industrial-push-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=sid;sdf=world(dt);path=out/"world.sdf";path.write_bytes(sdf)
    scene=scene_from_world(sdf);scene["scenarios"]=["strut-push"];scene.pop("trajectory",None);io.write(out/"geometry.json",scene)
    solids=shapes(sdf);plant=derive_plant(rig.make_world(dt));fixture=gz.TestFixture(str(path.resolve()));rec=ContactRecorder()
    arms=[k+"_"+s for s in ("r","l") for k in ("shoulder","elbow","wrist_pitch","close")]
    links={};joints={};forces={};rows=[];frames=[];errors=[];wheel=0.
    def tick(info,ecm):
        nonlocal wheel
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*dt
            if not links:
                links.update(bind_world_links(sdf,ecm));robot=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"balance_scout"))
                for k in ("body","left","right"):links[k].enable_velocity_checks(ecm)
                for name in (*arms,"left_drive","right_drive","left_hinge","right_hinge"):joints[name]=joint_handle(robot,name,ecm)
            if not joints["left_hinge"].velocity(ecm):return
            pitch=links["body"].world_pose(ecm).rot().pitch();omega=links["body"].world_angular_velocity(ecm).y()
            state={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arms}
            forces.update(arm_forces(plant,state,pitch,0.,0.))
            vx=sum(links[s].world_linear_velocity(ecm).x() for s in ("left","right"))/2
            x=sum(links[s].world_pose(ecm).pos().x() for s in ("left","right"))/2
            if n%round(.01/dt)==0:wheel=wheel_command(plant.config,x,vx,pitch,omega)
            goal=aim(t,enabled);powers=[];torques=[]
            for side,sign in (("left",-1.),("right",1.)):
                key=side+"_hinge";q=joints[key].position(ecm)[0];v=joints[key].velocity(ecm)[0]
                bound=min(kit.HINGE_NM,MW/max(.01,abs(v)))
                tau=min(bound,max(-bound,400*(sign*goal-q)-25*v))
                forces[key]=tau;forces[side+"_drive"]=wheel;powers.append(abs(v*tau));torques.append(abs(tau))
            for k,value in forces.items():joints[k].set_force(ecm,[value])
            if n and n%round(.002/dt)==0:
                poses={k:pose_vector(v,ecm) for k,v in links.items()};gaps=ground_gaps(poses,solids)
                s=dict(t=t,x_m=x,vx_mps=vx,pitch_deg=math.degrees(pitch),min_gap_m=min(gaps.values()),
                       min_tire_gap_m=min(gaps["left"],gaps["right"]),min_strut_gap_m=min(gaps["left_lever"],gaps["right_lever"]),
                       peak_shaft_w=max(powers),peak_strut_nm=max(torques),command_angle_rad=goal,wheel_torque_nm=wheel)
                rows.append(s)
                if n%round(.04/dt)==0:frames.append(dict(time_s=t,seq=len(frames)+1,session_id=sid,links=list(poses),poses=list(poses.values()),telemetry=s))
        except Exception as e:errors.append(e)
    fixture.on_pre_update(tick);fixture.finalize();done=fixture.server().run(True,round(HORIZON/dt)+1,False);raw=rec.finish(out)
    if errors:raise errors[0]
    if not done or len(rows)!=round(HORIZON/.002):raise ValueError("Truncated push-off")
    contacts=io.pairs(raw["contacts"]);(out/"contacts.json").unlink()
    io.save_rows(out/"control.ndjson.gz",rows);io.save_rows(out/"frames.ndjson.gz",frames)
    receipt=dict(schema="loadwise-industrial-push/1",model=PLAN["model"],run_id=sid,enabled=enabled,step_s=dt,mode="HOST REFERENCE",
                 outcome=evaluate(rows,contacts,dt),source_sha256_lf={k:io.source_sha256(rig.ROOT/k) for k in ("gazebo_bridge/industrial_push_off.py","sim/industrial_retention.py")},
                 plan_sha256=io.sha(DEST/"plan.json"),recorded_sha256={p.name:io.sha(p) for p in out.iterdir() if p.is_file()})
    io.write(out/"receipt.json",receipt);print(json.dumps(receipt["outcome"]),flush=True)


def review():
    from gazebo_bridge.crossing_contacts import decode
    report={}
    for name in ("active-1ms","active-0p5ms","off-1ms"):
        folder=DEST/name;r=json.loads((folder/"receipt.json").read_bytes());rows=io.load_rows(folder/"control.ndjson.gz")
        if any(io.sha(folder/k)!=v for k,v in r["recorded_sha256"].items()) or (folder/"world.sdf").read_bytes()!=world(r["step_s"]):raise ValueError("Source changed")
        hits=io.pairs(e for pkt in json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
                      for e in decode(base64.b64decode(pkt,validate=True)))
        o=evaluate(rows,hits,r["step_s"])
        if o!=r["outcome"]:raise ValueError("Changed flight state")
        solids=shapes(world(r["step_s"]))
        for f in io.load_rows(folder/"frames.ndjson.gz"):
            g=ground_gaps(dict(zip(f["links"],f["poses"],strict=True)),solids)
            if f["session_id"]!=r["run_id"] or abs(f["telemetry"]["min_gap_m"]-min(g.values()))>1e-9:raise ValueError("Mismatched body or tyre gap")
        report[name]=dict(run_id=r["run_id"],step_s=r["step_s"],receipt_sha256=io.sha(folder/"receipt.json"),**o)
    return dict(schema="loadwise-powered-strut-review/1",model=PLAN["model"],trials=report,mode="HOST REFERENCE")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--plan",action="store_true");cli.add_argument("--review",action="store_true")
    cli.add_argument("--check",action="store_true");cli.add_argument("--out",type=Path);cli.add_argument("--off",action="store_true")
    cli.add_argument("--step",type=float,choices=(.001,.0005),default=.001);a=cli.parse_args()
    if a.plan:DEST.mkdir(exist_ok=True,parents=True);io.write(DEST/"plan.json",PLAN)
    elif a.review:
        rep=review();path=DEST/"review.json"
        if a.check:
            if json.loads(path.read_bytes())!=rep:raise ValueError("Changed report")
        else:io.write(path,rep)
        print(json.dumps(rep))
    elif a.out:run(a.out,a.step,not a.off)
    else:cli.error("Supply output or choose review")
