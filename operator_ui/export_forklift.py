"""Export the free-pallet experiments as a standalone, receipt-backed 3D replay."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT/'operator_ui/static'
sys.path[:0] = [str(ROOT), str(ROOT/'sim')]
from operator_ui.target_records import proof_files, sha256, suite_facts
from scripts.provenance import source_sha256
from sim.forklift_world import PICKUP_X
from sim.run_route import END, RADIUS, TURN_END, TURN_START

FIELDS = ('phase', 's_m', 'speed_mps', 'fork_q_m', 'pallet_bottom_m', 'target_mps', 'reason', 'steer_reason')
ARTIFACTS = ('trace.csv', 'world.sdf', 'poses.json.gz', 'commands.json.gz')


def check(value, message):
    if not value:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_bytes())


def shape_list(world_file, order):
    world = ET.parse(world_file).find('world')
    rover = world.find("model[@name='rover']")
    pallet = world.find("model[@name='pallet']")
    mast = rover.find("joint[@name='mast_mount']")
    check(mast.get('type') == 'fixed' and mast.findtext('parent') == 'base' and mast.findtext('child') == 'mast_assembly',
          'Expected a rigid base-mounted mast')
    check(pallet.findtext('static', 'false') == 'false' and len(pallet.findall('link')) == 1 and not pallet.findall('joint'),
          'Expected a free, single-link pallet and cargo body')
    shapes = []
    for model in (rover, pallet):
        for link in model.findall('link'):
            link_name = link.attrib['name']
            if link_name == 'mast_assembly':
                check(all(float(x) == 0 for x in link.findtext('pose', '0 0 0 0 0 0').split()), 'Unexpected mast transform')
                link_name = 'base'
            for visual in link.findall('visual'):
                check(link_name in order, f'No measured frame for {link_name}')
                geom = visual.find('geometry')[0]
                shape = dict(link=link_name, name=visual.attrib['name'], shape=geom.tag,
                             pose=[float(x) for x in visual.findtext('pose', '0 0 0 0 0 0').split()],
                             color=[float(x) for x in visual.findtext('material/diffuse').split()[:3]])
                if geom.tag == 'box':
                    shape['size'] = [float(x) for x in geom.findtext('size').split()]
                elif geom.tag == 'sphere':
                    shape['radius'] = float(geom.findtext('radius'))
                else:
                    raise ValueError(f'Unsupported SDF primitive {geom.tag}')
                shapes.append(shape)
    return shapes


def native_label(folder, mission, hashes):
    if mission['producer'] == 'host-cpp-lockstep':
        return 'Host C++ lockstep', None
    check(mission['producer'] == 'qnx-lockstep', 'Unknown fork drive controller')
    receipt_path = folder/'native-session/native.json'
    receipt = read_json(receipt_path)
    audit = receipt['command_audit']
    check(receipt['schema'] == 'loadwise-forklift-native/1' and receipt['status'] == 'passed' and receipt['ssh_remote_exit'] == 0
          and receipt['run_id'] == mission['run_id'] and receipt['height'] == mission['profile'] and
          hashes == receipt['physical_artifact_sha256'] and audit['matched_all'] and
          sha256(folder/'native-session/interactions.jsonl.gz') == receipt['interactions_sha256'] and
          mission['commands'] == receipt['response_count'] == audit['exact_matched_requests_and_replies'] == 2*mission['samples'],
          'QNX receipt or command stream differs from this physical run')
    for path, digest, proof in proof_files(ROOT/'results'):
        if digest == receipt['proof_sha256']:
            facts = suite_facts(proof, 'route_governor')
            check(facts and proof['run_id'] == receipt['proof_run_id'] and facts['revision'] == receipt['build_revision'] and
                  facts['binary_sha256'] == receipt['route_governor_sha256'] == mission['controller_sha256'] and
                  receipt['guest_identity'] == proof['guest_identity'], 'Drive binary and native suite differ')
            evidence = dict(receipt_sha256=sha256(receipt_path), proof_path=path.relative_to(ROOT).as_posix(),
                            proof_sha256=digest, binary_sha256=facts['binary_sha256'], build_revision=facts['revision'],
                            guest_identity=receipt['guest_identity'], interactions_sha256=receipt['interactions_sha256'],
                            matched_replies=audit['exact_matched_requests_and_replies'])
            return 'QNX ' + facts['release'] + ' lockstep', evidence
    raise ValueError('Matching native suite is unavailable')


def trial(folder, height):
    folder = folder.resolve()
    mission = read_json(folder/'mission.json')
    hashes = {name: sha256(folder/name) for name in ARTIFACTS}
    check(mission['schema'] == 'loadwise-free-pallet-trial/1' and mission['profile'] == height and not mission['lift_disabled'] and
          mission['artifact_sha256'] == hashes and mission['outcome'] == 'docked' and mission['passed'] and all(mission['checks'].values()),
          'Expected a completed, verified pickup and carry trial')
    hashes['mission.json'] = sha256(folder/'mission.json')
    producer, evidence = native_label(folder, mission, hashes)
    for source in ('sim/forklift_world.py', 'sim/run_route.py'):
        check(source_sha256(ROOT/source) == mission['source_sha256_lf'][source], 'Route definitions changed since recording')
    route = dict(turn_start_m=PICKUP_X + TURN_START, radius_m=RADIUS, turn_end_m=PICKUP_X + TURN_END, end_m=PICKUP_X + END)
    with gzip.open(folder/'poses.json.gz', 'rt', encoding='utf-8') as stream:
        poses = json.load(stream)
    with (folder/'trace.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    check(poses['schema'] == 'loadwise-free-pallet-world-poses/1' and poses['run_id'] == mission['run_id'] and
          poses['frame'] == 'world' and poses['units'] == 'm' and poses['pose_components'] == ['x','y','z','qx','qy','qz','qw'] and
          mission['samples'] == len(poses['frames']) == len(rows), 'The trial and pose journal differ')
    base = poses['link_order'].index('base')
    for n, (frame, row) in enumerate(zip(poses['frames'], rows)):
        check(n == frame['tick'] == int(row['tick']) and frame['time_s'] == float(row['time_s']) and
              len(frame['poses']) == len(poses['link_order']) and frame['poses'][base][:2] == [float(row['x_m']), float(row['y_m'])] and
              all(len(p) == 7 and all(math.isfinite(x) for x in p) and abs(sum(x*x for x in p[3:]) - 1) < 1e-7 for p in frame['poses']),
              f'Pose or trace at tick {n} differs from the observation')
    samples = [[row[k] if k in ('phase', 'reason', 'steer_reason') else float(row[k]) for k in FIELDS] for row in rows]
    events = {r['phase']: r['time_s'] for r in mission['transitions']}
    events['turn'] = next(float(r['time_s']) for r in rows if r['phase'] == 'carry' and float(r['s_m']) >= TURN_START)
    events['dock'] = mission['terminal']['time_s']
    return dict(mission=mission, poses=poses, shapes=shape_list(folder/'world.sdf', poses['link_order']), route=route, loaded_turn_start_m=TURN_START,
                events=events, producer=producer, native=evidence, hashes=hashes, source_dir=folder.relative_to(ROOT).as_posix(),
                columns=FIELDS, samples=samples)


def build(low, high, out):
    trials = {height: trial(folder, height) for height, folder in (('low', low), ('high', high))}
    check(trials['low']['hashes']['world.sdf'] == trials['high']['hashes']['world.sdf'] and
          trials['low']['mission']['run_id'] != trials['high']['mission']['run_id'], 'Trials must be independent runs of the same plant')
    payload = gzip.compress(json.dumps(trials, separators=(',', ':'), allow_nan=False).encode(), compresslevel=9, mtime=0)
    html = (STATIC/'forklift.html').read_text(encoding='utf-8')
    renderer = (STATIC/'robot_scene.js').read_text(encoding='utf-8').replace('export class RobotScene', 'class RobotScene')
    js = (STATIC/'forklift.js').read_text(encoding='utf-8')
    for key, content in {'FORK_STYLE': (STATIC/'forklift.css').read_text(encoding='utf-8'), 'FORK_DATA': base64.b64encode(payload).decode(),
                         'FORK_RENDERER': renderer, 'FORK_CONTROLS': js}.items():
        token = '{{' + key + '}}'
        check(html.count(token) == 1, 'Missing unique HTML insertion point ' + key)
        html = html.replace(token, content)
    output = html.encode('utf-8')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(output)
    print(f'{out.name}: {len(output)} bytes, SHA-256 {hashlib.sha256(output).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--low', type=Path, default=ROOT/'results/forklift/qnx-low')
    parser.add_argument('--high', type=Path, default=ROOT/'results/forklift/qnx-high')
    parser.add_argument('--out', type=Path, default=ROOT/'submission/Forklift-Replay.html')
    args = parser.parse_args()
    build(args.low, args.high, args.out)
