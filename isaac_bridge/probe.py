"""Headless fixed-step PhysX straight-line feasibility test, optionally closing LW2 through QNX."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import secrets
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.parameters import SPEC, parameters
from isaac_bridge.resources import ResourceSamples


def applied_torque(target, forward, signed_limit, mass, dt, spec=SPEC):
    requested = (target - forward) / max(dt, 0.06)
    if requested * signed_limit <= 0:
        return 0.0
    force = math.copysign(min(abs(requested), abs(signed_limit)), signed_limit) * mass
    physical_cap = spec["drive_force_n"] if force > 0 else spec["brake_force_n"]
    return math.copysign(min(abs(force), physical_cap), force) * spec["wheel_radius_m"] / 4.0


def native_link(args, run_id):
    from gazebo_bridge.native_campaign import Service, Target
    from route_net.client import RouteLink

    # Only accepted by the existing pinned-key, proof-hash-verified launcher.
    local = json.loads(args.operator.read_bytes())
    target = Target(SimpleNamespace(guest=local["guest"], user=local["user"], ssh_port=22,
                                    proof=args.proof, identity_file=Path(local["identity_file"]),
                                    known_hosts=Path(local["known_hosts"])))
    target.verify()
    service = Service(target, run_id, args.policy)
    try:
        service.ready_state()
        link = RouteLink((target.guest, service.port), run_id, args.profile, args.policy)
    except BaseException:
        service.close()
        raise
    return service, link, {"qnx_build_revision": target.proof["build_revision_declared"],
                           "qnx_sha256": target.expected, "ready": service.ready,
                           "guest_identity": target.proof["guest_identity"]}


def run(args, app, report):
    import numpy as np
    import omni.timeline
    import omni.usd
    from isaacsim.core.experimental.prims import Articulation, RigidPrim
    from isaacsim.core.simulation_manager import SimulationManager
    from pxr import PhysxSchema, UsdPhysics

    context = omni.usd.get_context()
    if not context.open_stage(str(args.stage.resolve())):
        raise RuntimeError("Could not open the authored stage")
    stage = context.get_stage()
    spec = SPEC
    if args.model:
        from sim.endurance import SPEC as spec, model_sha256
        if stage.GetPrimAtPath("/World/Rover").GetAttribute("loadwise:modelSha256").Get() != model_sha256():
            raise ValueError("Stage physics belongs to a different vehicle")
        report.update(model_id=args.model, model_sha256=model_sha256())
    elif stage.GetPrimAtPath("/World/Rover").HasAttribute("loadwise:modelId"):
        raise ValueError("The model must be selected for a versioned physics stage")
    if stage.GetPrimAtPath("/World/Rover").GetAttribute("loadwise:profile").Get() != args.profile:
        raise ValueError("Stage and requested payload profile differ")
    # Author the timestep directly on the existing scene before simulation startup.
    # Wait for Kit's stage notification before consulting SimulationManager's scene cache.
    scene = stage.GetPrimAtPath("/World/Physics")
    PhysxSchema.PhysxSceneAPI.Apply(scene).CreateTimeStepsPerSecondAttr(round(1 / args.dt))
    articulation = PhysxSchema.PhysxArticulationAPI.Apply(stage.GetPrimAtPath("/World/Rover/base"))
    self_collision = articulation.CreateEnabledSelfCollisionsAttr(False)
    report["self_collision_enabled"] = self_collision.Get()
    app.update()
    SimulationManager.set_device("cpu")
    timeline = omni.timeline.get_timeline_interface()
    timeline.play()
    app.update()
    base = Articulation("/World/Rover/base")
    corners = ("fl", "fr", "rl", "rr")
    dofs = base.get_dof_indices(["spin_" + c for c in corners])
    steer_dofs = base.get_dof_indices(["steer_" + c for c in corners])
    wheels = [RigidPrim("/World/Rover/wheel_" + c) for c in corners]
    report["physics_scenes"] = [str(p.GetPath()) for p in stage.Traverse() if p.IsA(UsdPhysics.Scene)]
    report["engine_dt_s"] = SimulationManager.get_physics_dt()
    if len(report["physics_scenes"]) != 1 or not math.isclose(report["engine_dt_s"], args.dt, rel_tol=1e-5):
        raise ValueError("Engine failed the single-scene fixed-timestep check")
    report["dof_names"] = list(base.dof_names)
    report["spin_indices_fl_fr_rl_rr"] = dofs.numpy().tolist()
    report["body_names"] = list(base.link_names)
    report["instantiated_mass_kg"] = base.get_link_masses().numpy().tolist()
    report["instantiated_link_com_m"] = base.get_link_coms()[0].numpy().tolist()
    report["instantiated_link_inertias"] = base.get_link_inertias().numpy().tolist()
    report["wheel_torque_cap_Nm"] = base.get_dof_max_efforts(dof_indices=dofs).numpy().tolist()
    mass = parameters(args.profile,args.model)["mass_kg"]
    planner = None
    if args.gpu_proposal:
        import warp
        from isaac_bridge.gpu_proposal import CANDIDATES, ENTRY_X, MAX_AGE, RADIUS, Planner, Sample
        from isaac_bridge.gpu_proposal_warp import CudaArcs
        backend = CudaArcs()
        planner = Planner(backend)
        report["gpu_planner"] = dict(device=str(backend.device), device_name=backend.device.name,
                                     warp_version=warp.__version__, candidates=CANDIDATES, source_limit_s=MAX_AGE,
                                     proposal="constant-curvature arc waypoint tracker", policy=args.policy,
                                     trajectory="0.28 m straight into a 0.62 m radius left quarter-circle",
                                     kernel_sha256=hashlib.sha256((ROOT/"isaac_bridge/gpu_proposal_warp.py").read_bytes()).hexdigest())
    service = link = None
    data, packets = [], []
    try:
        if args.proof:
            service, link, details = native_link(args, report["run_id"])
            report.update(details)
        start = time.monotonic()
        if link:
            link.packet_observer = lambda direction, packet, wall: packets.append([wall-start, direction, packet])
        period = 0.010
        previous_sample_perf = None
        stride = round(period / args.dt)
        spin = 0.0
        command = None
        generation = 1
        fresh_before_start = set()
        hx, hy = parameters(args.profile,args.model)["support_half_m"]
        steer_targets = [math.atan2(args.turn * x, 1 - args.turn * y)
                         for x,y in ((hx,hy),(hx,-hy),(-hx,hy),(-hx,-hy))]
        for i in range(round(3.3 / period)):
            sim_time = i * period
            # Align asynchronous QNX/host leases to wall time without dropping physical steps.
            if link:
                if planner:
                    if previous_sample_perf is not None:
                        time.sleep(max(0.0, previous_sample_perf + period - time.perf_counter()))
                    previous_sample_perf = time.perf_counter()
                else:
                    time.sleep(max(0.0, start + sim_time - time.monotonic()))
            pos, quat = base.get_world_poses()
            x, y, z = map(float, pos.numpy()[0])
            qw, qx, qy, qz = map(float, quat.numpy()[0])
            velocity, _ = base.get_velocities()
            vx, vy, vz = map(float, velocity.numpy()[0])
            observed = time.monotonic()
            yaw = math.atan2(2 * (qw*qz + qx*qy), 1 - 2 * (qy*qy + qz*qz))
            tilt = math.acos(max(-1., min(1., 1 - 2 * (qx*qx + qy*qy))))
            forward = vx * math.cos(yaw) + vy * math.sin(yaw)
            request = 0.72 if 0.6 <= sim_time < 1.85 else 0.0
            requested_curve = route_curve = 0.
            to_turn = 10.
            planner_wall = observed
            plan = None
            if planner:
                if args.planner_stop and sim_time >= 1.45 and "planner_stop" not in report:
                    planner.request_stop()
                    report["planner_stop"] = {"kind":"ordered CUDA planner thread shutdown", "sim_s":sim_time,
                                              "host_s":observed-start, "forward_mps":forward}
                plan = planner.submit(Sample(i+1, observed, x, y, yaw, math.hypot(vx,vy)))
                # Relinquish the Python interpreter after signaling the worker.
                # This never waits for a proposal; physics consumes the last fresh result.
                time.sleep(0)
                # Explicit one-time start at rest. A later planner/controller fault
                # leaves the same generation latched until a new run is requested.
                if sim_time < 0.60 and generation == 1:
                    if not plan or abs(forward) >= 0.02:
                        fresh_before_start.clear()
                    else:
                        fresh_before_start.add(plan["tick"])
                    if sim_time >= 0.50 and len(fresh_before_start) >= 3:
                        generation = 2
                        report["gpu_planner"]["rearm_at_rest_sim_s"] = sim_time
                request = 1.55 if generation == 2 and 0.6 <= sim_time < 1.85 and plan else 0.
                if plan:
                    planner_wall = plan["source_wall"]
                    requested_curve = plan["curvature_per_m"] if request else 0.
                    to_turn = ENTRY_X - plan["progress_m"]
                    route_curve = 1/RADIUS if plan["progress_m"] <= ENTRY_X+math.pi*RADIUS/2 else 0.
            if link:
                if args.fault and service.request_time is None and sim_time >= 1.45:
                    report["termination"] = {**service.stop(), "sim_s": sim_time, "speed_mps": forward}
                command = link.exchange(tick=i + 1, sim_ms=round(1000 * sim_time),
                                        measured_ms=round(1000 * sim_time), sample_wall=observed,
                                        planner_wall=planner_wall, speed=math.hypot(vx, vy), nominal=request,
                                        clearance=max(0., 4.0-x), generation=generation, forward=forward,
                                        to_turn=to_turn, route_curvature=route_curve, requested_curvature=requested_curve,
                                        valid=(not planner or plan is not None),
                                        previous_ax=spin*4/(SPEC["wheel_radius_m"]*mass))
                command.expire(time.monotonic())
                target, signed = command.target, command.accel
                reason, sample, command_id = command.reason, command.source_seq, command.command_seq
            else:
                target = request
                signed = 1.0 if target > forward else -1.5
                reason, sample, command_id = "CALIBRATION", 0, 0
            spin = applied_torque(target, forward, signed, mass, args.dt, spec)
            if sim_time < 0.60:  # Passive rest establishes the undriven contact baseline.
                spin = 0.0
            interval = time.monotonic()
            effort = np.full((1, 4), spin, dtype=np.float32)
            if args.turn and sim_time >= 0.6:
                base.set_dof_position_targets(np.array([steer_targets], dtype=np.float32), dof_indices=steer_dofs)
            if planner:
                approved = command.curvature
                steer_targets = [math.atan2(approved*a, 1-approved*b)
                                for a,b in ((hx,hy),(hx,-hy),(-hx,hy),(-hx,-hy))]
                base.set_dof_position_targets(np.array([steer_targets], dtype=np.float32), dof_indices=steer_dofs)
            for _ in range(stride):
                # Hold the same measured-sample command across every finite integration step.
                base.set_dof_efforts(effort, dof_indices=dofs)
                SimulationManager.step()
            step_wall = time.monotonic() - interval
            wheel_speeds = base.get_dof_velocities(dof_indices=dofs).numpy()[0].tolist()
            wheel_gaps = []
            for wheel in wheels:
                xyz, orientation = wheel.get_world_poses()
                extent = spec["wheel_radius_m"]
                if args.model:
                    w, xq, yq, zq = orientation.numpy()[0]
                    axis_z = min(1.,abs(2.*float(w*xq+yq*zq)))
                    extent = extent*math.sqrt(1.-axis_z**2)+spec["wheel_width_m"]*.5*axis_z
                wheel_gaps.append(float(xyz.numpy()[0,2])-extent)
            wheel_angles = base.get_dof_positions(dof_indices=steer_dofs).numpy()[0].tolist()
            data.append([i+1, sim_time, observed-start, request, sample, command_id, target, reason,
                         spin, x, y, z, forward, vz, tilt, step_wall, *wheel_speeds, *wheel_gaps, yaw, *wheel_angles])
            if planner:
                data[-1].extend([plan["tick"] if plan else 0, requested_curve, approved, *steer_targets])
        wall = time.monotonic() - start
        if service:
            service.confirm()
            report["native_exit"] = service.exit_line
        matrix = np.array(data, dtype=object)
        resting = matrix[(matrix[:, 1] >= 0.45) & (matrix[:, 1] < 0.59)]
        moving = matrix[(matrix[:, 1] >= 1.30) & (matrix[:, 1] < 1.45)]
        rest_v = float(max(abs(resting[:, 12].astype(float))))
        rest_vz = float(max(abs(resting[:, 13].astype(float))))
        rest_tilt = float(max(abs(resting[:, 14].astype(float))))
        speed = float(max(moving[:, 12]))
        stop_speed = float(max(abs(matrix[-10:, 12].astype(float))))
        decel_start = 1.45 if args.fault or args.planner_stop else 1.85
        braking = [row for row in data if row[1] >= decel_start and row[12] > 0.05 and row[8] < 0]
        first_x = float(resting[0, 9])
        displacement = float(matrix[-1, 9]) - first_x
        tests = {"stable_rest": rest_v < 0.015 and rest_vz < 0.015 and rest_tilt < 0.03,
                 "positive_motion": speed > 0.15 and displacement > 0.15,
                 "bounded_brake": stop_speed < 0.05 and len(braking) >= 3,
                 "tilt": float(max(matrix[:, 14])) < 0.12}
        if args.turn:
            yaw_change = float(matrix[-1, 24] - resting[0, 24])
            lateral = float(matrix[-1, 10] - resting[0, 10])
            actual_angles = np.mean(matrix[130:145,25:29].astype(float), axis=0)
            side = math.copysign(1, args.turn)
            tests.update(signed_yaw=side*yaw_change >= 0.20, signed_lateral=side*lateral >= 0.05,
                         steer_tracking=bool(max(abs(actual_angles - steer_targets)) < 0.08))
            report.update(requested_curvature_per_m=args.turn, measured_yaw_change_rad=yaw_change,
                          measured_lateral_displacement_m=lateral, steer_targets_fl_fr_rl_rr_rad=steer_targets,
                          measured_mean_steer_fl_fr_rl_rr_rad=actual_angles.tolist())
        if link:
            tests["native_command_causality"] = any(row[4] > 0 and row[5] > 0 and row[8] > 0 for row in data)
        if planner:
            tests["gpu_bent_path"] = float(matrix[-1,24]-resting[0,24]) > 0.15 and float(matrix[-1,10]-resting[0,10]) > 0.035
            tests["qnx_limited_motion"] = any(row[4] and row[3] > row[6]+0.10 and row[6] > 0 and row[8] > 0 for row in data)
            tests["gpu_valid"] = planner.error is None and len(planner.completed) > 100
            if args.planner_stop:
                after = [r for r in data if r[1] > report["planner_stop"]["sim_s"]+0.20]
                tests["worker_stopped_in_motion"] = not planner.worker.is_alive() and report["planner_stop"]["forward_mps"] > .15
                tests["native_stopped_on_lost_proposal"] = any(r[7] in {"INVALID","STALE_PLANNER"} and r[8]<0 for r in after)
                tests["no_restart"] = all(r[6] == 0 and r[29] == 0 for r in after)
        if args.fault:
            tests["loss_while_moving"] = report["termination"]["speed_mps"] > 0.15
            tests["host_expiry"] = any(row[1]>1.45 and row[7]=="HOST_EXPIRED" and row[8]<0 for row in data)
        report.update(rest_forward_mps=rest_v, rest_vertical_mps=rest_vz, rest_tilt_rad=rest_tilt,
                      motion_speed_mps=speed, displacement_m=displacement, final_speed_mps=stop_speed,
                      braking_samples_above_0p05mps=len(braking),
                      measured_rtf=3.3/wall, elapsed_wall_s=wall, physics_steps=len(data)*stride,
                      physics_batch_p50_ms=float(np.percentile(matrix[:, 15].astype(float),50)*1000),
                      physics_batch_p95_ms=float(np.percentile(matrix[:, 15].astype(float),95)*1000),
                      sample_period_s=period, requested_wall_pacing=bool(link),
                      overrun_batches=sum(row[15] > period for row in data), checks=tests,
                      status="PASS" if all(tests.values()) else "FAIL")
    finally:
        if planner:
            planner.close()
            report["gpu_planner"]["error"] = planner.error
            if planner.completed:
                with (args.out/"proposals.csv").open("w", newline="", encoding="utf-8") as out:
                    writer = csv.DictWriter(out, fieldnames=planner.completed[0].keys())
                    writer.writeheader()
                    for result in planner.completed:
                        writer.writerow({**result, "source_wall":result["source_wall"]-start})
        if link:
            link.sock.close()
        if service:
            service.close()
        timeline.stop()
        with (args.out/"trace.csv").open("w", newline="", encoding="utf-8") as out:
            writer = csv.writer(out)
            writer.writerow("tick sim_s host_s request_mps source_sample command_seq target_mps reason wheel_torque_Nm x_m y_m z_m forward_mps vz_mps tilt_rad batch_wall_s".split() +
                            [f"post_{name}_{corner}" for name in ("spin_radps", "tire_gap_m") for corner in corners] +
                            ["yaw_rad"] + [f"post_steer_rad_{corner}" for corner in corners] +
                            (["gpu_source_tick","requested_curvature_per_m","approved_curvature_per_m"] +
                             [f"steer_target_rad_{corner}" for corner in corners] if planner else []))
            writer.writerows(data)
        if packets:
            with (args.out/"packets.csv").open("w", newline="", encoding="utf-8") as out:
                writer = csv.writer(out)
                writer.writerow(("host_s","direction","datagram"))
                writer.writerows(packets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--profile", choices=SPEC["profiles"], required=True)
    parser.add_argument("--model", choices=("endurance-v2",))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dt", type=float, choices=(0.002, 0.001), default=0.002)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--operator", type=Path, help="Ignored local target configuration")
    parser.add_argument("--policy", choices=("adaptive", "conservative", "nominal"), default="adaptive")
    parser.add_argument("--fault", action="store_true")
    parser.add_argument("--gpu-proposal", action="store_true", help="RTX CUDA arc proposal with required native QNX approval")
    parser.add_argument("--planner-stop", action="store_true", help="Stop the CUDA worker while physics and the QNX governor continue")
    parser.add_argument("--turn", type=float, default=0.0, choices=(-0.8, 0.0, 0.8),
                        help="Open-loop signed-curvature calibration in inverse metres")
    args = parser.parse_args()
    if args.model and args.proof:
        parser.error("Endurance native runs use the model-bound LW3 transport. This PhysX probe measures host dynamics.")
    if bool(args.proof) != bool(args.operator) or (args.fault and not args.proof):
        parser.error("Native runs require both --proof and --operator; --fault requires a native run")
    if args.turn and args.proof:
        parser.error("--turn is an open-loop steering calibration; native tests use the straight runway")
    if args.gpu_proposal and (not args.proof or args.turn or args.policy != "adaptive" or args.profile != "raised_offset"):
        parser.error("--gpu-proposal requires the calibrated raised_offset profile and a verified native adaptive target")
    if args.planner_stop and (not args.gpu_proposal or args.fault):
        parser.error("--planner-stop requires --gpu-proposal and an available native governor")
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"run_id":"isaac-"+secrets.token_hex(8), "profile":args.profile, "dt":args.dt,
              "mode":"native QNX" if args.proof else "open-loop calibration",
              "physics_device":"cpu", "render_headless":True, "isaac_release_requested":"6.2.0",
              "source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "stage_sha256":hashlib.sha256(args.stage.read_bytes()).hexdigest(), "status":"FAIL"}
    report["git_head_at_start"] = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    report["git_dirty_at_start"] = bool(subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"], text=True).strip())
    source = ROOT/"sim"/("endurance-v2.json" if args.model else "profiles.json")
    report["canonical_config_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    app = None
    usage = ResourceSamples()
    try:
        from isaacsim import SimulationApp
        app = SimulationApp({"headless":True, "width":1280, "height":720})
        run(args, app, report)
    except BaseException as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        report["resources"] = usage.finish()
        (args.out/"report.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        if app is not None:
            app.close()
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
