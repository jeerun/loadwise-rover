"""Independently audit world-space contact geometry and replay chronology for the fork trials."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/'results'/'forklift_trials'
RUNS = ['trial01-low-2ms','trial02-high-2ms','trial03-low-1ms','trial04-high-1ms','trial05-lift-disabled',
        '../forklift/qnx-low','../forklift/qnx-high']


def read_json(path):
    return json.loads(path.read_bytes())


def corners(collision):
    x,y,z,r,p,w = map(float, collision.findtext('pose').split())
    assert (r,p,w) == (0,0,0), 'Local box requires rotation'
    sx,sy,sz = map(float, collision.findtext('geometry/box/size').split())
    return [(x+i*sx/2,y+j*sy/2,z+k*sz/2) for i,j,k in itertools.product((-1,1),repeat=3)]


def rotate(q, v):
    # q * (v,0) * q^-1. This independently enumerates every corner and rotates
    # it, rather than using the support-point formula from the trial recorder.
    x,y,z,w = q
    vx,vy,vz = v
    tx,ty,tz = 2*(y*vz-z*vy),2*(z*vx-x*vz),2*(x*vy-y*vx)
    return vx+w*tx+y*tz-z*ty, vy+w*ty+z*tx-x*tz, vz+w*tz+x*ty-y*tx


def world(pose, pts):
    return [tuple(a+b for a,b in zip(pose, rotate(pose[3:], p))) for p in pts]


def body(pose, pts):
    q = [-v for v in pose[3:6]]+[pose[6]]
    return [rotate(q, [p[k]-pose[k] for k in range(3)]) for p in pts]


def extent(pts, axis):
    vals = [p[axis] for p in pts]
    return min(vals), max(vals)


def geometry_audit(directory):
    m = read_json(directory/'mission.json')
    native = directory/'native-session/native.json'
    artifact_hashes = {name:hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in m['artifact_sha256']}
    if artifact_hashes != m['artifact_sha256']:
        # Git checks out historical XML/CSV and text with platform line endings.
        # Capture exact bytes of the live study; a changed artifact is a failure.
        raise ValueError('File hash mismatch '+str(directory))
    if native.exists():
        receipt = read_json(native)
        assert receipt['status'] == 'passed' and receipt['run_id'] == m['run_id']
        assert receipt['guest_identity']['system'] == 'QNX'
        assert all(receipt['physical_artifact_sha256'][k] == h for k,h in artifact_hashes.items())
        assert receipt['physical_artifact_sha256']['mission.json'] == hashlib.sha256((directory/'mission.json').read_bytes()).hexdigest()
        exchanges = native.parent/'interactions.jsonl.gz'
        assert receipt['interactions_sha256'] == hashlib.sha256(exchanges.read_bytes()).hexdigest()
        with gzip.open(directory/'commands.json.gz','rt') as f:
            commands = json.load(f)['records']
        with gzip.open(exchanges,'rt') as f:
            guest = [json.loads(line) for line in f]
        assert len(commands) == len(guest) == receipt['response_count'] == 2*m['samples']
        for i,(command,exchange) in enumerate(zip(commands,guest)):
            assert command['tick']==i//2 and exchange['index']==i
            assert command['request'].split()[0] == ('LWSTEER1' if i%2 else 'LWROUTE1')
            assert all(command[k]==exchange[k] for k in ('request','reply'))
    tree = ET.parse(directory/'world.sdf')
    rover = tree.find(".//model[@name='rover']")
    load_model = tree.find(".//model[@name='pallet']")
    assert load_model is not None and load_model.find('joint') is None and load_model.findtext('static') != 'true'
    assert rover.find("joint[@name='lift']").get('type') == 'prismatic'
    def boxes(link):
        return {c.get('name'):corners(c) for c in link.findall('collision')}
    fork = boxes(rover.find("link[@name='fork']"))
    pallet = boxes(load_model.find("link[@name='load']"))
    runners = {k:v for k,v in pallet.items() if k.startswith('runner')}
    deck_x = extent(pallet['pallet_deck'],0)
    deck_under = extent(pallet['pallet_deck'],2)[0]
    with gzip.open(directory/'poses.json.gz','rt') as fp:
        journal = json.load(fp)
    with (directory/'trace.csv').open() as fp:
        trace = list(csv.DictReader(fp))
    indices = {name:journal['link_order'].index(name) for name in ['base','fork','load']}
    assert len(trace) == len(journal['frames']) == m['samples']
    phases = {}
    contact_gap, clearance, depth, channel_side, lifts = [],[],[],[],[]
    source_difference, initial_separation = 0., None
    cutout_origins = []
    final = trace[-1]
    for sample, frame in zip(trace,journal['frames']):
        t = float(sample['time_s'])
        assert abs(frame['time_s']-t)<1e-10 and int(sample['tick'])==frame['tick']
        phase = sample['phase']
        interval = phases.setdefault(phase,[t,t]); interval[1] = t
        base,carriage,load = (frame['poses'][indices[k]] for k in ('base','fork','load'))
        lowest = min(min(p[2] for p in world(load,vtx)) for vtx in runners.values())
        source_difference = max(source_difference,abs(lowest-float(sample['pallet_bottom_m'])))
        tines = {k:body(load,world(carriage,fork[k])) for k in ['tine_left','tine_right']}
        if initial_separation is None:
            initial_separation = deck_x[0]-max(p[0] for pts in tines.values() for p in pts)
        if phase == 'lift':
            lifts.append((base[0],base[1],float(sample['speed_mps'])))
        if phase == 'carry':
            clearance.append(lowest)
            for name, pts in tines.items():
                xmin,xmax = extent(pts,0)
                ymin,ymax = extent(pts,1)
                depth.append(min(xmax,deck_x[1])-max(xmin,deck_x[0]))
                center_y = extent(runners['runner_center'],1)
                if name == 'tine_left':
                    channel_side.append(min(ymin-center_y[1],extent(runners['runner_left'],1)[0]-ymax))
                else:
                    channel_side.append(min(ymin-extent(runners['runner_right'],1)[1],center_y[0]-ymax))
                contact_gap.append(deck_under-extent(pts,2)[1])
        if m['lift_disabled']:
            cutout_origins.append(lowest)
    if source_difference >= 1e-10:
        raise ValueError('World-space runner height differs from recorded clearance')
    assert initial_separation > .10 and len(lifts)>0
    lift_drift = max(math.dist(xy[:2],lifts[0][:2]) for xy in lifts)
    assert lift_drift < .02 and max(xy[2] for xy in lifts) <= .025
    result = dict(run_id=m['run_id'], folder=directory.relative_to(ROOT).as_posix(), producer=m['producer'],
                  height=m['profile'], step_s=m['step_s'], outcome=m['outcome'],
                  phase_sample_intervals_s=phases, initial_tine_tip_to_pallet_m=initial_separation,
                  independent_corner_vs_source_max_error_m=source_difference,
                  max_lift_drift_m=lift_drift,max_lift_base_speed_mps=max(xy[2] for xy in lifts),
                  terminal_time_s=float(final['time_s']))
    if m['lift_disabled']:
        assert m['outcome']=='pickup_unconfirmed' and 'carry' not in phases and max(cutout_origins)<.003
        result['max_runner_height_m'] = max(cutout_origins)
        return result
    assert m['outcome']=='docked' and m['passed'] and all(m['checks'].values())
    assert min(depth)>.40 and min(channel_side)>.02 and max(abs(g) for g in contact_gap)<.002
    assert min(clearance)>m['target_q_m']-.045
    assert abs(float(final['yaw_deg'])-90)<8 and float(final['speed_mps'])<=.03
    assert min(float(r['force_n']) for r in trace if r['phase']=='carry') < -1
    result.update(min_true_runner_clearance_m=min(clearance), max_true_runner_clearance_m=max(clearance),
                  smallest_tine_deck_overlap_m=min(depth), smallest_tine_to_runner_side_gap_m=min(channel_side),
                  tine_top_to_deck_underside_range_m=[min(contact_gap),max(contact_gap)],
                  min_carry_effort_n=min(float(r['force_n']) for r in trace if r['phase']=='carry'),
                  stop_speed_mps=float(final['speed_mps']), terminal_heading_deg=float(final['yaw_deg']))
    return result


def reject_rebound_geometry():
    # A wrong runner in an otherwise authentic set of transforms must also fail
    # when a modified manifest contains internally consistent file hashes.
    with tempfile.TemporaryDirectory(prefix='loadwise-fork-audit-') as tmp:
        altered = Path(tmp)/'modified'
        shutil.copytree(DIR/RUNS[0],altered)
        xml = altered/'world.sdf'
        tree = ET.parse(xml)
        position = tree.find(".//model[@name='pallet']/link/collision[@name='runner_center']/pose")
        coordinates = position.text.split()
        coordinates[2] = str(float(coordinates[2])-.025)
        position.text = ' '.join(coordinates)
        tree.write(xml,encoding='utf-8')
        manifest = read_json(altered/'mission.json')
        manifest['artifact_sha256']['world.sdf'] = hashlib.sha256(xml.read_bytes()).hexdigest()
        (altered/'mission.json').write_text(json.dumps(manifest))
        try:
            geometry_audit(altered)
        except ValueError as exc:
            if str(exc) == 'World-space runner height differs from recorded clearance':
                return True
            raise
        raise RuntimeError('A 25 mm change in runner geometry escaped detection')


def check_weighing():
    jig = DIR/'load-jig'
    report = read_json(jig/'report.json')
    assert report['passed'] and len(report['results']) == 2
    for row in report['results']:
        forces = []
        for name in ('aligned', 'missed'):
            side = row[name]
            folder = jig/f"{name}-{round(row['step_s']*1000)}ms"
            assert hashlib.sha256((folder/'trace.csv').read_bytes()).hexdigest() == side['trace_sha256']
            with (folder/'trace.csv').open() as f:
                quiet = [r for r in csv.DictReader(f) if 9 <= float(r['time_s']) <= 10]
            assert len(quiet) == 51
            assert max(abs(float(r['fork_dq_mps'])) for r in quiet) < .002
            clearances = [float(r['lowest_runner_m']) for r in quiet]
            assert min(clearances) > .10 if name=='aligned' else max(clearances) < .003
            forces.append(sum(float(r['applied_force_previous_step_n']) for r in quiet)/len(quiet))
        load = (forces[0] - forces[1])/9.80665
        assert abs(load-33) < .02*33 and math.isclose(load,row['indicated_load_kg'],abs_tol=1e-9)
    return True


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run the audit with Python assertions enabled')
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--out',type=Path,help='Write a new receipt; refuse to replace an existing file')
    modes.add_argument('--check',action='store_true',help='Compare with the retained receipt without writing to the checkout')
    args=parser.parse_args()
    results=[geometry_audit((DIR/name).resolve()) for name in RUNS]
    receipt=dict(schema='loadwise-forklift-independent-audit/1',
                 method='Independent enumeration of eight rotated box corners from SDF release geometry at 50 Hz. Gap uses the highest tine vertex in pallet coordinates.',
                 runs=results, verified=True)
    assert check_weighing() and reject_rebound_geometry()
    if args.check:
        assert receipt == read_json(DIR/'audit.json'), 'Recomputed geometry audit differs from retained receipt'
    else:
        with args.out.open('x',encoding='utf-8',newline='\n') as f:
            f.write(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print('Verified',len(results),'trials, all runner corner trajectories, four force journals and rejection of altered geometry.')
