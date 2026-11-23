"""Pick up a free pallet with finite forces, carry it around a turn and dock."""
import argparse
import csv
from collections import deque
import gzip
import json
import math
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.mission import Rover, clamp, gz, nearest, point
from gazebo_bridge.takeover_trial import CommandLog, digest, write_json
from sim.forklift_world import HEIGHTS, LOAD, PALLET_X, PICKUP_X, forklift_world, loaded_parameters
from sim.run_route import BINARY, DELAY, DT, END, RADIUS, TURN_END, TURN_START, govern_curvature
from scripts.provenance import source_sha256


def pose_vector(link, ecm):
    pose = link.world_pose(ecm)
    p, q = pose.pos(), pose.rot()
    values = [p.x(), p.y(), p.z(), q.x(), q.y(), q.z(), q.w()]
    if not all(math.isfinite(v) for v in values) or abs(sum(v*v for v in values[3:])-1) > 1e-7:
        raise RuntimeError('Invalid Gazebo world pose')
    return values


def lowest_runner(pose):
    # The lowest corner of each physical runner box, including pitch and roll.
    _, _, z, qx, qy, qz, qw = pose
    zx, zy, zz = 2*(qx*qz - qw*qy), 2*(qy*qz + qw*qx), 1-2*(qx*qx+qy*qy)
    return min(z + zx*x + zy*y + zz*w - (abs(zx)*dx+abs(zy)*dy+abs(zz)*dz)/2
               for name, _, (dx, dy, dz), (x, y, w), _ in LOAD if name.startswith('runner_'))


def speed_command(law, p, speed, nominal, left, s):
    cx, cy, h = p['com_m']
    fields = (speed, nominal, left, TURN_START-s, 1/RADIUS if s < TURN_END else 0,
              p['mass_kg'], cx, cy, h, *p['support_half_m'], p['friction_mu'], p['drive_force_n'],
              p['brake_force_n'], DELAY + DT, h)
    law.write('LWROUTE1 adaptive ' + ' '.join(format(v, '.15g') for v in fields) + '\n')
    result = law.readline().split()
    if len(result) != 5 or result[3] == 'INVALID':
        raise ValueError('Invalid speed decision: ' + repr(result))
    return float(result[0]), float(result[1]), float(result[2]), result[3]


def compressed_json(path, data):
    payload = json.dumps(data, separators=(',', ':'), allow_nan=False).encode('utf8')
    path.write_bytes(gzip.compress(payload, compresslevel=6, mtime=0))


