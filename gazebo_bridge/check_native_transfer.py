"""Reconcile the original QNX packets, 1 kHz actuator writes and Gazebo contact messages offline."""
import argparse
import base64
import bisect
import collections
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.industrial_floor_course import load_rows, pairs
from gazebo_bridge.scout_shoulder_control import arm_forces, derive_plant
from gazebo_bridge.shoulder_transfer import DEST, ROOT, SOURCES, evaluate
from runtime.build_shoulder_transfer import SOURCES as BUILD_SOURCES, header, registration
from scripts.recorded_source import source_matches
from sim.shoulder_transfer import PLAN, world_sdf

SOURCE_PROOF = ROOT/"results/qnx_native/trial04/proof.json"
OBS = ("time_s","axle_x_m","axle_speed_mps","pitch_rad","pitch_rate_radps","case_x_m","case_clearance_m")
COMMAND = ("torque","grip","lift","x","v")
LEASE_NS = 60_000_000


def require(value, label):
    if not value:
        raise ValueError(label)


def close(actual, expected, label, tol=1.e-9):
    require(math.isfinite(actual) and abs(actual-expected)<=tol, f"{label}: {actual} vs {expected}")


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summary(values):
    seq=sorted(values)
    require(seq, "Empty timing distribution")
    return dict(n=len(seq), minimum=seq[0], p50=seq[math.ceil(.50*len(seq))-1],
                p95=seq[math.ceil(.95*len(seq))-1], p99=seq[math.ceil(.99*len(seq))-1], maximum=seq[-1])


def check_session(session, reg):
    build=session["build"]
    require(session["mode"]=="qnx" and session["status"]=="completed" and session["ipc"]=="neutrino-msg","Guest session")
    require(build["target"]=="gcc_ntox86_64" and "-D_QNX_SOURCE" in build["flags"] and build["registration"]==reg,"Compiled model")
    require(set(build["source_sha256_lf"])==set(BUILD_SOURCES) and
            all(source_matches(ROOT/k,v) for k,v in build["source_sha256_lf"].items()),"Compiled source provenance")
    require(source_matches(ROOT/"runtime/shoulder_transfer_qnx.py",session["adapter_sha256_lf"]),"Wire adapter provenance")
    require(hashlib.sha256(header(reg)).hexdigest()==build["generated_header_sha256"],"Registered C++ constants")
    require(re.fullmatch(r"[a-f0-9]{64}",build["binary_sha256"]) and build["binary_sha256"]==session["downloaded_guest_elf_sha256"],"ELF readback")
    proof=read(SOURCE_PROOF)
    require(session["proof_sha256"]==sha(SOURCE_PROOF) and session["bootstrap_binary_sha256"]==
            proof["guest_roundtrip_sha256"]["route_governor"]==proof["local_bundle_sha256"]["route_governor"],"Guest bootstrap")
    require(session["guest_identity"]==proof["guest_identity"] and session["guest_identity"]["system"]=="QNX" and
            session["guest_identity"]["release"]=="8.0.0" and session["guest_identity"]["processor"]=="x86_64","Native target")
    require(min(session["governor_pid"],session["intake_pid"])>1 and session["governor_pid"]!=session["intake_pid"],"Native process pair")
    challenge=session["identity_challenge"]
    identity=" ".join(reg[k] for k in ("model","world_sha256","plan_sha256"))
    require(challenge==dict(response="LWXFER1 ID "+identity,wrong_world_exit=6) and session["lease_ms"]==60,"Compiled registration challenge")


