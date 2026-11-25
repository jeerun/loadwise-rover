"""Join the raw Shipping F guest replies to their surveyed door and physical commands."""
import argparse
import csv
import json
import math
from pathlib import Path

from gazebo_bridge.check_shipping_door import ARCHIVE, CRITERIA, ROOT, SURVEY, digest, load
from gazebo_bridge.mixed_floor_check import check
from runtime.check_scout_arm import PROOF
from scripts.provenance import source_sha256


def near(a, b, tolerance=1e-6):
    return math.isclose(float(a), float(b), rel_tol=0., abs_tol=tolerance)


def distribution(samples):
    values = sorted(samples)
    check(values and all(type(n) is int and n >= 0 for n in values), "Invalid elapsed time")
    return {"count":len(values), **{label:values[(len(values)*q+99)//100-1]
            for label,q in (("p50",50),("p95",95),("p99",99),("max",100))}}


def wire_audit(folder, *, mutation=None):
    native, trial = load(folder/"native.json"), load(folder/"trial.json")
    run_id = trial["run_id"]
    world = digest(folder/"world.sdf")
    build = native["build"]
    check(native["mode"]=="QNX" and native["run_id"]==run_id and native["world_sha256"]==world
          and native["verified_elf_sha256"]==build["elf_sha256"] and world in build["world_sha256"]
          and build["source_sha256_lf"]==source_sha256(ROOT/"runtime/shipping_door.cpp")
          and build["site_sha256"]==digest(SURVEY), "Unregistered guest binary or plant")
    check(native["proof_sha256"]==digest(PROOF) and native["guest_identity"]==load(PROOF)["guest_identity"]
          and native["guest_identity"]["release"]=="8.0.0" and build["target"]=="gcc_ntox86_64",
          "Expected the verified QNX 8 x86-64 guest")
    check(native["ready"]==f"LWDOOR1 READY {run_id} {world} {native['ingress_pid']} {native['arbiter_pid']}"
          and native["ingress_pid"]!=native["arbiter_pid"] and min(native["arbiter_pid"],native["ingress_pid"])>1
          and native["exit_code"]==0 and native["host_fallback"] is None, "Missing two verified IPC peers or active fallback")
    probes = native["rejected_probes"]
    for name,accepted in (("world",0),("duplicate",1),("stale",0),("reversed-body",0),
                          ("nonfinite",0),("infinity",0),("malformed",0)):
        probe = probes[name]
        check(probe["exit"]!=0 and probe["accepted"]==accepted
              and sum(line.startswith("LWDOOR1 C ") for line in probe["output"])==accepted,
              "Missing rejected input: " + name)
    small = native["accepted_probes"]["subnormal-position"]
    check(small["exit"]==0 and small["input"].split()[-2]=="1.364509167020559e-308"
          and small["output"][-1]==f"LWDOOR1 END {run_id} 1" and small["output"][1].startswith(f"LWDOOR1 C {run_id} 1 "),
          "Missing real target regression for the near-zero latch sensor")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as stream:
        rows = list(csv.DictReader(stream))
    wire = load(folder/"wire.json.gz")
    if mutation is not None:
        mutation(wire)
    survey, criteria = load(SURVEY)["door"], load(CRITERIA)
    gate_x, gate_y = survey["center_xy_m"]
    counts, first = {}, {}
    guest_ns, roundtrip_ns = [], []
    check(len(wire)==len(rows) and len(wire)>0, "Missing native or physical control rows")
    for seq,(packet,row) in enumerate(zip(wire,rows,strict=True),1):
        a,b = packet["request"].split(), packet["command"].split()
        check(packet["applied_source"]=="CONTROLLER" and row["authority"]=="QNX" and
              0<=packet["host_recv_ns"]-packet["host_send_ns"]<=native["host_lease_ms"]*1_000_000,
              "Expired or substituted native authority")
        check(len(a)==16 and a[:4]==["LWDOOR1",run_id,world,str(seq)] and len(b)==9
              and b[:4]==["LWDOOR1","C",run_id,str(seq)], "Detached guest decision or sample")
        phase=b[7]
        t=float(a[4])
        check(near(t,seq*.02) and phase==row["phase"], "Incorrect sample clock or decision state")
        for value,key in zip(a[5:],
                ("x_m","speed_mps","vehicle_front_m","vehicle_rear_m","vehicle_top_m","vehicle_left_m",
                 "vehicle_right_m","door_stroke_m","door_rate_mps","pin_m","external_beam"),strict=True):
            check(near(value,row[key]), "Observation and plant sensor differ: "+key)
        drive, door, pin = map(float,b[4:7])
        check(all(math.isfinite(v) for v in (drive,door,pin)) and -.11-1e-7 <= drive <= .66+1e-7 and
              -.01 <= door <= survey["stroke_m"]+.035 and 0 <= pin <= .166, "Out-of-domain actuator command")
        for v,key in ((drive,"drive_target_mps"),(door,"door_target_m"),(pin,"pin_target_m")):
            check(near(v,row[key]), "Unapplied or substituted guest decision: "+key)
        occupied = int(row["beam_occupied"]) != 0
        if phase == "CROSS" and drive > 0:
            check(float(row["leaf_bottom_m"])-float(row["vehicle_top_m"]) >= criteria["minimum_overhead_clearance_m"]-1e-6
                  and float(row["vehicle_left_m"]) <= gate_y+survey["clear_width_m"]/2-criteria["minimum_side_clearance_m"]+1e-6
                  and float(row["vehicle_right_m"]) >= gate_y-survey["clear_width_m"]/2+criteria["minimum_side_clearance_m"]-1e-6
                  and int(row["latch_engaged"]) and not int(row["external_beam"]),
                  "Crossing authorized without clearance or lock feedback")
        if phase in ("CLOSE","SECURED"):
            check(float(row["vehicle_rear_m"]) > gate_x + .10 and not occupied,
                  "Closing command while the vehicle or test fixture occupied the opening")
        if phase == "JAM_HOLD":
            check(near(drive,0.) and near(door,row["door_stroke_m"]), "Drive or upward motion requested in jam hold")
        counts[phase] = counts.get(phase,0)+1
        first.setdefault(phase,t)
        check(int(b[8])==int(row["guest_decision_ns"]), "Guest timing no longer belongs to this decision")
        guest_ns.append(int(b[8]))
        roundtrip_ns.append(packet["host_recv_ns"]-packet["host_send_ns"])
    check(native["samples"]==len(rows) and native["end_line"]==f"LWDOOR1 END {run_id} {len(rows)}",
          "Missing final guest sequence")
    return dict(run_id=run_id, native_sha256=digest(folder/"native.json"), wire_sha256=digest(folder/"wire.json.gz"),
                guest_binary_sha256=native["verified_elf_sha256"], command_count=len(rows),
                first_phase_s=first, phase_counts=counts,
                guest_decision_elapsed_ns=distribution(guest_ns), host_round_trip_ns=distribution(roundtrip_ns))


def expired_trial(folder):
    trial, native = load(folder/"trial.json"), load(folder/"native.json")
    check(native["run_id"]==trial["run_id"] and native["host_fallback"]=="HOST_EXPIRED"
          and native["verified_elf_sha256"]==native["build"]["elf_sha256"]
          and native["proof_sha256"]==digest(PROOF), "Unregistered commissioning fallback")
    for name in ("trace.csv","wire.json.gz","native.json","poses.json.gz","actuation.json.gz"):
        check(digest(folder/name)==trial["files"][name], "Changed fallback evidence")
    packets = load(folder/"wire.json.gz")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows)==len(packets)==trial["samples"], "Incomplete fallback timeline")
    lost = next(i for i,p in enumerate(packets) if p["applied_source"]=="HOST")
    elapsed = packets[lost]["host_recv_ns"]-packets[lost]["host_send_ns"]
    check(lost>0 and rows[lost-1]["phase"]=="SECURED" and abs(float(rows[lost-1]["speed_mps"]))<.04
          and elapsed>=native["host_lease_ms"]*1e6, "Expiry was not a measured timeout after reclosure")
    for packet,row in zip(packets[lost:],rows[lost:],strict=True):
        check(row["phase"]=="HOST_EXPIRED" and row["authority"]=="HOST_FALLBACK" and packet["applied_source"]=="HOST"
              and near(row["drive_target_mps"],0) and near(row["door_target_m"],row["door_stroke_m"])
              and near(row["pin_target_m"],row["pin_m"]), "Host hold did not survive subsequent physics steps")
    actual=load(folder/"actuation.json.gz")["rows"]
    check(actual[-1][0]>actual[0][0] and actual[-1][1]==len(rows) and lost+1<len(rows), "Solver stopped at expiry")
    return dict(run_id=trial["run_id"], status="HOST_EXPIRED_AFTER_RECLOSURE", first_tick=lost+1,
                sim_s=float(rows[lost]["time_s"]), observed_wait_ms=round(elapsed/1e6,5),
                remaining_ticks=len(rows)-lost, previous_phase=rows[lost-1]["phase"], trial_sha256=digest(folder/"trial.json"))


