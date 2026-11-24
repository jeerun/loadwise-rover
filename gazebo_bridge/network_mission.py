"""Close the curved Gazebo mission through a separate LW2 UDP decision producer."""
import argparse
import collections
import csv
import gzip
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import platform
import queue
import re
import secrets
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.mission import DT, END, RADIUS, TURN_END, TURN_START, Rover, clamp, gz, nearest, point, world_sdf
from gazebo_bridge.step_pacing import StepPacing
from sim.parameters import PROFILES, SPEC, parameters
from route_net.client import RouteLink
from scripts.provenance import source_sha256

STEP=0.002
STRIDE=round(DT/STEP)
BIN=ROOT/"build"/("route_governord.exe" if os.name=="nt" else "route_governord")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def open_local(exe, run_id, policy):
    producer=subprocess.Popen([str(exe.resolve()),"127.0.0.1","0",run_id,policy],stdout=subprocess.PIPE,text=True)
    lines=queue.Queue()
    threading.Thread(target=lambda: lines.put(producer.stdout.readline()),daemon=True).start()
    try:
        ready=lines.get(timeout=5).split()
        if len(ready)!=4 or ready[0]!="READY" or ready[2]!=run_id:
            raise RuntimeError("LW2 producer did not report the selected run")
        return producer,("127.0.0.1",int(ready[1])),ready[3]
    except BaseException:
        producer.terminate()
        producer.wait(timeout=5)
        raise


def force_request(command, forward, mass):
    # Low-level capture can only reduce the received signed effort. Independently
    # prevent a finite brake from driving a stopped body backward.
    if command is None:
        return mass*clamp(-forward/0.06, -2., 2.)
    if forward < 0 and command.target==0:
        return mass*min(2., -forward/0.06)
    capture=(command.target-forward)/0.06
    accel=command.accel
    if accel*capture<=0:
        return 0.
    signed=math.copysign(min(abs(accel),abs(capture)),accel)
    return mass*clamp(signed,-command.brake,command.drive)


