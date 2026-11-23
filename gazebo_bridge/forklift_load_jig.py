"""Weigh the free pallet from a stationary mast's loaded-minus-tare servo effort."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.mission import Rover, clamp, gz
from gazebo_bridge.forklift_trial import lowest_runner, pose_vector
from sim.forklift_world import PICKUP_X, forklift_world
from scripts.provenance import source_sha256


def weigh(out, lateral_offset, step):
    sdf = ET.fromstring(forklift_world('low', step))
    sdf.find(".//model[@name='rover']/pose").text = f'{PICKUP_X} 0 .005 0 0 0'
    sdf.find(".//model[@name='pallet']/pose").text = f'1.30 {lateral_offset} .001 0 0 0'
    out.mkdir()
    world_file = out/'world.sdf'
    world_file.write_bytes(ET.tostring(sdf, encoding='utf-8'))
    fixture = gz.TestFixture(str(world_file.resolve()))
    mast = pallet = rover = problem = None
    integral = previous_force = 0.
    rows = []

    def update(info, ecm):
        nonlocal mast, pallet, rover, integral, previous_force, problem
        if problem:
            return
        try:
            n = int(info.iterations)-1
            t = n*step
            if mast is None:
                world = gz.World(gz.world_entity(ecm))
                robot = gz.Model(world.model_by_name(ecm, 'rover'))
                mast = gz.Joint(robot.joint_by_name(ecm, 'lift'))
                mast.enable_position_check(ecm)
                mast.enable_velocity_check(ecm)
                pallet_model = gz.Model(world.model_by_name(ecm, 'pallet'))
                pallet = gz.Link(pallet_model.link_by_name(ecm, 'load'))
                rover = Rover(ecm)
            pos, vel = mast.position(ecm), mast.velocity(ecm)
            if not pos or not vel:
                return
            goal = clamp((t-.5)*.10, 0., .14)
            err = goal-pos[0]
            if n % round(.02/step) == 0:
                rows.append(dict(time_s=t, goal_m=goal, fork_q_m=pos[0], fork_dq_mps=vel[0],
                                 applied_force_previous_step_n=previous_force, lowest_runner_m=lowest_runner(pose_vector(pallet, ecm))))
            integral = clamp(integral + step*err, -.08, .08)
            # Only carriage tare is supplied. Load effort comes from measured position error.
            previous_force = clamp(6*9.80665 + 7500*err - 430*vel[0] + 7500*integral, -750., 750.)
            mast.set_force(ecm, [previous_force])
            rover.apply(ecm, 0., 0., .34, .22)
        except Exception as exc:
            problem = exc

    fixture.on_pre_update(update)
    fixture.finalize()
    if not fixture.server().run(True, round(10/step)+1, False) or problem:
        raise RuntimeError('Jig did not finish') from problem
    with (out/'trace.csv').open('w', newline='', encoding='utf-8') as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    steady = [r for r in rows if r['time_s'] >= 9]
    return dict(lateral_offset_m=lateral_offset, step_s=step, steady_observations=len(steady),
                mean_actuator_force_n=mean(r['applied_force_previous_step_n'] for r in steady),
                max_fork_speed_mps=max(abs(r['fork_dq_mps']) for r in steady),
                max_height_error_m=max(abs(r['goal_m']-r['fork_q_m']) for r in steady),
                runner_height_range_m=[min(r['lowest_runner_m'] for r in steady), max(r['lowest_runner_m'] for r in steady)],
                trace_sha256=hashlib.sha256((out/'trace.csv').read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    results = []
    expected = (30+3)*9.80665
    assumptions = dict(steady_window_s=[9.,10.], max_abs_mast_speed_mps=.002, max_abs_mast_error_m=.003,
                       expected_reaction_delta_n=expected, max_fractional_weight_error=.02,
                       loaded_runner_min_m=.10, missed_runner_max_m=.003)
    (args.out/'criteria.json').write_text(json.dumps(assumptions, indent=2)+'\n')
    for step in (.002,.001):
        hit = weigh(args.out/f'aligned-{round(step*1000)}ms', 0., step)
        miss = weigh(args.out/f'missed-{round(step*1000)}ms', .65, step)
        delta = hit['mean_actuator_force_n']-miss['mean_actuator_force_n']
        checks = dict(both_carriages_reach_selected_height=max(r['max_height_error_m'] for r in (hit,miss)) < .003,
                      both_carriages_quiet=max(r['max_fork_speed_mps'] for r in (hit,miss)) < .002,
                      aligned_load_clears_floor=hit['runner_height_range_m'][0] > .10,
                      missed_load_stays_on_floor=miss['runner_height_range_m'][1] < .003,
                      measured_effort_delta_matches_weight=abs(delta/expected-1) < .02)
        results.append(dict(step_s=step, aligned=hit, missed=miss, loaded_minus_tare_n=delta,
                            indicated_load_kg=delta/9.80665, checks=checks))
    report=dict(schema='loadwise-forklift-load-jig/1', source_sha256_lf=source_sha256(Path(__file__)),
                fixture='Same positioned finite wheel model and feedback controller. Only initial pallet lateral offset changes.',
                force_measurement='Mean bounded applied prismatic effort after velocity settles; loaded minus tare projected along lift axis.',
                passed=all(all(r['checks'].values()) for r in results), results=results)
    (args.out/'report.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print(json.dumps(report, indent=2))
    sys.exit(0 if report['passed'] else 1)
