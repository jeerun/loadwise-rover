"""Compile the three matched native rack trials per profile into an offline replay."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.robot_records import visual_shapes
from operator_ui.target_records import inside, route_proof, sha256
from scripts.provenance import source_sha256

PROFILES = ('low_centered', 'raised_centered', 'raised_offset')
POLICIES = ('conservative', 'adaptive')
COLUMNS = ('time_s', 'x_m', 'y_m', 's_m', 'speed_mps', 'target_mps', 'curvature_1pm', 'reason',
           'steer_reason', 'margin_m', 'roll_deg', 'pitch_deg', 'max_wheel_gap_m', 'command_seq')
PLAN_KEYS = ('block', 'order', 'scenario', 'profile', 'policy', 'directory')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_bytes())


def read_packets(path, mission):
    """Read the recorded wire clock and source IDs without relating clocks by subtraction."""
    commands = {}
    states = {}
    with gzip.open(path, 'rt', encoding='ascii', newline='') as stream:
        for row in csv.DictReader(stream):
            parts = row['datagram_ascii'].split()
            require(parts[0] == 'LW2' and parts[2] == mission['run_id'], 'Packet belongs to another mission')
            if row['direction'] == 'tx' and parts[1] == 'S':
                require(parts[12] == mission['profile'], 'Transmitted state has a different profile')
                states[int(parts[3])] = parts
            if row['direction'] == 'rx' and parts[1] == 'C':
                require(parts[16] == mission['policy'], 'Received command has a different policy')
                seq = int(parts[3])
                require(seq not in commands or commands[seq] == parts, 'Conflicting command sequence')
                commands[seq] = parts
    return states, commands


def read_samples(folder, mission):
    states, commands = read_packets(folder/'packets.csv.gz', mission)
    with (folder/'trace.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    samples = []
    for index, row in enumerate(rows):
        require(int(row['tick']) == index + 1 and math.isclose(float(row['time_s']), index * mission['control_period_s']),
                'Trace sampling clock changed')
        seq = int(row['command_seq'])
        if row['reason'] in ('HOST_EXPIRED', 'HOST_REARM'):
            require(float(row['target_mps']) == float(row['curvature_1pm']) == 0 and row['steer_reason'] == 'STOP',
                    'Host fallback must request a stop')
        else:
            packet = commands.get(seq)
            state = states.get(int(row['source_seq']))
            require(packet and state and packet[4:6] == state[3:5] and row['governor_elapsed_ms'] == packet[6]
                    and float(row['target_mps']) == min(float(packet[8]), float(state[16])) and row['reason'] == packet[9]
                    and float(row['curvature_1pm']) == float(packet[11]) and row['steer_reason'] == packet[15],
                    f"Applied decision at tick {index + 1} differs from the received QNX packet")
        values = dict(row, command_seq=seq)
        sample = [values[k] if k in ('reason', 'steer_reason', 'command_seq') else float(values[k]) for k in COLUMNS]
        require(all(math.isfinite(v) for v in sample if isinstance(v, float)), 'Nonfinite measurement')
        samples.append(sample)

    last = rows[-1]
    terminal = mission['terminal']
    for name in COLUMNS:
        value = last[name] if name in ('reason', 'steer_reason') else float(last[name])
        require(terminal[name] == value, 'Trace terminal values differ from the mission receipt')
    crossed = float(last['clearance_m']) <= 0
    tipped = max(abs(float(last[k])) for k in ('roll_deg', 'pitch_deg')) >= 60
    docked = (0 < float(last['clearance_m']) <= .25 and float(last['cross_track_m']) <= .25
              and float(last['speed_mps']) <= .03)
    require((docked, crossed, tipped) == tuple(terminal[k] for k in ('complete', 'line_crossing', 'rollover')),
            'Terminal classification differs from physical observations')
    outcome = 'rollover' if tipped else 'line crossing' if crossed else 'docked' if docked else 'incomplete'
    # The route planner put starting clearance, distance to turn and turn curvature into the first LW2 state.
    first = states[min(states)]
    first_s = float(rows[int(first[4]) - 1]['s_m'])
    start = first_s + float(first[18])
    radius = 1 / float(first[19])
    route = dict(turn_start_m=start, radius_m=radius, turn_end_m=start + radius * math.pi / 2,
                 end_m=first_s + float(first[15]))
    return samples, outcome, route


def read_run(results, folder, entry, reported, proof, chassis):
    mission = read_json(folder/'mission.json')
    facts = route_proof(results, folder, mission)
    require(facts and facts['receipt_sha256'] == proof['sha256'] and facts['binary_sha256'] == proof['producer_sha256']
            and facts['release'] == proof['identity']['release'], 'Missing or mismatched native receipt')
    require(all(entry[k] == mission[k] for k in ('profile', 'policy', 'scenario')) and reported['verified'] is True
            and mission['step_s'] == .002 and mission['control_period_s'] == .02 and all(mission['torque_checks'].values()),
            'Trial does not satisfy the campaign plan')
    native = read_json(folder/'native.json')
    hashes = {'native.json': sha256(folder/'native.json'), 'trace.csv': native['trace_sha256'],
              'mission.json': native['mission_sha256'], 'world.sdf': native['world_sha256'],
              'packets.csv.gz': native['wire_sha256']}
    require(hashes['native.json'] == reported['receipt_sha256'] and reported['run_id'] == mission['run_id'],
            'Comparison selects a different run ID or receipt')
    samples, outcome, route = read_samples(folder, mission)
    require(reported['outcome'] == outcome and reported['terminal_sim_s'] == mission['terminal']['time_s'],
            'Comparison and raw mission disagree')
    run = dict(run_id=mission['run_id'], policy=entry['policy'], outcome=outcome, terminal_sim_s=mission['terminal']['time_s'],
               peak_speed_mps=mission['peak_speed_mps'], min_margin_m=mission['min_margin_m'], max_roll_deg=mission['max_roll_deg'],
               clearance_m=mission['terminal']['clearance_m'], infeasible_samples=mission['reasons'].get('INFEASIBLE', 0),
               steer_infeasible_samples=mission['steering_reasons'].get('STEER_REQUEST_INFEASIBLE', 0),
               source_dir='results/' + folder.relative_to(results).as_posix(), host_revision=mission['reference_commit'],
               hashes=hashes, samples=samples)
    shapes = visual_shapes(folder/'world.sdf')
    cargo, = (shape for shape in shapes if shape['name'] == 'cargo')
    deck, = (shape for shape in shapes if shape['name'] == 'deck')
    tires = [s for s in shapes if s['name'] == 'tire']
    require(deck['size'] == chassis['base_dimensions_m'] and deck['pose'][:3] == chassis['base_center_m'] and
            len(tires) == 4 and all(tire['radius'] == chassis['wheel_radius_m'] for tire in tires),
            'Chassis geometry differs from its SDF')
    geometry = dict(mission['profile_parameters'], payload_center_m=cargo['pose'][:3], payload_dimensions_m=cargo['size'])
    return run, geometry, route, mission, facts


def rack_data(results):
    results = Path(results).resolve()
    archive = results/'qnx_curved_replicates'
    plan_path, comparison_path = archive/'plan.json', archive/'comparison.json'
    plan, comparison = read_json(plan_path), read_json(comparison_path)
    require(comparison['schema'] == 'loadwise-native-route-replicates/1' and plan['schema'] == 'loadwise-native-block-plan/1'
            and sha256(plan_path) == comparison['plan_sha256'], 'Comparison and plan digests differ')
    require(len(comparison['outcomes']) == len(plan['order']), 'Incomplete native campaign index')
    spec_path = ROOT/'sim/profiles.json'
    spec = read_json(spec_path)
    chassis = dict(base_dimensions_m=spec['base']['dimensions_m'], base_center_m=spec['base']['center_m'], wheel_radius_m=spec['wheel_radius_m'])
    runs, geometry, worlds = {}, {}, {}
    route = provenance = None
    for entry, reported in zip(plan['order'], comparison['outcomes']):
        require(all(entry[k] == reported[k] for k in PLAN_KEYS), 'Block order or comparison entry differs from the plan')
        if entry['scenario'] != 'mission':
            continue
        block, profile, policy = entry['block'], entry['profile'], entry['policy']
        expected = (f'../qnx_curved/{profile}_{policy}_mission' if block == 1
                    else f'b{block}_{entry["order"]:02}_{profile}_{policy}')
        folder = (archive/entry['directory']).resolve()
        require(entry['directory'] == expected and inside(results, folder/'mission.json'), 'Mispaired block or trial path')
        key = profile, block, policy
        require(key not in runs, 'Duplicate policy in one block')
        run, params, path, mission, native = read_run(results, folder, entry, reported, plan['proof'], chassis)
        runs[key] = run
        require(geometry.setdefault(profile, params) == params and worlds.setdefault(profile, run['hashes']['world.sdf'])
                == run['hashes']['world.sdf'], 'Physical configuration changed between paired runs')
        if route is None:
            route = path
            provenance = dict(plan_sha256=sha256(plan_path), comparison_sha256=sha256(comparison_path),
                              plan_path='results/qnx_curved_replicates/plan.json', comparison_path='results/qnx_curved_replicates/comparison.json',
                              proof_path='results/' + native['receipt'], proof_sha256=native['receipt_sha256'],
                              guest_identity=plan['proof']['identity'], binary_sha256=native['binary_sha256'],
                              build_revision=native['revision'], source_sha256=mission['source_sha256'], clocks=mission['clocks'],
                              physics=mission['physics'], step_s=mission['step_s'], control_period_s=mission['control_period_s'])
        require(all(math.isclose(v, route[k], abs_tol=1e-9) for k, v in path.items()) and
                provenance['source_sha256'] == mission['source_sha256'], 'Route or experiment source differs between runs')

    expected_keys = {(p, b, k) for p in PROFILES for b in (1, 2, 3) for k in POLICIES} | {(p, 1, 'nominal') for p in PROFILES}
    require(set(runs) == expected_keys and len({r['run_id'] for r in runs.values()}) == len(runs), 'Missing or reused trial')
    require(source_sha256(spec_path) == provenance['source_sha256']['sim/profiles.json'], 'Profile specification differs from its mission digest')
    published = {(row['profile'], row['block']): row['adaptive_minus_fixed_s'] for row in comparison['paired_differences']}
    require(len(published) == len(comparison['paired_differences']) == 9, 'Missing or duplicate published pairs')
    profiles = {}
    for profile in PROFILES:
        require(geometry[profile]['payload_center_m'] == spec['profiles'][profile] and
                geometry[profile]['payload_dimensions_m'] == spec['payload']['dimensions_m'], 'Cargo geometry differs from its SDF')
        pairs = []
        for block in (1, 2, 3):
            fixed, adaptive = (runs[profile, block, policy] for policy in POLICIES)
            require(fixed['outcome'] == adaptive['outcome'] == 'docked', 'The two runs do not form a matched docking pair')
            delta = round(adaptive['terminal_sim_s'] - fixed['terminal_sim_s'], 6)
            require(published.get((profile, block)) == delta, 'Published difference does not match both measured drives')
            pairs.append(dict(block=block, delta_s=delta, conservative=fixed, adaptive=adaptive))
        deltas = [pair['delta_s'] for pair in pairs]
        direction = ('adaptive-faster' if max(deltas) < -.02 else 'fixed-faster' if min(deltas) > .02
                     else 'within-sample' if max(map(abs, deltas)) <= .02 else 'mixed')
        profiles[profile] = dict(geometry[profile], pairs=pairs, median_delta_s=statistics.median(deltas),
                                 direction=direction, nominal=runs[profile, 1, 'nominal'])
    return dict(schema='loadwise-rack-decision/1', columns=list(COLUMNS), clock='Gazebo simulation seconds since the end of settling',
                profiles=profiles, route=route, geometry=chassis, provenance=provenance)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=ROOT/'results')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    payload = rack_data(args.results)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, allow_nan=False, separators=(',', ':')) + '\n', encoding='utf-8')
