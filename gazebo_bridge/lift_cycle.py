"""Raise, lower, and set down a free pallet with the stationary four-wheel forklift."""
import argparse
import csv
import json
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.forklift_trial import compressed_json, lowest_runner, pose_vector
from gazebo_bridge.mission import Rover, clamp, gz
from gazebo_bridge.takeover_trial import digest
from scripts.provenance import source_sha256
from sim.forklift_world import HEIGHTS, PICKUP_X, forklift_world


SAMPLE_DT = .02
T_END = 14.
LINKS = ['base', 'fork', 'load', 'wheel_fl', 'wheel_fr', 'wheel_rl', 'wheel_rr']
SOURCES = ('gazebo_bridge/lift_cycle.py', 'gazebo_bridge/forklift_trial.py',
           'gazebo_bridge/mission.py', 'sim/forklift_world.py', 'sim/gazebo_world.py',
           'sim/parameters.py', 'sim/profiles.json', 'gazebo_bridge/lift_cycle_criteria.json')
# Each row denotes the start of an interval and the commanded carriage coordinate at its start.
PROGRAM = ((0., 0., 'settle'), (.5, 0., 'raise_low'), (1.5, HEIGHTS['low'], 'hold_low'),
           (3., HEIGHTS['low'], 'raise_high'), (5.5, HEIGHTS['high'], 'hold_high'),
           (7., HEIGHTS['high'], 'lower_low'), (9.5, HEIGHTS['low'], 'hold_returned_low'),
           (11., HEIGHTS['low'], 'set_down'), (12.5, 0., 'hold_floor'), (T_END, 0., 'hold_floor'))


def reference(t):
    for (start, first, label), (end, last, _) in zip(PROGRAM, PROGRAM[1:]):
        if t < end:
            return label, first + (last-first)*(t-start)/(end-start)
    return PROGRAM[-1][2], PROGRAM[-1][1]


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+'\n', encoding='utf-8', newline='\n')


def record(out, dt, invocation):
    out.mkdir(parents=True, exist_ok=False)
    sdf = ET.fromstring(forklift_world('low', dt))
    sdf.find(".//model[@name='rover']/pose").text = f'{PICKUP_X} 0 .005 0 0 0'
    world_file = out/'world.sdf'
    world_file.write_bytes(ET.tostring(sdf, encoding='utf-8'))
    run_id = 'lift-cycle-'+secrets.token_hex(8)
    fixture = gz.TestFixture(str(world_file.resolve()))
    rover = joint = problem = None
    previous_force = 0.
    links, frames, rows = [], [], []

    def update(info, ecm):
        nonlocal rover, joint, links, previous_force, problem
        if problem:
            return
        try:
            n = int(info.iterations)-1
            t = n*dt
            if rover is None:
                rover = Rover(ecm)
                world = gz.World(gz.world_entity(ecm))
                robot = gz.Model(world.model_by_name(ecm, 'rover'))
                pallet = gz.Model(world.model_by_name(ecm, 'pallet'))
                joint = gz.Joint(robot.joint_by_name(ecm, 'lift'))
                joint.enable_position_check(ecm)
                joint.enable_velocity_check(ecm)
                links = [rover.base, gz.Link(robot.link_by_name(ecm, 'fork')),
                         gz.Link(pallet.link_by_name(ecm, 'load')), *[w for _, _, _, w in rover.wheels]]
            q, dq = joint.position(ecm), joint.velocity(ecm)
            if not q or not dq:
                if n > 2:
                    raise RuntimeError('Missing prismatic coordinate')
                return
            phase, target = reference(t)
            if n and n % round(SAMPLE_DT/dt) == 0:
                tick = len(rows)
                poses = [pose_vector(link, ecm) for link in links]
                frames.append(dict(tick=tick, time_s=t, poses=poses))
                rows.append(dict(tick=tick, time_s=t, phase=phase, target_q_m=target,
                                 fork_q_m=q[0], fork_dq_mps=dq[0], pallet_bottom_m=lowest_runner(poses[2]),
                                 applied_force_previous_step_n=previous_force))
            # Reuse the recorded forklift servo and bounded gravity feedforward.
            supported_fraction = clamp((target-.019)/.026, 0., 1.)
            previous_force = clamp((6+33*supported_fraction)*9.80665 + 8500*(target-q[0])-550*dq[0], -750., 750.)
            joint.set_force(ecm, [previous_force])
            rover.apply(ecm, 0., 0., .34, .22)
        except Exception as exc:
            problem = exc

    fixture.on_pre_update(update)
    fixture.finalize()
    if not fixture.server().run(True, round(T_END/dt)+1, False) or problem:
        raise RuntimeError('Gazebo lift cycle stopped') from problem
    if len(rows) != round(T_END/SAMPLE_DT):
        raise ValueError('Incomplete lift cycle')
    with (out/'trace.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/'poses.json.gz', dict(schema='loadwise-free-pallet-world-poses/1', run_id=run_id,
                    frame='world', units='m', link_order=LINKS, pose_components=['x','y','z','qx','qy','qz','qw'],
                    sample_step_s=SAMPLE_DT, frames=frames))
    packages = {}
    for pattern in ('gz-sim8-*.json','dartsim-cpp-*.json'):
        for path in (Path(sys.prefix)/'conda-meta').glob(pattern):
            package = json.loads(path.read_bytes())
            packages[package['name']] = [package['version'],package['build']]
    dump(out/'mission.json', dict(schema='loadwise-fork-lift-cycle/1', run_id=run_id, mode='HOST REFERENCE',
         engine='Gazebo Sim 8 / DART', installed_packages=packages,
         host=platform.system()+' '+platform.machine(), python=platform.python_version(), step_s=dt, sample_step_s=SAMPLE_DT,
         samples=len(frames), duration_s=T_END, clock='Gazebo simulation seconds from release',
         drive='zero commanded wheel efforts, finite contacts, unconstrained base', vertical_actuator='host finite prismatic effort',
         load='30 kg rigid carton fixed to a 3 kg pallet; combined load free relative to the rover',
         program=PROGRAM, invocation=invocation, source_revision=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
         source_dirty=bool(subprocess.check_output(['git','status','--porcelain','--',*SOURCES],text=True)),
         source_sha256_lf={p:source_sha256(ROOT/p) for p in SOURCES},
         artifact_sha256={k:digest(out/k) for k in ('world.sdf','poses.json.gz','trace.csv')}))
    print(f'{run_id}: {len(rows)} real Gazebo samples, {dt*1000:g} ms step, {out}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    invocation = ['python','gazebo_bridge/lift_cycle.py', *sys.argv[1:]]
    for dt in (.002, .001):
        record(args.out/f'{round(dt*1000)}ms', dt, invocation)
