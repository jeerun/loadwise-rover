"""Derive physical outcomes and source-linked native decisions from the registered capture files."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.endurance_campaign import DEFAULT_PLAN, cases
from gazebo_bridge.native_campaign import ensure, write_json
from runtime.target_proof import sha
from scripts.provenance import source_sha256


def source_ages(folder, rows):
    origins={}
    with gzip.open(folder/"packets.csv.gz","rt",encoding="ascii",newline="") as stream:
        for packet in csv.DictReader(stream):
            parts=packet["datagram_ascii"].split()
            if parts[1]=="S" and packet["direction"]=="tx":
                origins[int(parts[3])]=(float(packet["host_elapsed_s"]),max(int(parts[8]),int(parts[9])))
    ages=[]
    for row in rows:
        if float(row["target_mps"])>0:
            origin,age=origins[int(row["source_seq"])]
            ages.append(1000*(float(row["host_elapsed_s"])-origin)+age)
    return dict(samples=len(ages),max_ms=max(ages),over_100ms=sum(v>=100 for v in ages),
                method="Host send-to-apply duration plus the greater ceiled sensor/planner age in the originating state")


def trial_record(folder, deployment, plan):
    name=folder.name
    mission=json.loads((folder/"mission.json").read_bytes())
    native=json.loads((folder/"native.json").read_bytes())
    rid=mission["run_id"]
    ensure(native["status"] in ("passed","failed") and native.get("guest_binary_verified_this_trial")
           and native.get("service_wait_status") in (143,271) and native["protocol"]=="LW3" and native["run_id"]==rid
           and mission["model_sha256"]==native["model_sha256"]==deployment["model_sha256"]
           and native["route_governord_sha256"]==deployment["guest_roundtrip_sha256"]["route_governord"],
           "Unverified native receipt: "+name)
    for file,key in (("mission.json","mission_sha256"),("trace.csv","trace_sha256"),("packets.csv.gz","wire_sha256"),
                     ("poses.json.gz","poses_sha256"),("world.sdf","world_sha256")):
        ensure(sha(folder/file)==native[key],f"Artifact digest differs: {name}/{file}")
    with (folder/"trace.csv").open(newline="") as stream:
        rows=list(csv.DictReader(stream))
    first_pose=None
    with gzip.open(folder/"poses.json.gz","rt",encoding="utf8") as stream:
        poses=json.load(stream)
        ensure(poses["run_id"]==rid and poses["model_sha256"]==native["model_sha256"] and
               len(poses["link_order"])==9 and all(f["step"]==i for i,f in enumerate(poses["frames"])),
               "Discontinuous body/link samples: "+name)
        first_pose=poses["frames"][0]["poses"][0]
        n_poses=len(poses["frames"])
    packet_audit=native["packet_audit"]
    ensure(packet_audit["positive_target_samples_joined"]>0 and not packet_audit["mismatched_sample_ticks"]
           and packet_audit["complete_stream"],"Source IDs do not join: "+name)
    results=dict(case=name,run_id=rid,model_id=mission["model_id"],profile=mission["profile"],policy=mission["policy"],
                 integration_status=native["status"],integration_error=native.get("error"),
                 failed_integration_checks=[k for k,v in mission["torque_checks"].items() if not v],
                 step_s=mission["step_s"],outcome=mission["outcome"],duration_s=mission["terminal"]["time_s"],
                 mass_kg=mission["profile_parameters"]["mass_kg"],com_m=mission["profile_parameters"]["com_m"],
                 case_kg=mission["profile_parameters"]["payload_mass_kg"],
                 clearance_m=mission["terminal"]["clearance_m"],max_gap_m=mission["max_wheel_gap_m"],
                 peak_speed_mps=mission["peak_speed_mps"],max_cross_track_m=mission["max_cross_track_m"],
                 peak_abs_roll_deg=mission["max_roll_deg"],peak_abs_pitch_deg=max(abs(float(r["pitch_deg"])) for r in rows),
                 peak_contact_slip_mps=max(float(r["max_slip_mps"]) for r in rows),
                 min_predicted_margin_m=mission["min_margin_m"],wheel_gap_gt_10mm_samples=sum(
                     float(r["max_wheel_gap_m"])>plan["failure"]["instability_observation_wheel_gap_m"] for r in rows),
                 speed_reason_counts=mission["reasons"],steering_reason_counts=mission["steering_reasons"],
                 host_expiry_samples=mission["reasons"].get("HOST_EXPIRED",0),joined=packet_audit["positive_target_samples_joined"],
                 source_age_upper_bound=source_ages(folder,rows),
                 samples=len(rows),pose_steps=n_poses,initial_pose_xyzw=first_pose,guest=generation_timing(native),
                 achieved_sim_to_wall=mission["physics_step_pacing"]["achieved_sim_to_wall"],
                 source=dict(receipt=name+"/native.json",mission=name+"/mission.json",trace=name+"/trace.csv",
                             packets=name+"/packets.csv.gz",poses=name+"/poses.json.gz",receipt_sha256=sha(folder/"native.json")))
    # Use the same distance marker in each run, then report each policy's own observed state at that marker.
    turn_mid=plan["route"]["turn_start_m"]+plan["route"]["turn_radius_m"]*math.pi/4
    if any(float(r["s_m"])>=turn_mid for r in rows):
        r=min(rows,key=lambda r:abs(float(r["s_m"])-turn_mid))
        results["turn_mid"]=dict(time_s=float(r["time_s"]),s_m=float(r["s_m"]),requested_mps=float(r["nominal_mps"]),
            approved_mps=float(r["target_mps"]),measured_mps=float(r["speed_mps"]),reason=r["reason"],
            source_seq=int(r["source_seq"]),command_seq=int(r["command_seq"]))
    if mission["scenario"]=="producer-loss":
        event,=mission["termination"]
        expiry=mission["host_expiry_s"]
        # Request host stamp was recorded immediately after writing to SSH. Adding
        # write-to-exit time therefore produces a conservative upper bound on exit receipt.
        exit_bound=event["host_elapsed_s"]+native["stop_request_to_exit_observed_ms"]/1000
        after=[r for r in rows if float(r["host_elapsed_s"])>exit_bound]
        fallback=[r for r in after if r["reason"]=="HOST_EXPIRED" and float(r["force_n"])<-1.]
        start=min(rows,key=lambda r:abs(float(r["host_elapsed_s"])-event["host_elapsed_s"]))
        final=rows[-1]
        results["loss"]=dict(guest_exit_line=native["exit_line"],qnx_pid=native["governor_pid"],
            moving_speed_at_signal_mps=event["speed_mps"],host_expiry_after_request_ms=mission["expiry_after_stop_request_ms"],
            host_elapsed_expiry_s=expiry,source_seq_at_request=int(start["source_seq"]),
            host_elapsed_guest_exit_upper_bound_s=exit_bound,post_confirm_physics_control_samples=len(after),
            post_confirm_samples_with_finite_braking=len(fallback),route_distance_request_to_stop_m=float(final["s_m"])-float(start["s_m"]),
            terminal_speed_mps=float(final["speed_mps"]),finite_braking_observed=bool(fallback))
        ensure(after and fallback and results["outcome"]=="host_expiry_stop","No physical stop after native exit")
    return results


def generation_timing(native):
    data=native["packet_timing"]
    return dict(consecutive_commands=data["consecutive_pairs"],guest_period_ms=data["governor_elapsed_period_ms"],
                host_arrival_period_ms=data["host_arrival_period_ms"],missing=data["missing_within_observed_sequence_range"])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,required=True)
    ap.add_argument("--deployment",type=Path,required=True)
    args=ap.parse_args()
    plan=json.loads(DEFAULT_PLAN.read_bytes())
    deployment=json.loads(args.deployment.read_bytes())
    records={name:trial_record(args.folder/name,deployment,plan) for name,*_ in cases()}
    std=records["raised_offset-adaptive"]
    fine=records["raised_offset-adaptive-fine"]
    repeat=plan["repeat"]
    difference=dict(dock_time_delta_s=abs(fine["duration_s"]-std["duration_s"]),
                    peak_speed_delta_mps=abs(fine["peak_speed_mps"]-std["peak_speed_mps"]),
                    peak_gap_delta_m=abs(fine["max_gap_m"]-std["max_gap_m"]))
    repeat_checks=dict(same_outcome=fine["outcome"]==std["outcome"],
                       sim_time=difference["dock_time_delta_s"]<=repeat["max_dock_time_delta_s"],
                       peak_speed=difference["peak_speed_delta_mps"]<=repeat["max_peak_speed_delta_mps"],
                       wheel_gap=difference["peak_gap_delta_m"]<=repeat["max_peak_wheel_gap_delta_m"])
    matched={}
    for profile in plan["placements"]:
        c=records[profile+"-conservative"]
        a=records[profile+"-adaptive"]
        matched[profile]=dict(fixed_run=c["run_id"],adaptive_run=a["run_id"],
                              fixed_outcome=c["outcome"],adaptive_outcome=a["outcome"],
                              adaptive_minus_fixed_dock_s=(a["duration_s"]-c["duration_s"]
                                  if a["outcome"]==c["outcome"]=="docked" else None))
    write_json(args.folder/"review.json",dict(schema="loadwise-endurance-native-review/1",
               model_id=deployment["model_id"],model_sha256=deployment["model_sha256"],
               plan_sha256_lf=source_sha256(DEFAULT_PLAN),deployment_sha256=sha(args.deployment),records=records,
               matched=matched,finer_step=dict(standard=std["run_id"],fine=fine["run_id"],
                   checks=repeat_checks,absolute_deltas=difference,passed=all(repeat_checks.values()))))
    print(len(records),"completed native records, smaller timestep:",repeat_checks)


if __name__=="__main__":
    main()