def run(out, profile, policy, scenario, link, producer, adapter, binary, capture, terminate_native=None,
        capture_poses=False, model_id=None, step_s=STEP, route=None):
    params=parameters(profile,model_id=model_id)
    if step_s not in (0.0005,0.001,0.002):
        raise ValueError("Supported physical integration steps are 0.5, 1 and 2 ms")
    stride=round(DT/step_s)
    settle_steps=round(0.5/step_s)
    route_end_m=END if route is None else route["end_s_m"]
    if route and (not model_id or abs(TURN_START-route["turn"]["entry_x_m"])>1e-9 or
                  abs(RADIUS-route["turn"]["radius_m"])>1e-9):
        raise ValueError("Station does not belong to the configured transfer aisle")
    vehicle=Rover
    if model_id:
        from gazebo_bridge.endurance_plant import EnduranceRover
        vehicle=EnduranceRover
    sdf=out/"world.sdf"
    sdf.write_text(world_sdf(profile,step_s,model_id=model_id),encoding="utf8")
    fixture=gz.TestFixture(str(sdf.resolve()))
    rows=[]
    faults=[]
    rover=command=None
    pose_journal=None
    force=0.
    origin=previous_step=last_v=expired_at=None
    pacing=StepPacing(step_s)
    stopped_samples=0
    finished=False
    failure=None
    sample_count=0
    packets=[]
    omitted=0
    if capture:
        if not hasattr(link,"packet_observer"):
            raise RuntimeError("This RouteLink does not expose LW2 datagram observation")
        def observe(direction,packet,now):
            nonlocal omitted
            if len(packets)<(16384 if model_id else 4096):
                packets.append((now-origin,direction,packet))
            else:
                omitted+=1
        link.packet_observer=observe

    def pre(info,ecm):
        nonlocal rover,command,force,origin,previous_step,last_v,expired_at,stopped_samples,finished,failure,sample_count,pose_journal
        if finished or failure:
            return
        try:
            # Every physical step, including settle, advances no faster than wall time.
            now=time.monotonic()
            if previous_step is not None:
                time.sleep(max(0.,previous_step+step_s-now))
            previous_step=time.monotonic()
            n=int(info.iterations)
            pacing.observe(n,now,previous_step)
            if origin is None:
                origin=previous_step
            if rover is None:
                rover=vehicle(ecm)
            sim_ms=round((n-1)*step_s*1000)
            pose=rover.base.world_pose(ecm)
            velocity=rover.base.world_linear_velocity(ecm)
            if velocity is None or n-1<settle_steps:
                rover.apply(ecm,0.,0.,*params["support_half_m"])
                return
            observation_wall=time.monotonic()
            vx,vy=velocity.x(),velocity.y()
            speed=math.hypot(vx,vy)
            yaw=pose.rot().yaw()
            forward=vx*math.cos(yaw)+vy*math.sin(yaw)
            active_step=n-1-settle_steps
            sample=active_step%stride==0
            active_ms=sim_ms-500
            if sample:
                sample_count+=1
                x,y=pose.pos().x(),pose.pos().y()
                s,cross_track=nearest(x,y)
                look=0.45+0.10*speed
                tx,ty=point(s+look)
                dx,dy=tx-x,ty-y
                requested=clamp(2*(-math.sin(yaw)*dx + math.cos(yaw)*dy)/max(0.01,dx*dx+dy*dy),-1.8,1.8)
                clearance=route_end_m-s
                nominal=min(3.15,math.sqrt(max(0.,2*2.6*(clearance-0.15))))
                planner_wall=time.monotonic()
                if (scenario=="producer-loss" and not faults and active_ms>=1600 and
                        (terminate_native is None or (speed>0.5 and command is not None and
                            command.source_seq>0 and command.deadline>time.monotonic()))):
                    if terminate_native is not None:
                        event=terminate_native()
                    elif producer is not None:
                        producer.terminate()
                        producer.wait(timeout=5)
                        event=dict(kind="terminated_local_route_governord",pid=producer.pid,returncode=producer.returncode)
                    else:
                        raise RuntimeError("Producer termination requires a process owned by this trial")
                    faults.append(dict(**event,active_sim_ms=active_ms,host_elapsed_s=time.monotonic()-origin,
                                       speed_mps=speed,applied_force_n=force))
                command=link.exchange(tick=sample_count,sim_ms=sim_ms,measured_ms=sim_ms,sample_wall=observation_wall,
                                      planner_wall=planner_wall,speed=speed,clearance=clearance,nominal=nominal,
                                      generation=1,forward=forward,to_turn=TURN_START-s,
                                      route_curvature=1/RADIUS if s<TURN_END else 0.,
                                      requested_curvature=requested,previous_ax=force/params["mass_kg"])
            now=time.monotonic()
            if command is not None:
                command.expire(now)
            force=force_request(command,forward,params["mass_kg"])
            curvature=command.curvature if command is not None else 0.
            rover.apply(ecm,curvature,force,*params["support_half_m"])
            if capture_poses:
                if pose_journal is None:
                    from gazebo_bridge.pose_capture import PoseCapture
                    pose_journal=PoseCapture(ecm)
                pose_journal.observe(ecm,active_step,sample_count,active_step*step_s)
            if faults and command is not None and command.reason=="HOST_EXPIRED" and expired_at is None:
                expired_at=now-origin
            if not sample:
                return
            gap,slip=rover.contact_kinematics(ecm)
            ax=ay=0.
            if last_v:
                world_ax,world_ay=(vx-last_v[0])/DT,(vy-last_v[1])/DT
                ax=math.cos(yaw)*world_ax+math.sin(yaw)*world_ay
                ay=-math.sin(yaw)*world_ax+math.cos(yaw)*world_ay
            last_v=(vx,vy)
            cx,cy,h=params["com_m"]
            hx,hy=params["support_half_m"]
            margin=min(hx-abs(cx-h*ax/SPEC["gravity_mps2"]),hy-abs(cy-h*ay/SPEC["gravity_mps2"]))
            roll,pitch=math.degrees(pose.rot().roll()),math.degrees(pose.rot().pitch())
            goal=0<clearance<=0.25 and cross_track<=0.25 and speed<=0.03
            crossed=clearance<=0
            tipped=max(abs(roll),abs(pitch))>=60
            stopped_samples=stopped_samples+1 if faults and command.reason=="HOST_EXPIRED" and speed<=0.03 else 0
            rows.append(dict(time_s=active_ms/1000,host_elapsed_s=now-origin,governor_elapsed_ms=command.governor_elapsed,
                             tick=sample_count,probe=link.probe,state_seq=link.seq,source_seq=command.source_seq,
                             command_seq=command.command_seq,
                             lease_remaining_ms=max(0.,(command.deadline-now)*1000),x_m=x,y_m=y,s_m=s,
                             clearance_m=clearance,cross_track_m=cross_track,speed_mps=speed,target_mps=command.target,
                             nominal_mps=nominal,requested_curvature_1pm=requested,curvature_1pm=curvature,
                             accel_command_mps2=command.accel,force_n=force,reason=command.reason,steer_reason=command.steer_reason,
                             infeasible=command.infeasible,ax_mps2=ax,ay_mps2=ay,margin_m=margin,
                             roll_deg=roll,pitch_deg=pitch,max_wheel_gap_m=gap,max_slip_mps=slip,
                             complete=goal,line_crossing=crossed,rollover=tipped))
            if model_id:
                for reading in rover.wheel_observations(ecm):
                    corner=reading["wheel"]
                    for field in ("gap_m","contact_speed_mps","steer_rad"):
                        rows[-1][f"{corner}_{field}"]=reading[field]
                    for field,value in rover.last_actuation[corner].items():
                        rows[-1][f"{corner}_{field}"]=value
            finished=goal or crossed or tipped or stopped_samples>=8 or active_ms>=25000
        except Exception as exc:
            failure=exc

    fixture.on_pre_update(pre)
    fixture.finalize()
    server=fixture.server()
    while not finished and failure is None:
        if not server.run(True,50,False):
            raise RuntimeError("Gazebo stopped before a terminal observation")
    if failure:
        raise failure
    if not rows:
        raise RuntimeError("No LW2 observations")
    final=rows[-1]
    with (out/"trace.csv").open("w",newline="",encoding="utf8") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    checks=dict(accepted_network_command=any(r["command_seq"]>0 and r["source_seq"]>0 and r["force_n"]>1. for r in rows),
        physically_moved=max(r["speed_mps"] for r in rows)>0.5,
        finite_effort=all(-params["brake_force_n"]-1e-6<=r["force_n"]<=params["drive_force_n"]+1e-6 for r in rows),
        real_time_pacing=all((r["time_s"]+0.5)<=r["host_elapsed_s"]+step_s for r in rows))
    if scenario=="producer-loss":
        checks.update(killed_moving=bool(faults) and faults[0]["speed_mps"]>0.5,
            independent_expiry=bool(faults) and expired_at is not None and any(r["time_s"]>=faults[0]["active_sim_ms"]/1000
                 and r["reason"]=="HOST_EXPIRED" and r["force_n"]<-1. for r in rows),
            stopped_after_expiry=stopped_samples>=8 and not final["line_crossing"] and not final["rollover"])
    else:
        checks.update(curved_command_from_network=any(abs(r["curvature_1pm"])>0.1 and r["command_seq"]>0 for r in rows),
                      terminal_observed=final["complete"] or final["line_crossing"] or final["rollover"])
        if model_id and final["time_s"]>=25.:
            checks["terminal_observed"]=True
    source_paths=[Path(__file__).resolve(),ROOT/"gazebo_bridge/mission.py",ROOT/"sim/run_route.py",ROOT/"sim/gazebo_world.py",
        ROOT/"sim/profiles.json",ROOT/"sim/parameters.py",ROOT/"runtime/governord.cpp",ROOT/"runtime/session.hpp",
        ROOT/"include/guardianlab/route_control.hpp",ROOT/"route_net/law.hpp",ROOT/"route_net/client.py",
        ROOT/"route_net/build.py",ROOT/"runtime/wire.py",ROOT/"runtime/protocol.hpp",ROOT/"scripts/provenance.py"]
    source_paths.append(ROOT/"gazebo_bridge/step_pacing.py")
    if pose_journal is not None:
        source_paths.append(ROOT/"gazebo_bridge/pose_capture.py")
    if model_id:
        source_paths.extend(ROOT / name for name in ["sim/endurance-v2.json","sim/endurance.py","sim/endurance_world.py",
            "gazebo_bridge/endurance_plant.py","route_net/endurance_law.hpp","gazebo_bridge/endurance_campaign.py",
            "results/endurance-v2/native-plan.json"])
    if route:
        source_paths.extend(ROOT / name for name in ["sim/factory_destinations.py","sim/factory_destinations.json",
            "gazebo_bridge/factory_station_campaign.py","results/endurance-v2/near-plan.json"])
    result=dict(schema=f"{link.version}-GAZEBO-1",run_id=link.run_id,profile=profile,policy=policy,scenario=scenario,
                execution="external-target" if producer is None else "Windows loopback" if os.name=="nt" else "host loopback",
                adapter=adapter,step_s=step_s,control_period_s=DT,command_ttl_ms=100,physics="Gazebo Sim 8 / DART",
                implementation="UDP governed speed, signed curvature and longitudinal acceleration; wheel effort capture on host",
                clocks=["Gazebo step time","host monotonic elapsed since first physics step","producer monotonic elapsed since startup"],
                completed=final["complete"],terminal=final,torque_checks=checks,physics_step_pacing=pacing.summary(),
                min_margin_m=min(r["margin_m"] for r in rows),max_wheel_gap_m=max(r["max_wheel_gap_m"] for r in rows),
                max_roll_deg=max(abs(r["roll_deg"]) for r in rows),max_cross_track_m=max(r["cross_track_m"] for r in rows),
                peak_speed_mps=max(r["speed_mps"] for r in rows),reasons=dict(collections.Counter(r["reason"] for r in rows)),
                steering_reasons=dict(collections.Counter(r["steer_reason"] for r in rows)),
                termination=faults,host_expiry_s=expired_at,
                expiry_after_kill_ms=(1000*(expired_at-faults[0]["host_elapsed_s"])
                                      if expired_at is not None and terminate_native is None else None),
                rejected=link.rejected,seed=None,python=platform.python_version(),host=platform.system()+" "+platform.machine(),
                reference_commit=subprocess.run(["git","rev-parse","HEAD"],capture_output=True,text=True,cwd=ROOT).stdout.strip() or None,
                source_digest_format="SHA-256 of LF-normalized source text",
                source_sha256={p.relative_to(ROOT).as_posix():source_sha256(p) for p in source_paths},
                world_sha256=sha(sdf),profile_parameters=params,trace="trace.csv",
                local_producer_sha256=sha(binary) if producer is not None else None)
    if model_id:
        outcome=("docked" if final["complete"] else "rollover" if final["rollover"] else
                 "line_crossing" if final["line_crossing"] else "host_expiry_stop"
                 if scenario=="producer-loss" and checks["stopped_after_expiry"] else "timeout")
        result.update(model_id=model_id,model_sha256=params["model_sha256"],protocol=link.version,outcome=outcome)
    if route:
        result.update(route_id=route["route_id"],route_sha256=route["route_sha256"],route=route)
    if terminate_native is not None:
        result["expiry_after_stop_request_ms"]=(1000*(expired_at-faults[0]["host_elapsed_s"]) if expired_at is not None else None)
    if capture:
        interval_file = out/"physics_step_timing.csv.gz"
        pacing.write_intervals(interval_file)
        result["physics_step_pacing"]["interval_capture"] = dict(file=interval_file.name, sha256=sha(interval_file))
        with gzip.open(out/"packets.csv.gz","wt",encoding="ascii",newline="") as stream:
            writer=csv.writer(stream,lineterminator="\n")
            writer.writerow(("host_elapsed_s","direction","datagram_ascii"))
            writer.writerows(packets)
        result["wire_capture"]=dict(file="packets.csv.gz",records=len(packets),omitted=omitted,
                                    sha256=sha(out/"packets.csv.gz"))
        checks["wire_bidirectional"]={direction for _,direction,_ in packets}=={"tx","rx"}
    if pose_journal is not None:
        result["pose_capture"]=pose_journal.save(out,result)
    (out/"mission.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(f"{profile} {policy} {scenario}: {final['time_s']:.2f} sim s, complete={final['complete']}, "
          f"rollover={final['rollover']}, network checks={checks}",flush=True)
    return all(checks.values())


