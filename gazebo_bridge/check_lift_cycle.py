"""Audit measured pallet and fork motion from two stationary Gazebo lift cycles."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import body, corners, extent, world
from scripts.recorded_source import source_matches
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = ROOT/'gazebo_bridge/lift_cycle_criteria.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit_trial(directory, step, criteria, *, freeze_return=False):
    mission = json.loads((directory/'mission.json').read_bytes())
    require(mission['schema'] == 'loadwise-fork-lift-cycle/1' and mission['mode'] == 'HOST REFERENCE'
            and mission['step_s'] == step and mission['sample_step_s'] == .02, 'Wrong producer or sample clock')
    require(set(mission['artifact_sha256']) == {'world.sdf','trace.csv','poses.json.gz'}, 'Incomplete source artifacts')
    for name, expected in mission['artifact_sha256'].items():
        require(hashlib.sha256((directory/name).read_bytes()).hexdigest() == expected, 'Artifact differs: '+name)
    for name, expected in mission['source_sha256_lf'].items():
        require(source_matches(ROOT/name,expected), 'Source differs: '+name)
    sdf = ET.parse(directory/'world.sdf')
    rover, pallet = [sdf.find(f".//model[@name='{name}']") for name in ('rover','pallet')]
    require(all(m.findtext('static') != 'true' for m in (rover,pallet)) and not pallet.findall('joint')
            and not sdf.findall('.//world/joint') and not rover.findall(".//joint[child='world']")
            and not rover.findall(".//joint[parent='world']"), 'Fixture must be free')
    require(float(sdf.findtext('.//physics/max_step_size')) == step
            and rover.find("joint[@name='lift']").get('type') == 'prismatic'
            and float(rover.findtext("joint[@name='lift']/axis/limit/effort")) == criteria['max_effort_n'],
            'Wrong joint or integrator')
    total_mass = sum(float(x.text) for model in (rover,pallet) for x in model.findall('link/inertial/mass'))
    require(math.isclose(total_mass, 89.) and float(pallet.findtext('link/inertial/mass')) == 33.,
            'Unexpected mass')
    fork_boxes = {c.get('name'):corners(c) for c in rover.findall("link[@name='fork']/collision")}
    boxes = {c.get('name'):corners(c) for c in pallet.findall("link[@name='load']/collision")}
    runners = [vertices for name,vertices in boxes.items() if name.startswith('runner_')]
    require(len(runners) == 3, 'Missing pallet supports')
    cargo_center = tuple(mean(coords) for coords in zip(*boxes['cargo']))
    deck_x, deck_under = extent(boxes['pallet_deck'],0), extent(boxes['pallet_deck'],2)[0]
    with (directory/'trace.csv').open() as fp:
        rows = list(csv.DictReader(fp))
    with gzip.open(directory/'poses.json.gz','rt') as fp:
        poses = json.load(fp)
    require(poses['run_id'] == mission['run_id'] and poses['frame'] == 'world' and poses['units'] == 'm'
            and len(rows) == mission['samples'] == len(poses['frames']) == 700, 'Mismatched observations')
    order = poses['link_order']
    require(set(order) == {'base','fork','load','wheel_fl','wheel_fr','wheel_rl','wheel_rr'} and len(order)==7,
            'Missing observed forklift link')
    windows = {key:[] for key in criteria['steady_windows_s']}
    a = poses['frames'][0]['poses'][order.index('base')]
    drift = effort = mast_speed = joint_pose_error = 0.
    crossing_speeds = {'raise_high':[], 'lower_low':[]}
    for i, (row,frame) in enumerate(zip(rows,poses['frames'])):
        t = float(row['time_s'])
        require(i == int(row['tick']) == frame['tick'] and math.isclose(t,(i+1)*.02,abs_tol=1e-10)
                and t == frame['time_s'], 'Timeline mismatch')
        require(len(frame['poses']) == len(order) and all(len(p)==7 and all(map(math.isfinite,p))
                and abs(sum(v*v for v in p[3:])-1)<1e-7 for p in frame['poses']), 'Invalid physical pose')
        base, fork, load = [frame['poses'][order.index(s)] for s in ('base','fork','load')]
        if freeze_return and i == 539:
            load = poses['frames'][339]['poses'][order.index('load')]
        q_pose = body(base, [fork[:3]])[0][2]
        bottom = min(v[2] for vertices in runners for v in world(load, vertices))
        require(abs(bottom-float(row['pallet_bottom_m']))<1e-9, 'Runner pose and observed clearance differ')
        # DART's articulated joint coordinate and the world transform include finite
        # constraint-solver residuals. Check against the declared 2 mm geometry tolerance.
        joint_pose_error=max(joint_pose_error,abs(q_pose-float(row['fork_q_m'])))
        require(joint_pose_error<criteria['max_fork_to_deck_gap_m'], 'Prismatic joint and carriage pose differ')
        dq, force = float(row['fork_dq_mps']), float(row['applied_force_previous_step_n'])
        drift = max(drift,math.dist(a[:2],base[:2]))
        effort = max(effort,abs(force))
        mast_speed = max(mast_speed,abs(dq))
        if row['phase'] in crossing_speeds:
            crossing_speeds[row['phase']].append(dq)
        for name, (start,end) in criteria['steady_windows_s'].items():
            # The upper boundary starts the next command interval.
            if not start <= t < end:
                continue
            require(abs(q_pose-criteria['target_carriage_m'][name])<=criteria['max_carriage_error_m']
                    and abs(dq)<=criteria['max_steady_carriage_speed_mps'], 'Unsettled hold '+name)
            gaps = []
            for tine, outer in (('tine_left','runner_left'),('tine_right','runner_right')):
                v = body(load,world(fork,fork_boxes[tine]))
                xmin,xmax = extent(v,0)
                ymin,ymax = extent(v,1)
                inner,side = extent(boxes['runner_center'],1),extent(boxes[outer],1)
                clearance = min(ymin-inner[1],side[0]-ymax) if tine=='tine_left' else min(ymin-side[1],inner[0]-ymax)
                require(min(xmax,deck_x[1])-max(xmin,deck_x[0])>criteria['min_tine_overlap_m']
                        and clearance>criteria['min_tine_to_runner_side_gap_m'], 'Tine misses pallet channel')
                gaps.append(deck_under-extent(v,2)[1])
            if name=='floor':
                require(abs(bottom)<=criteria['max_floor_height_error_m'] and min(gaps)>.01, 'Pallet not released')
            else:
                require(max(map(abs,gaps))<=criteria['max_fork_to_deck_gap_m'] and bottom>.10,
                        'Free load lacks both fork supports')
            box_z = world(load, [cargo_center])[0][2]
            windows[name].append((q_pose,bottom,box_z,force))
    require(drift <=criteria['max_base_planar_drift_m'] and effort<=criteria['max_effort_n']
            and mast_speed<=float(rover.findtext("joint[@name='lift']/axis/limit/velocity"))+.001,
            'Base drift or actuator range')
    require(mean(crossing_speeds['raise_high'])>.10 and mean(crossing_speeds['lower_low'])<-.10,
            'Opposite mast velocities missing')
    summary = {}
    for name,samples in windows.items():
        require(len(samples) == 20, 'Incomplete steady interval')
        summary[name] = dict(samples=len(samples), **dict(zip(
            ('carriage_m','runner_clearance_m','carton_center_z_m','mast_effort_n'),
            (mean(column) for column in zip(*samples)))))
    for metric in ('carriage_m','runner_clearance_m','carton_center_z_m'):
        require(abs(summary['high'][metric]-summary['low'][metric]-criteria['expected_low_high_separation_m'])
                <=criteria['max_separation_error_m'], 'Measured lift difference '+metric)
        require(abs(summary['low'][metric]-summary['returned_low'][metric])<=criteria['max_return_difference_m'],
                'Measured lower difference '+metric)
    return dict(run_id=mission['run_id'],step_s=step,samples=len(rows),gross_mass_kg=total_mass,
                supported_load_kg=33.,max_base_planar_drift_m=drift,max_abs_mast_speed_mps=mast_speed,
                max_abs_effort_n=effort, max_joint_coordinate_vs_pose_m=joint_pose_error, holds=summary,
                control='HOST REFERENCE: stationary Gazebo mast servo and no requested wheel traction')


def verify(root, negative):
    criteria = json.loads(CRITERIA.read_bytes())
    trials = [audit_trial(root/name,step,criteria) for name,step in [('2ms',.002),('1ms',.001)]]
    delta=max(abs(trials[0]['holds'][label][metric]-trials[1]['holds'][label][metric])
              for label in criteria['steady_windows_s'] for metric in ('carriage_m','runner_clearance_m','carton_center_z_m'))
    require(delta<=criteria['max_timestep_steady_disagreement_m'], 'Timestep disagreement')
    if negative:
        try:
            audit_trial(root/'2ms',.002,criteria,freeze_return=True)
        except ValueError as exc:
            if str(exc) != 'Runner pose and observed clearance differ':
                raise
        else:
            raise ValueError('Frozen high pallet accepted during return')
    return dict(schema='loadwise-fork-lift-cycle-audit/1',criteria_sha256_lf=source_sha256(CRITERIA),
                max_timestep_steady_disagreement_m=delta,trials=trials,passed=True)


def matches(actual, archived):
    """Allow numeric roundoff across CPython versions and libm implementations."""
    if isinstance(actual, float):
        return type(archived) is float and math.isclose(actual, archived, rel_tol=1e-12, abs_tol=1e-12)
    if isinstance(actual, dict):
        return isinstance(archived, dict) and actual.keys()==archived.keys() and all(
            matches(value,archived[key]) for key,value in actual.items())
    if isinstance(actual, list):
        return isinstance(archived, list) and len(actual)==len(archived) and all(
            matches(a,b) for a,b in zip(actual,archived))
    return type(actual) is type(archived) and actual==archived


if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--root',type=Path,default=ROOT/'results/lift-cycle')
    arg.add_argument('--write',action='store_true',help='Create a new audit.json in the run directory')
    arg.add_argument('--negative',action='store_true')
    args=arg.parse_args()
    receipt=verify(args.root,args.negative)
    path=args.root/'audit.json'
    if args.write:
        with path.open('x',encoding='utf-8',newline='\n') as fp:
            fp.write(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    else:
        require(matches(receipt,json.loads(path.read_bytes())),'Published lift-cycle audit differs')
    print('Verified low/high/returned-low/setdown in 1,400 Gazebo samples at two physics timesteps.'
          + (' Rejected a falsely frozen high load.' if args.negative else ''))