def run_trial(out, height, step, exchange, producer, run_id, controller_sha256, lift_disabled=False):
    out = Path(out)
    if height not in HEIGHTS or step not in (.001, .002):
        raise ValueError('Invalid fork configuration')
    if not out.is_dir() or any((out/name).exists() for name in ('mission.json','world.sdf','trace.csv','poses.json.gz','commands.json.gz')):
        raise ValueError('Choose an existing trial directory without simulator outputs')
    world_file = out/'world.sdf'
    world_file.write_bytes(forklift_world(height, step).encode())
    fixture = gz.TestFixture(str(world_file.resolve()))
    p = loaded_parameters(height)
    target_q = HEIGHTS[height]
    mass = p['mass_kg']
    control = CommandLog(exchange)
    rover = lift = fork = load = None
    phase, phase_start = 'settle', 0.
    outcome = error = None
    settled_ticks = 0
    q_ref = 0.
    applied = (0., 0., 2., 'SETTLE')
    force = curvature = 0.
    pending, frames, rows, transitions = deque(), [], [], []
    capture_links = []
    order = ['base', 'fork', 'load', 'wheel_fl', 'wheel_fr', 'wheel_rl', 'wheel_rr']
    stride = round(DT/step)
    lift_origin_xy = None
    clear_at_departure = None

    def change(next_phase, t):
        nonlocal phase, phase_start, settled_ticks
        transitions.append(dict(phase=next_phase, time_s=t))
        phase, phase_start, settled_ticks = next_phase, t, 0

    def update(info, ecm):
        nonlocal rover, lift, fork, load, capture_links, q_ref, error, force, curvature, applied
        nonlocal outcome, settled_ticks, lift_origin_xy, clear_at_departure
        if outcome or error:
            return
        try:
            n = int(info.iterations)-1
            t = n * step
            if rover is None:
                rover = Rover(ecm)
                world = gz.World(gz.world_entity(ecm))
                chassis = gz.Model(world.model_by_name(ecm, 'rover'))
                pallet = gz.Model(world.model_by_name(ecm, 'pallet'))
                lift = gz.Joint(chassis.joint_by_name(ecm, 'lift'))
                lift.enable_position_check(ecm)
                lift.enable_velocity_check(ecm)
                fork = gz.Link(chassis.link_by_name(ecm, 'fork'))
                load = gz.Link(pallet.link_by_name(ecm, 'load'))
                capture_links = [rover.base, fork, load, *(wheel for _, _, _, wheel in rover.wheels)]
            q = lift.position(ecm)
            dq = lift.velocity(ecm)
            if n == 0 or not q or not dq:
                if n > 2:
                    raise RuntimeError('No prismatic joint observation')
                return
            q, dq = q[0], dq[0]
            if n % stride == 0:
                tick = len(rows)
                control.tick = tick
                poses = [pose_vector(link, ecm) for link in capture_links]
                frames.append(dict(tick=tick, time_s=t, poses=poses))
                x, y = poses[0][:2]
                px, py = poses[2][:2]
                base_pose = rover.base.world_pose(ecm)
                roll, pitch, yaw = (math.degrees(base_pose.rot().roll()), math.degrees(base_pose.rot().pitch()), base_pose.rot().yaw())
                co, si = math.cos(yaw), math.sin(yaw)
                vel = rover.base.world_linear_velocity(ecm)
                speed, forward = math.hypot(vel.x(), vel.y()), co*vel.x()+si*vel.y()
                pallet_forward = co*(px-x) + si*(py-y)
                pallet_left = -si*(px-x) + co*(py-y)
                clearance = lowest_runner(poses[2])
                s, cross = nearest(x - PICKUP_X, y)
                nominal = requested = 0.
                if phase == 'settle' and t >= .5:
                    change('insert', t)
                if phase == 'insert':
                    nominal = clamp(1.5*(PICKUP_X-x), 0., .22)
                    settled_ticks = settled_ticks+1 if abs(x-PICKUP_X) <= .015 and speed <= .018 else 0
                    if settled_ticks >= 10:
                        change('lift', t)
                        lift_origin_xy = x, y
                    elif t-phase_start > 10:
                        outcome = 'pickup_position_timeout'
                if phase == 'lift':
                    nominal = 0.
                    stable = (abs(q-target_q) <= .012 and abs(dq) <= .025 and speed <= .018 and
                              clearance >= target_q-.045 and abs(pallet_forward-(PALLET_X-PICKUP_X)) < .04 and abs(pallet_left) < .03)
                    settled_ticks = settled_ticks+1 if stable else 0
                    if settled_ticks >= 15:
                        change('carry', t)
                        clear_at_departure = clearance
                    elif t-phase_start > 6:
                        outcome = 'pickup_unconfirmed'
                if phase == 'carry':
                    nominal = min(.85, math.sqrt(max(0., 1.4*(END-s-.14))))
                    tx, ty = point(s+.42)
                    dx, dy = tx + PICKUP_X-x, ty-y
                    requested = clamp(2*(-si*dx+co*dy)/max(.01, dx*dx+dy*dy), -1.6, 1.6)
                    if clearance < .045:
                        outcome = 'pallet_ground_contact_or_loss'
                    elif (abs(pallet_forward-(PALLET_X-PICKUP_X)) > .10 or abs(pallet_left) > .08):
                        outcome = 'pallet_displaced'
                    elif s >= END:
                        outcome = 'crossed_dock_line'
                    elif 0 < END-s <= .25 and cross <= .25 and speed <= .03 and abs(math.degrees(yaw)-90) <= 8:
                        outcome = 'docked'
                if max(abs(roll), abs(pitch)) >= 60:
                    outcome = 'rollover'
                if t >= 30 and not outcome:
                    outcome = 'timeout'
                decision = speed_command(control, p, speed, nominal, END-s, s)
                pending.append((n+round(DELAY/step), decision))
                while pending and pending[0][0] <= n:
                    _, applied = pending.popleft()
                target, drive, brake, reason = applied
                prior = force/mass
                accel = clamp((target-forward)/.12, -brake, drive)
                force = mass*accel
                curvature, steer_reason = govern_curvature(control, 'adaptive', p, speed, requested, accel, prior)
                gap, slip = rover.contact_kinematics(ecm)
                rows.append(dict(tick=tick, time_s=t, phase=phase, x_m=x, y_m=y, yaw_deg=math.degrees(yaw),
                                 roll_deg=roll, pitch_deg=pitch, s_m=s, cross_track_m=cross, speed_mps=speed,
                                 fork_q_m=q, fork_dq_mps=dq, pallet_bottom_m=clearance, pallet_forward_m=pallet_forward,
                                 pallet_left_m=pallet_left, target_mps=target, curvature_1pm=curvature, reason=reason,
                                 steer_reason=steer_reason, force_n=force, wheel_gap_m=gap, slip_mps=slip))
            if phase in ('lift', 'carry') and not lift_disabled:
                q_ref = min(target_q, q_ref+step*.15)
            cargo_fraction = clamp((q_ref-.019)/.026, 0., 1.)
            lift_force = clamp((6 + 33*cargo_fraction)*9.80665 + 8500*(q_ref-q) - 550*dq, -750., 750.)
            lift.set_force(ecm, [lift_force])
            rover.apply(ecm, curvature, force, *p['support_half_m'])
        except Exception as exc:
            error = exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server = fixture.server()
    for _ in range(303):
        if not server.run(True, round(.1/step), False):
            raise RuntimeError('Gazebo stopped')
        if error:
            raise error
        if outcome:
            break
    if not outcome or not rows:
        raise RuntimeError('No terminal physical observation')
    with (out/'trace.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/'poses.json.gz', dict(schema='loadwise-free-pallet-world-poses/1', run_id=run_id,
                    frame='world', units='m', link_order=order, pose_components=['x','y','z','qx','qy','qz','qw'],
                    sample_step_s=DT, frames=frames))
    compressed_json(out/'commands.json.gz', dict(schema='loadwise-takeover-commands/1', run_id=run_id, records=control.records))
    lifted = [r for r in rows if r['phase'] == 'lift']
    transport = [r for r in rows if r['phase'] == 'carry']
    inserted = [r for r in rows if r['phase'] == 'insert']
    metrics = dict(max_pallet_motion_during_insert_m=max((math.hypot(frames[r['tick']]['poses'][2][0]-PALLET_X,
                   frames[r['tick']]['poses'][2][1]) for r in inserted), default=None),
                   max_lifting_base_drift_m=max((math.hypot(r['x_m']-lift_origin_xy[0],
                   r['y_m']-lift_origin_xy[1]) for r in lifted), default=None),
                   max_lifting_base_speed_mps=max((r['speed_mps'] for r in lifted), default=None),
                   min_carry_ground_clearance_m=min((r['pallet_bottom_m'] for r in transport), default=None),
                   max_carry_lateral_displacement_m=max((abs(r['pallet_left_m']) for r in transport), default=None),
                   max_carry_longitudinal_error_m=max((abs(r['pallet_forward_m']-(PALLET_X-PICKUP_X)) for r in transport), default=None),
                   max_carriage_error_during_transport_m=max((abs(r['fork_q_m']-target_q) for r in transport), default=None),
                   max_wheel_gap_m=max(r['wheel_gap_m'] for r in rows), peak_speed_mps=max(r['speed_mps'] for r in rows),
                   departure_clearance_m=clear_at_departure)
    checks = dict(pallet_stayed_at_station_during_entry=bool(inserted) and metrics['max_pallet_motion_during_insert_m'] <= .015,
                  stopped_during_lift=bool(lifted) and metrics['max_lifting_base_drift_m'] <= .02 and metrics['max_lifting_base_speed_mps'] <= .025,
                  attained_selected_height=bool(transport) and metrics['max_carriage_error_during_transport_m'] <= .015,
                  no_contact_with_floor_during_transport=bool(transport) and metrics['min_carry_ground_clearance_m'] >= target_q-.045,
                  pallet_stayed_between_tines=bool(transport) and metrics['max_carry_longitudinal_error_m'] <= .10 and metrics['max_carry_lateral_displacement_m'] <= .08,
                  drove_through_turn_and_docked=outcome == 'docked', no_wheel_gap_over_2mm=max((r['wheel_gap_m'] for r in rows if r['phase']!='settle'),default=1) <= .002)
    sources = ['gazebo_bridge/forklift_trial.py','sim/forklift_world.py','sim/gazebo_world.py','sim/profiles.json','sim/parameters.py',
               'gazebo_bridge/mission.py','gazebo_bridge/takeover_trial.py','sim/run_route.py','include/guardianlab/route_control.hpp','src/route_governor.cpp']
    result = dict(schema='loadwise-free-pallet-trial/1', run_id=run_id, producer=producer, profile=height,
                  step_s=step, control_step_s=DT, clock='Gazebo simulation seconds since initial release',
                  drive_command_delay_s=DELAY, actuator='wheel torque and finite prismatic force',
                  lift_disabled=lift_disabled, target_q_m=target_q, policy='adaptive', loaded_parameters=p,
                  transitions=transitions, outcome=outcome, terminal=rows[-1], metrics=metrics, checks=checks,
                  passed=all(checks.values()), samples=len(rows), commands=len(control.records),
                  controller_sha256=controller_sha256, engine='Gazebo Sim 8 / DART', host=platform.system()+' '+platform.machine(),
                  source_revision=subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
                  source_sha256_lf={f:source_sha256(ROOT/f) for f in sources},
                  artifact_sha256={f:digest(out/f) for f in ['world.sdf','trace.csv','commands.json.gz','poses.json.gz']})
    write_json(out/'mission.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--height', required=True, choices=HEIGHTS)
    parser.add_argument('--step', type=float, default=.002, choices=(.001,.002))
    parser.add_argument('--binary', type=Path, default=BINARY)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--lift-disabled', action='store_true', help='Leave the actuator at its entry height to test the physical pickup interlock')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    with subprocess.Popen([str(args.binary.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1) as proc:
        def exchange(line):
            proc.stdin.write(line+'\n')
            proc.stdin.flush()
            return proc.stdout.readline()
        record = run_trial(args.out, args.height, args.step, exchange, 'host-cpp-lockstep', 'fork-'+secrets.token_hex(8),
                           digest(args.binary), args.lift_disabled)
        proc.stdin.close()
    if proc.returncode:
        raise RuntimeError('Governor exited '+str(proc.returncode))
    print(json.dumps({k:record[k] for k in ('outcome','passed','metrics','checks')}, indent=2), flush=True)