def audit_capture(directory, result):
    capture=result["wire_capture"]
    packet_file=directory/capture["file"]
    sent,received={},{}
    with gzip.open(packet_file,"rt",encoding="ascii",newline="") as stream:
        packets=list(csv.DictReader(stream))
    for packet in packets:
        fields=packet["datagram_ascii"].split()
        if len(fields)<3 or fields[0]!=result.get("protocol","LW2") or fields[2]!=result["run_id"]:
            raise ValueError("Packet session mismatch")
        if result.get("model_id") and fields[1] in ("S","H","C"):
            if fields[-2:]!=[result["model_id"],result["model_sha256"]]:
                raise ValueError("Captured packet carries the wrong physical vehicle identity")
        if fields[1]=="S" and packet["direction"]=="tx":
            sent[int(fields[3])]=(int(fields[4]),float(packet["host_elapsed_s"]))
        elif fields[1]=="C" and packet["direction"]=="rx":
            received[int(fields[3])]=(int(fields[4]),int(fields[5]),float(fields[8]),float(fields[11]))
    errors=[]
    checked=0
    ages=[]
    with (directory/result["trace"]).open(newline="") as stream:
        for sample in csv.DictReader(stream):
            if float(sample["target_mps"])<=0:
                continue
            seq=int(sample["source_seq"])
            command=received.get(int(sample["command_seq"]))
            state=sent.get(seq)
            if not command or not state:
                errors.append(sample["tick"])
                continue
            age=(float(sample["host_elapsed_s"])-state[1])*1000
            ages.append(age)
            checked+=1
            if (command[:2]!=(seq,state[0]) or not 0<=age<=100.1 or
                abs(float(sample["target_mps"])-command[2])>1e-9 or
                abs(float(sample["curvature_1pm"])-command[3])>1e-9):
                errors.append(sample["tick"])
    return dict(run_id=result["run_id"],source_sequences=len(sent),received_commands=len(received),
                positive_target_samples_joined=checked,mismatched_sample_ticks=errors,
                max_state_send_to_apply_ms=max(ages,default=None),
                captured_stream_sha256_matches=(sha(packet_file)==capture["sha256"]),
                complete_stream=(capture["omitted"]==0 and capture["records"]==len(packets)))