def audit(root, negative=False):
    runs = {case:wire_audit(root/case) for case in ("nominal","jammed","obstruction")}
    check(len({r["guest_binary_sha256"] for r in runs.values()})==1, "Different programs in matched native cases")
    for case in ("nominal","obstruction"):
        phases = runs[case]["first_phase_s"]
        check(phases["LOCK"]<phases["CROSS"]<phases["SECURED"], "Incomplete door cycle")
    jam = runs["jammed"]["first_phase_s"]
    check("OPEN" in jam and "JAM_HOLD" in jam and "CROSS" not in jam, "Jammed gate admitted the loaded vehicle")
    obs = runs["obstruction"]["first_phase_s"]
    check(obs["CLOSE"]<obs["REOPEN"]<obs["SECURED"], "No measured closing interruption and recovery")
    if negative:
        def replay(w):
            w[25]["command"] = w[24]["command"]
        def bad_model(w):
            w[2]["request"]=w[2]["request"].replace(w[2]["request"].split()[2],"0"*64)
        def change_speed(w):
            i=next(i for i,p in enumerate(w) if p["command"].split()[7]=="OPEN")
            cmd=w[i]["command"].split()
            cmd[4]="0.6"
            w[i]["command"]=" ".join(cmd)
        for change in (replay,bad_model,change_speed):
            try:
                wire_audit(root/"nominal", mutation=change)
            except ValueError:
                continue
            raise ValueError("Accepted corrupted wire record: "+change.__name__)
    return dict(schema="loadwise-shipping-door-native-audit/1", runs=runs,
                commissioning=expired_trial(root/"commissioning/late-after-close"),
                clocks="Guest CLOCK_MONOTONIC brackets the decision function only. Windows monotonic time brackets the host exchange, including transport. Quantiles use nearest rank separately on each clock.")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=ARCHIVE)
    parser.add_argument("--negative",action="store_true")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--write",action="store_true")
    args=parser.parse_args()
    report=audit(args.dir,args.negative)
    out=args.dir/"native-audit.json"
    if args.check:check(report==load(out), "Native decision audit differs")
    if args.write:out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(report,indent=2))