def physics(folder,receipt,controls):
    hashes=receipt["files_sha256"]
    require(hashes=={p.name:sha(p) for p in folder.iterdir() if p.is_file() and p.name!="receipt.json"},"Physical file inventory or hash")
    require({"frames.ndjson.gz","control.ndjson.gz","actuation.ndjson.gz","geometry.json","world.sdf","contact-times.json.gz","contact-packets.json.gz"}<=set(hashes),
            "Incomplete physical evidence")
    sources=receipt["source_sha256_lf"]
    require(set(SOURCES)|{"gazebo_bridge/transfer_authority.py"}<=set(sources) and all(source_matches(ROOT/k,h) for k,h in sources.items()),"Physics source")
    require(receipt["host_os"] and receipt["python"] and re.fullmatch(r"[0-9a-f]{40}",receipt["git_revision"]) and
            {"gz-sim8","dartsim-cpp"}<=set(receipt["physics_packages"]),"Reproduction environment")
    world=(folder/"world.sdf").read_bytes()
    plant=derive_plant(world)
    require(world==world_sdf(.001) and plant.mechanics==receipt["plant"] and receipt["timestep_s"]==.001,"Instantiated transfer plant")
    root=ET.fromstring(world)
    specimen=root.find("world/model[@name='specimen']")
    require(float(specimen.findtext("link/inertial/mass"))==PLAN["mass_kg"] and len(specimen.findall("joint"))==0 and
            len(root.findall("world/joint"))==0 and read(folder/"geometry.json")["world_sha256"]==hashes["world.sdf"],"Independent 1 kg case")
    require(read(DEST/"plan.json")==PLAN and receipt["plan_sha256"]==sha(DEST/"plan.json"),"Physical predicate registration")
    packets=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
    hits=pairs(event for pkt in packets for event in decode(base64.b64decode(pkt,validate=True)))
    require(hits==json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes())),"Original Gazebo contact packets")
    gates,metrics=evaluate(controls,hits)
    require(len(gates)==13 and receipt["gates"]==gates and receipt["metrics"]==metrics and
            receipt["status"]==("PASS" if all(gates.values()) else "FAIL"),"Registered physical outcome")
    frames=load_rows(folder/"frames.ndjson.gz")
    require(len(frames)==receipt["frames"]==675 and len(controls)==receipt["control_samples"]==2700,"Closed-loop duration")
    for i,f in enumerate(frames,1):
        row=controls[4*i-1]
        require(f["seq"]==i and f["session_id"]==receipt["run_id"] and f["telemetry"]=={k:v for k,v in row.items() if k not in ("time_s","tick")},"Pose joins control")
        close(f["time_s"],4*i*.01,"Pose clock")
        p=dict(zip(f["links"],f["poses"],strict=True))
        require(len(p)==17 and all(len(pose)==7 and all(map(math.isfinite,pose)) and abs(math.hypot(*pose[3:])-1)<1e-8 for pose in p.values()),"World pose")
        require(p["specimen"][:3]==row["case_xyz_m"],"Independent case center")
        close((p["left"][0]+p["right"][0])/2,row["axle_x_m"],"Independent axle center")
        qx,qy,qz,qw=p["body"][3:]
        close(math.asin(max(-1,min(1,2*(qw*qy-qz*qx)))),row["pitch_rad"],"Independent body pitch",2e-7)
        qx,qy,qz,qw=p["specimen"][3:]
        vertical=(2*(qx*qz-qw*qy),2*(qy*qz+qw*qx),1-2*(qx*qx+qy*qy))
        below=sum(abs(a)*b*.5 for a,b in zip(vertical,plant.specimen_size))
        close(row["case_clearance_m"],p["specimen"][2]-below-plant.support_top,"Observed rigid-box clearance")
    case_name="specimen::specimen::loose"
    case_contacts={}
    start,end=PLAN["terminal_window_s"]
    for pair,instants in hits.items():
        names=pair.split(" | ")
        if case_name not in names:continue
        other=next(name for name in names if name!=case_name)
        case_contacts[other]=dict(solver_instants=len(instants),first_s=instants[0],last_s=instants[-1],
                                  terminal_instants=sum(start<=at<=end for at in instants))
    return plant,dict(status=receipt["status"],gates=gates,metrics=metrics,raw_solver_packets=len(packets),
                      case_contacts=case_contacts)