def report(folder):
    summaries=[]
    audits={}
    for path in sorted(folder.glob("*/mission.json")):
        result=json.loads(path.read_text(encoding="utf8"))
        if "wire_capture" in result:
            audits[path.parent.name]=audit_capture(path.parent,result)
        end=result["terminal"]
        outcome=("docked" if end["complete"] else "rollover" if end["rollover"] else
                 "line crossing" if end["line_crossing"] else "host expiry stop"
                 if result["scenario"]=="producer-loss" and result["torque_checks"]["stopped_after_expiry"] else "timeout")
        summaries.append(dict(id=path.parent.name,profile=result["profile"],policy=result["policy"],
            outcome=outcome,sim_s=end["time_s"],governed_infeasible_samples=result["reasons"].get("INFEASIBLE",0),
            steer_infeasible_samples=result["steering_reasons"].get("STEER_REQUEST_INFEASIBLE",0),
            min_margin_m=result["min_margin_m"],gap_m=result["max_wheel_gap_m"],
            format_rejections=result["rejected"].get("FORMAT",0),host_expiry_after_kill_ms=result["expiry_after_kill_ms"],
            packets=result.get("wire_capture",{}).get("records"),checks_passed=all(result["torque_checks"].values()),
            path=path.relative_to(folder).as_posix()))
    if not summaries:
        raise ValueError("No network mission records found")
    (folder/"summary.json").write_text(json.dumps(summaries,indent=2)+"\n",encoding="utf8")
    (folder/"packet_audit.json").write_text(json.dumps(audits,indent=2)+"\n",encoding="utf8")
    lines=["# Gazebo route over LW2 UDP", "",
           "Simulation seconds start after settling. Each row has its own initial state and its own wheel-torque trajectory. A crossing is measured at a virtual terminal line.",
           "", "| Trial | Profile | Policy | Outcome | Seconds | Infeasible samples | Min. analytic margin (m) | Format rejects |",
           "|---|---|---|---|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| [{r['id']}]({r['path']}) | {r['profile']} | {r['policy']} | {r['outcome']} | {r['sim_s']:.2f} | {r['governed_infeasible_samples']} | {r['min_margin_m']:.3f} | {r['format_rejections']} |")
    lines.extend(["","Infeasible samples count conservative stopping/turn diagnostics at the 50 Hz host sample rate. "
                  "Absolute roll/pitch and wheel gaps are independent measurements. Source hashes, live process attribution, "
                  "terminal clearance, reasons, correlations and lease timing are in each record."])
    (folder/"report.md").write_text("\n".join(lines)+"\n",encoding="utf8")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--profile",choices=PROFILES,default="low_centered")
    ap.add_argument("--policy",choices=("nominal","conservative","adaptive"),default="adaptive")
    ap.add_argument("--scenario",choices=("mission","producer-loss"),default="mission")
    ap.add_argument("--external",help="Reachable IPv4:port of an already started route_governord")
    ap.add_argument("--run-id",help="ID passed to external producer; local runs create an ID automatically")
    ap.add_argument("--binary",type=Path,default=BIN)
    ap.add_argument("--capture-packets",action="store_true",help="Retain up to 4096 actual LW2 UDP records")
    ap.add_argument("--capture-poses",action="store_true",help="Record every active physics step's nine world link poses")
    ap.add_argument("--report",action="store_true",help="Generate summaries from the existing mission subdirectories")
    args=ap.parse_args()
    if args.report:
        report(args.out)
        return 0
    if args.external and (not args.run_id or args.scenario!="mission"):
        ap.error("External runs need a matching --run-id and mission scenario")
    if args.run_id and not re.fullmatch(r"[A-Za-z0-9_-]{1,30}",args.run_id):
        ap.error("Unsupported LW2 run ID")
    if not args.external and not args.binary.is_file():
        ap.error("Build route_governord using the repository Python route_net/build.py first")
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):
        ap.error("Choose an empty output folder")
    producer=None
    run_id=args.run_id or secrets.token_hex(8)
    try:
        if args.external:
            try:
                ip,port=args.external.rsplit(":",1)
                peer=(str(ipaddress.IPv4Address(ip)),int(port))
                if not 1<=peer[1]<=65535: raise ValueError()
            except ValueError:
                ap.error("Use the target's actual IPv4 address and UDP port")
            adapter="external (inspect target evidence for OS)"
        else:
            producer,peer,adapter=open_local(args.binary,run_id,args.policy)
        with RouteLink(peer,run_id,args.profile,args.policy) as link:
            ok=run(args.out,args.profile,args.policy,args.scenario,link,producer,adapter,args.binary,args.capture_packets,
                   capture_poses=args.capture_poses)
    finally:
        if producer is not None:
            if producer.poll() is None:
                producer.terminate()
                producer.wait(timeout=5)
            producer.stdout.close()
    return 0 if ok else 1


if __name__=="__main__":
    raise SystemExit(main())