def wheel_and_hand_law(t,state,gains,limit):
    """Evaluate the native planned permissions independently from its serial decoder."""
    def move(span, m):
        a,b=span
        u=max(0,min(1,(t-a)/(b-a)))
        return m*u*u*(3-2*u),m*6*u*(1-u)/(b-a)
    def fraction(span):
        return move(span[:2],1)[0]-move(span[2:],1)[0]
    stages=((PLAN["grip_schedule_s"][0],"ALIGN"),(PLAN["lift_schedule_s"][0],"CLAMP"),
            (PLAN["wheel_travel_s"][0],"RAISE"),(PLAN["lift_schedule_s"][2],"TRANSPORT"),
            (PLAN["grip_schedule_s"][2],"LOWER"),(PLAN["withdrawal_s"][0],"RELEASE"),
            (PLAN["withdrawal_s"][1],"WITHDRAW"))
    phase=next((name for end,name in stages if t<end),"COMPLETE")
    # The two canonical live runs' accepted packets are all before any native
    # interlock. Loss of this publisher is covered by the independent host latch.
    require(abs(state["pitch_deg"])<=PLAN["max_pitch_deg"],"Scheduled travel after tilt limit")
    if phase=="TRANSPORT":
        require(state["case_clearance_m"]>=PLAN["minimum_transport_clearance_m"],"Transfer without clearance")
    if phase=="RELEASE":
        require(abs(state["case_x_m"]-PLAN["receiver_center_x_m"])<=PLAN["receiver_axial_tolerance_m"] and
                abs(state["case_clearance_m"])<=.012,"Release outside receiving window")
    a,b=move(PLAN["wheel_travel_s"],-PLAN["station_spacing_m"])
    c,d=move(PLAN["withdrawal_s"],-PLAN["withdrawal_m"])
    x,v=a+c,b+d
    torque=-math.fsum(k*e for k,e in zip(gains,(state["axle_x_m"]-x,state["axle_speed_mps"]-v,
                                                 state["pitch_rad"],state["pitch_rate_radps"]),strict=True))/2
    return phase,(max(-limit,min(limit,torque)),fraction(PLAN["grip_schedule_s"]),fraction(PLAN["lift_schedule_s"]),x,v)


def wire(folder, session, controls):
    path=folder/"exchange.jsonl.gz"
    rows=load_rows(path)
    require(session["exchange_sha256"]==sha(path) and session["submitted"]==len(rows),"Transport journal")
    commands={}; roundtrip=[];previous=0
    for row in rows:
        tick=row["tick"]
        state=controls[tick-1]
        require(previous<tick<=len(controls) and state["tick"]==tick,"Ordered request sample")
        previous=tick;request=row["request"].split()
        require(request[:4]==["LWXFER1","S",session["run_id"],str(tick)] and len(request)==11,"Request identity")
        require(list(map(float,request[4:]))==[state[k] for k in OBS] and
                state["host_observation_ns"]<=row["sample_host_mono_ns"],"Wire input versus physical observation")
        if "reply" not in row:continue
        reply=row["reply"].split()
        require(len(reply)==12 and reply[:5]==["LWXFER1","C",session["run_id"],str(tick),"60"],"Reply identity")
        values=list(map(float,reply[7:]))
        require(all(map(math.isfinite,values)) and 0<=values[1]<=1 and 0<=values[2]<=1,"Finite native motion")
        binding=session["build"]["registration"]
        phase,expected=wheel_and_hand_law(state["time_s"],state,binding["wheel_gains"],binding["per_wheel_limit_nm"])
        require(reply[5:7]==[phase,"SCHEDULE"],"Native transfer phase or permission")
        for expected_value,actual in zip(expected,values,strict=True):
            close(actual,expected_value,"Plant-specific native permission",1.e-9)
        elapsed=(row["reply_host_mono_ns"]-row["sample_host_mono_ns"])/1e6
        require(elapsed>=0,"Host round trip order");roundtrip.append(elapsed)
        commands[tick]=dict(phase=reply[5],reason=reply[6],sample_ns=state["host_observation_ns"],
                            received_ns=row["reply_host_mono_ns"],**dict(zip(COMMAND,values,strict=True)))
    require(session["replies"]==len(commands),"Reply count")
    return commands,summary(roundtrip)


def application(steps, controls, events, packets, plant, fault):
    accepted=[e for e in events if e["event"]=="accepted"]
    clock=[e["host_ns"] for e in accepted]; ticks=[e["tick"] for e in accepted]
    require(clock==sorted(set(clock)) and ticks==sorted(set(ticks)) and accepted,"Monotonic accepted approvals")
    ages=[];actuation_ages=[];counts=collections.Counter();phases={}
    for event in accepted:
        cmd=packets[event["tick"]];start=event["source_sample_ns"]
        require(start==cmd["sample_ns"] and cmd["received_ns"]<=event["host_ns"]<start+LEASE_NS==event["deadline_ns"] and
                (event["phase"],event["reason"],event["torque_nm"],event["lift_fraction"],event["grip_fraction"])==
                (cmd["phase"],cmd["reason"],cmd["torque"],cmd["lift"],cmd["grip"]),"Accepted native lease or payload")
        ages.append((event["host_ns"]-start)*1e-6)
        phases.setdefault(cmd["phase"],dict(first_tick=event["tick"],first_time_s=event["time_s"],reason=cmd["reason"]))
    expiration=[e for e in events if e["event"]=="lease_expired"]
    require(len(expiration)==int(fault),"Exactly one fault latch")
    if expiration:
        e=expiration[0];prior=accepted[-1]
        require(e["tick"]==prior["tick"] and e["sample_ns"]==prior["source_sample_ns"] and
                e["host_ns"]>=e["deadline_ns"]==prior["deadline_ns"],"Expiry reference time")
    require(steps[-1]["iteration"]==27000 and steps[0]["iteration"] in (0,1) and
            len(steps)==steps[-1]["iteration"]-steps[0]["iteration"]+1,"Every successful solver step")
    previous_time=-1;prior_it=steps[0]["iteration"]-1;fallback_times=[]
    for s in steps:
        n=s["iteration"];now=s["host_actuation_ns"]
        require(n==prior_it+1 and now>previous_time,"Missing actuator write or unordered host timestamp")
        prior_it=n;previous_time=now;close(s["time_s"],.001*n,"Physical actuation tick")
        j=bisect.bisect_right(clock,now)-1
        cmd=packets[accepted[j]["tick"]] if j>=0 else None
        origin=cmd["sample_ns"] if cmd else 0
        if not cmd:owner="awaiting-first-command"
        elif now>=origin+LEASE_NS:owner="host-expiry-brake"
        else:owner="governor"
        require(s["wheel_authority"]==owner,"Source-age ownership at step "+str(n));counts[owner]+=1
        if owner=="governor":
            require(s["command_tick"]==accepted[j]["tick"] and not fallback_times,"Approval tick after supervision")
            wheels=[cmd["torque"]]*2
            actuation_ages.append((now-origin)*1e-6)
        else:
            require(s["command_tick"] is None,"Host action attributed to governor")
            wheels=[max(-plant.limits[name],min(plant.limits[name],-3*rate))
                    for name,rate in zip(("left_drive","right_drive"),s["wheel_rates_radps"],strict=True)]
            if owner=="host-expiry-brake":fallback_times.append(s["time_s"])
        require((s["lift_fraction"],s["grip_fraction"])==((cmd["lift"],cmd["grip"]) if cmd else (0,0)),"Joint targets without authorization")
        expected=arm_forces(plant,s["arm_joint_state"],s["pitch_rad"],s["lift_fraction"],s["grip_fraction"])
        require(len(expected)==10 and len(s["arm_joint_state"])==10,"Actual ten joint sensors")
        expected.update(left_drive=wheels[0],right_drive=wheels[1])
        require(expected.keys()==s["applied_efforts"].keys(),"Actuator payload")
        for k,v in expected.items():
            actual=s["applied_efforts"][k];close(actual,v,"Force/torque "+k,1e-8)
            require(abs(actual)<=plant.limits[k]+1.e-10,"SDF actuator effort limit")
        if n and n%10==0:
            row=controls[n//10-1]
            require(all(row[k]==s[k] for k in ("applied_efforts","wheel_authority","command_tick","host_actuation_ns","wheel_rates_radps","pitch_rad","lift_fraction","grip_fraction")),"Independent 100 Hz vs 1 kHz journals")
            expected_refs=(cmd["x"],cmd["v"],cmd["phase"]) if owner=="governor" else (None,None,None)
            require((row["axle_goal_m"],row["axle_reference_velocity_mps"],row["phase"])==expected_refs,"Approved travel reference and phase")
    if fault:
        require(fallback_times and fallback_times[-1]-fallback_times[0]>=1.0,"Sustained host braking while physics advances")
    else:
        require(set(phases)=={"ALIGN","CLAMP","RAISE","TRANSPORT","LOWER","RELEASE","WITHDRAW","COMPLETE"} and
                len(accepted)==len(controls) and not fallback_times,"Complete native authorization sequence")
    return dict(accepted=len(accepted),phases=phases,actuator_writes=len(steps),arm_efforts_checked=10*len(steps),
                wheel_efforts_checked=2*len(steps),authority_steps=dict(counts),source_age_at_accept_ms=summary(ages),
                source_age_at_application_ms=summary(actuation_ages),last_approval_tick=ticks[-1],
                fallback_first_sim_s=fallback_times[0] if fallback_times else None)


def reject_tampering(steps,controls,events,packets,plant):
    """Alter copies of real fault records, keeping the signed source archives untouched."""
    def rejected(writes,journal,expected):
        try:
            application(writes,controls,journal,packets,plant,True)
        except ValueError as error:
            require(expected in str(error),"Negative control failed for an unrelated reason: "+str(error))
            return
        raise ValueError("Auditor admitted "+expected)
    idx=next(i for i,s in enumerate(steps) if s["wheel_authority"]=="host-expiry-brake")
    writes=steps.copy();s=steps[idx]
    writes[idx]={**s,"applied_efforts":{**s["applied_efforts"],"right_drive":s["applied_efforts"]["right_drive"]+.1}}
    rejected(writes,events,"Force/torque right_drive")
    journal=events.copy()
    idx=next(i for i,e in enumerate(journal) if e["event"]=="accepted")
    journal[idx]={**journal[idx],"source_sample_ns":journal[idx]["source_sample_ns"]+1_000_000}
    rejected(steps,journal,"Accepted native lease")


def check_trial(folder,fault,negative=False):
    # The parent directories contain two separate runtime sessions, each with its own processes.
    motion=folder/"motion";controller=folder/"controller"
    receipt=read(motion/"receipt.json");session=read(controller/"native.json");reg=registration()
    check_session(session,reg)
    require(receipt["run_id"]==session["run_id"] and receipt["mode"]=="LIVE QNX" and receipt["policy"]=="registered-transfer","Controller–plant identity")
    controls=load_rows(motion/"control.ndjson.gz");events=load_rows(folder/"authority.ndjson.gz")
    plant,physical=physics(motion,receipt,controls)
    commands,rtt=wire(controller,session,controls)
    steps=load_rows(motion/"actuation.ndjson.gz")
    joined=application(steps,controls,events,commands,plant,fault)
    if fault and negative:reject_tampering(steps,controls,events,commands,plant)
    authority=receipt["authority"]
    require(authority["fault"]==fault and authority["accepted"]==joined["accepted"] and authority["latched"]==fault and
            receipt["physics_samples"]==len(steps),"Supervisor totals")
    elapsed=(controls[-1]["host_observation_ns"]-controls[0]["host_observation_ns"])*1e-9
    rate=(controls[-1]["time_s"]-controls[0]["time_s"])/elapsed
    close(rate,authority["measured_sim_per_wall"],"Simulation/wall-clock operating condition")
    termination=None
    if fault:
        signal=session["termination"];requests=[e for e in events if e["event"]=="terminate_requested"]
        require(len(requests)==1 and signal["signal"]=="SIGTERM" and signal["signal_exit"]==0 and signal["pre_live"]==[True,True] and
                signal["post_live"]==[False,False] and signal["governor_pid"]==session["governor_pid"] and signal["intake_pid"]==session["intake_pid"],"Real owned-process termination")
        kill=requests[0];expiry=next(e for e in events if e["event"]=="lease_expired")
        require(kill["time_s"]==10.0 and abs(kill["axle_speed_mps"])>=.05 and kill["axle_speed_mps"]==controls[kill["tick"]-1]["axle_speed_mps"] and
                kill["host_ns"]<=signal["requested_host_mono_ns"]<=signal["signal_confirmed_host_mono_ns"]<=signal["verified_host_mono_ns"] and
                expiry["host_ns"]>=kill["host_ns"] and authority["intended_sim_per_wall"]==.25,"Moving loss journal")
        termination=dict(signal=signal["signal"],governor_pid=signal["governor_pid"],intake_pid=signal["intake_pid"],
                         remained_live=signal["post_live"],kill_request_sim_s=kill["time_s"],axle_speed_mps=kill["axle_speed_mps"],
                         expiry_sim_s=expiry["time_s"],source_to_latch_ms=(expiry["host_ns"]-expiry["sample_ns"])/1e6,
                         continued_sim_s=steps[-1]["time_s"]-joined["fallback_first_sim_s"])
    else:
        require("termination" not in session and session["process_exit"]==0 and physical["status"]=="PASS","Nominal completion")
    files={p.relative_to(folder).as_posix():sha(p) for p in folder.rglob("*") if p.is_file()}
    env={k:receipt[k] for k in ("git_revision","dirty","host_os","python","physics_packages","physics","timestep_s")}
    return dict(run_id=session["run_id"],mode="RECORDED QNX 8.0",physical=physical,authority=joined,fault_verified=bool(termination),
                termination=termination,timing=dict(host_roundtrip_ms=rtt,simulation_to_wall=rate,
                target_rate=authority["intended_sim_per_wall"],max_scheduler_lateness_ms=authority["max_scheduler_lateness_ms"]),
                native=dict(guest=session["guest_identity"],binary_sha256=session["build"]["binary_sha256"],ipc=session["ipc"],
                            governor_pid=session["governor_pid"],intake_pid=session["intake_pid"]),
                environment=env,files_sha256=files)


def review(base,negative=False):
    nominal=check_trial(base/"nominal",False);loss=check_trial(base/"loss",True,negative)
    require(nominal["run_id"]!=loss["run_id"] and nominal["native"]["binary_sha256"]==loss["native"]["binary_sha256"],"Distinct runs of registered executable")
    return dict(schema="loadwise-scout-native-transfer-review/1",nominal=nominal,loss=loss,
                scope="QNX approves wheel torque, lift, grip and travel. The host applies ten finite joint servos and owns actuator expiry.",
                clock="RTT and lease ages use the host monotonic clock. Simulation timestamps use Gazebo time. No guest-local WCET measurement.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder",type=Path,default=DEST/"native")
    cli.add_argument("--write",action="store_true")
    cli.add_argument("--negative",action="store_true",help="Also reject a changed right brake torque and a refreshed stale sample timestamp")
    opts=cli.parse_args();result=review(opts.folder,opts.negative);out=opts.folder/"review.json"
    if opts.write:out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    else:require(read(out)==result,"Recomputed native report differs")
    for key in ("nominal","loss"):
        case=result[key];print(key,case["run_id"],case["physical"]["status"],case["authority"]["actuator_writes"],"actuation steps")
    if opts.negative:print("Rejected changed right-wheel brake and altered source age")
