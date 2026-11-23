"""Audit the aisle experiment against the individual simulated bodies and native replies."""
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
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_forklift import body, corners, extent, world
from gazebo_bridge.crossing_contacts import decode
from operator_ui.target_records import proof_files, suite_facts

DATA = ROOT / "results/crossing"
RESERVE = json.loads((DATA / "search-plan.json").read_bytes())["reserve_m"]


def require(ok, text):
    if not ok:
        raise ValueError(text)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def read_gzip(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def near(a, b, tolerance=1e-8):
    return math.isclose(a, b, rel_tol=1e-11, abs_tol=tolerance)


def rounded(value):
    return None if value is None else round(value, 8)


def colliders(link):
    return {box.get("name"): corners(box) for box in link.findall("collision") if box.find("geometry/box") is not None}


def native_audit(folder, mission, commands):
    receipt_path = folder / "native-session/native.json"
    if mission["producer"] == "host-cpp-lockstep":
        require(not receipt_path.exists(), "Host-labelled run has a native receipt")
        return None
    require(mission["producer"] == "qnx-lockstep", "Unrecognized controller source")
    receipt = read_json(receipt_path)
    raw_path = receipt_path.parent / "interactions.jsonl.gz"
    require(receipt["status"] == "passed" and receipt["run_id"] == mission["run_id"], "Mismatched guest receipt")
    require(receipt["interactions_sha256"] == digest(raw_path), "Independent guest stream digest differs")
    for name, expected in receipt["physical_artifact_sha256"].items():
        require(digest(folder / name) == expected, "Guest receipt refers to different physical bytes: "+name)
    with gzip.open(raw_path, "rt", encoding="ascii") as stream:
        raw = [json.loads(line) for line in stream]
    require(len(commands) == len(raw) == receipt["response_count"], "Guest stream is truncated")
    for i, (guest, cmd) in enumerate(zip(raw, commands)):
        require(guest["index"] == i and all(guest[k] == cmd[k] for k in ("request","reply")),
                f"Independent guest exchange differs at {i}")
    for _, proof_hash, proof in proof_files(ROOT / "results"):
        if proof_hash == receipt["proof_sha256"]:
            facts = suite_facts(proof, "route_governor")
            require(facts and proof["run_id"] == receipt["proof_run_id"] and
                    facts["binary_sha256"] == mission["controller_sha256"] == receipt["route_governor_sha256"] and
                    receipt["guest_identity"] == proof["guest_identity"], "The verified native binary differs")
            return len(raw)
    raise ValueError("No native suite matches this guest receipt")


def command_audit(trace, commands, step_s, delay_s):
    delay_ticks = round(delay_s / step_s)
    require(near(delay_ticks * step_s, delay_s) and len(commands) == len(trace)*2, "Unverifiable actuator cadence")
    first_change = None
    last_detected = None
    for tick, row in enumerate(trace):
        speed, steer = commands[2*tick:2*tick+2]
        sr, vr = speed['request'].split(), speed['reply'].split()
        tr, qr = steer['request'].split(), steer['reply'].split()
        require(speed['tick'] == tick == steer['tick'] and sr[:2] == ['LWROUTE1','adaptive']
                and tr[:2] == ['LWSTEER1','adaptive'], "Decision order is inconsistent")
        require(near(float(sr[2]),float(row['speed_mps'])) and near(float(tr[2]),float(row['speed_mps'])),
                'Guest request does not use current measured speed')
        require(near(float(vr[0]),float(row['issued_target_mps'])) and row['issued_reason'] == vr[3],
                'Issued target or reason differs from the recorded reply')
        require(near(float(qr[0]),float(row['curvature_1pm'])) and row['steer_reason'] == qr[1],
                'Wheel steering does not match the returned curvature')
        applied = tick-delay_ticks
        emitted_tick = int(row['applied_tick'])
        if applied < 0:
            require(emitted_tick < 0 and near(float(row['target_mps']),0), 'Missing host startup hold')
        else:
            delayed = commands[2*applied]['reply'].split()
            require(emitted_tick == applied and near(float(delayed[0]),float(row['target_mps']))
                    and delayed[3] == row['reason'], 'Applied command does not match the delayed reply')
        require(near(float(sr[3]),float(row['nominal_mps'])) and near(float(sr[4]),float(row['stop_distance_input_m'])),
                'The recorded command input differs from nominal or the temporary stopping boundary')
        if last_detected is None and row['occupied'] == 'True':
            last_detected = tick
        if last_detected is not None and first_change is None and vr[3] in ('DOCK','INFEASIBLE') and float(vr[0]) < float(sr[3])-.005:
            first_change = tick
    return {"delay_ticks": delay_ticks, "decision_pairs": len(trace), "first_brake_reply_tick": first_change}


def solver_contacts(folder, mission):
    saved = read_json(folder/'contacts.json')
    raw = folder/'contact-packets.json.gz'
    require(digest(raw)==saved['packets_sha256'] and mission['contacts']==saved, 'Contact archive hash or receipt differs')
    packets=read_gzip(raw)
    rows=[event for encoded in packets for event in decode(base64.b64decode(encoded,validate=True))]
    require(saved['message_count']==len(packets) and saved['contacts']==rows,'Contact journal differs from Gazebo messages')
    pairs={}
    for event in rows:
        names=[]
        for key in ('collision1','collision2'):
            entry=event[key]
            name=saved['entities'].get(str(entry['id'])) or entry['name']
            require(bool(name),'Unresolved collision body in positive contact message')
            names.append(name)
        if 'cross_cart::cart::cart_body' in names and any(n.startswith(('pallet::','rover::')) for n in names):
            require(event['sim_s'] is not None and event['points']>0,'Missing contact time or point')
            pair=' / '.join(sorted(names))
            pairs.setdefault(pair,[]).append(event['sim_s'])
    return dict(received_packets=len(packets),positive_events=len(rows),forklift_cart_contacts={
        pair:dict(events=len(times),first_s=rounded(min(times)),last_s=rounded(max(times))) for pair,times in sorted(pairs.items())})

def inspect(folder):
    mission = read_json(folder / "mission.json")
    for name, expected in mission["artifact_sha256"].items():
        require(digest(folder/name)==expected, "Recorded bytes differ: "+name)
    poses = read_gzip(folder / "poses.json.gz")
    wire = read_gzip(folder / "commands.json.gz")
    with (folder/"trace.csv").open(newline="",encoding="utf-8") as stream:
        trace = list(csv.DictReader(stream))
    require(poses["run_id"] == wire["run_id"] == mission["run_id"], "Run identity differs across artifacts")
    require(len(poses['frames']) == len(trace) == mission['samples'], 'Gazebo replay or telemetry is incomplete')
    native = native_audit(folder, mission, wire["records"])
    audit = command_audit(trace, wire["records"], mission["control_step_s"], mission["drive_command_delay_s"])
    result = audit_geometry(folder, mission, trace, poses, native, audit)
    result['solver']=solver_contacts(folder,mission)
    return result


def audit_geometry(folder, mission, trace, poses, native, command_check):
    tree = ET.parse(folder/'world.sdf')
    rover = tree.find(".//model[@name='rover']")
    pallet = tree.find(".//model[@name='pallet']")
    cart = tree.find(".//model[@name='cross_cart']")
    require(pallet is not None and pallet.find('joint') is None and pallet.findtext('static') != 'true',
            "Pallet must remain a separate dynamic body")
    fork_parts = colliders(rover.find("link[@name='fork']"))
    tines = {k:v for k,v in fork_parts.items() if k.startswith("tine_")}
    cargo = colliders(pallet.find("link[@name='load']"))
    runner_vertices = [vertex for name, pts in cargo.items() if name.startswith('runner_') for vertex in pts]
    deck = cargo['pallet_deck']
    require(len(tines) == 2 and len(runner_vertices) == 24, 'Expected two tines and three runners')
    cargo_vertices = [v for pts in cargo.values() for v in pts]
    cart_parts = colliders(cart.find("link[@name='cart']"))
    require(len(cart_parts)>0, 'Expected a measured cart body')
    cart_vertices = [v for pts in cart_parts.values() for v in pts]
    ix = {name:poses['link_order'].index(name) for name in ('base','fork','load','cart')}
    carries = 0
    first_overlap, closest, missed_margin, previous_t = None, None, None, None
    overlap_ended = False
    min_floor, min_overlap, max_gap_error = math.inf, math.inf, 0.
    min_projected, hold_active, clear_run = math.inf, False, 0
    detector, applied_brake, stop, release, resumed = (None,)*5
    max_lateral_load, max_forward_load_error = 0., 0.
    plan = read_json(DATA/'plan.json')
    for i,(sample,frame) in enumerate(zip(trace,poses['frames'])):
        t = float(sample['time_s'])
        require(i == frame['tick'] == int(sample['tick']) and near(t,frame['time_s']) and
                (previous_t is None or near(t-previous_t,mission['control_step_s'])), 'Physics sampling clock differs')
        previous_t=t
        base, fork, load, obstacle = (frame['poses'][ix[k]] for k in ('base','fork','load','cart'))
        require(all(len(p)==7 and near(sum(q*q for q in p[3:]),1,1e-6) for p in (base,fork,load,obstacle)),
                'Missing or invalid body orientation')
        require(near(obstacle[0], float(sample['cart_x_m'])) and near(obstacle[1],float(sample['cart_y_m'])),
                'Telemetry cart position differs from the recorded moving body')
        require(near(base[0],float(sample['x_m'])) and near(base[1],float(sample['y_m'])),
                'Telemetry rover position differs from the recorded vehicle')
        if sample['phase'] != 'carry':
            continue
        carries += 1
        on_fork = [world(fork,pts) for pts in tines.values()]
        load_world = world(load,cargo_vertices)
        pallet_in_air = min(v[2] for v in world(load,runner_vertices))
        require(near(pallet_in_air,float(sample['pallet_bottom_m'])), 'Measured runner clearance differs from transformed SDF')
        min_floor=min(min_floor,pallet_in_air)
        relative=body(base,[load[:3]])[0]
        max_lateral_load=max(max_lateral_load,abs(relative[1]))
        max_forward_load_error=max(max_forward_load_error,abs(relative[0]-.69))
        deck_lo,deck_hi=extent(deck,0)
        for vertices in on_fork:
            tine_lo,tine_hi=extent(body(load,vertices),0)
            min_overlap=min(min_overlap,min(deck_hi,tine_hi)-max(deck_lo,tine_lo))
        loaded = [v for pts in on_fork for v in pts]+load_world+world(fork,fork_parts['carriage'])
        cart_box=world(obstacle,cart_vertices)
        gap = min(v[0] for v in cart_box)-max(v[0] for v in loaded)
        cart_xmin,cart_xmax=extent(cart_box,0)
        fork_xmin,_=extent(loaded,0)
        ly,hy=extent(loaded,1); lyc,hyc=extent(cart_box,1)
        side=max(lyc-hy,ly-hyc)
        separation=math.hypot(max(0.,gap,fork_xmin-cart_xmax),max(0.,side))
        require(near(gap,float(sample['front_gap_m'])) and near(side,float(sample['lateral_gap_m'])) and
                near(separation,float(sample['gap_m'])), 'Recorded crossing envelope differs from collision corners')
        min_projected=min(min_projected,separation)
        visible = gap <= mission['reveal_gap_m'] and base[0] <= cart_xmin + .25 + 1.
        occupied = visible and abs(obstacle[1]) <= plan['cart']['approach_band_center_abs_y_m']
        require((sample['sensor_visible']=='True')==visible and (sample['occupied']=='True')==occupied,
                'Visibility report differs from the declared range or measured cart band')
        if occupied:
            if detector is None:
                detector=(t,float(sample['speed_mps']),gap,base[0])
            hold_active,clear_run=True,0
        elif hold_active and visible:
            clear_run+=1
            if clear_run >= plan['declared_criteria']['resume_clear_samples']:
                release=t
                hold_active=False
        require(hold_active==(sample['hold']=='True') and clear_run==int(sample['clear_samples']), 'Clear confirmations or hold state differ')
        if hold_active:
            if applied_brake is None and sample['reason'] in ('INFEASIBLE','DOCK') and float(sample['target_mps']) < float(sample['nominal_mps'])-.005:
                applied_brake=t
            if stop is None and float(sample['speed_mps']) <= plan['declared_criteria']['full_stop_mps']:
                stop=(t,float(sample['speed_mps']),base[0],gap)
        if release is not None and resumed is None and float(sample['speed_mps']) > .05:
            resumed=t
        if abs(float(sample['yaw_deg'])) < 2.0:
            max_gap_error=max(max_gap_error,abs(gap-float(sample['front_gap_m'])))
            lateral_overlap=min(hy,hyc)-max(ly,lyc)
            if first_overlap is not None and lateral_overlap < 0:
                overlap_ended = True
            if not overlap_ended and lateral_overlap >= 0 and (closest is None or gap < closest[0]):
                closest=(gap,t)
                if first_overlap is None:
                    first_overlap=t
                if missed_margin is None and gap < RESERVE:
                    missed_margin=t
    require(carries > 0, 'No loaded movement was sampled')
    events=mission['events']
    for label,t in {'detect':detector[0] if detector else None,'brake':applied_brake,'stop':stop[0] if stop else None,
                    'clear':release,'resume':resumed,'overrun':missed_margin}.items():
        require(events[label] is None if t is None else events[label] is not None and near(events[label],t),
                f'Computed {label} event differs from the recorder')
    dwell = None if release is None or stop is None else release-stop[0]
    quiet = [float(row['speed_mps']) for row in trace if stop is not None and release is not None and
             stop[0] <= float(row['time_s']) <= release]
    require(not quiet or max(quiet) <= plan['declared_criteria']['full_stop_mps'], 'Vehicle moved before the confirmed release')
    terminal_pose=poses['frames'][-1]['poses'][ix['base']]
    qx,qy,qz,qw=terminal_pose[3:]
    yaw=math.degrees(math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz)))
    # End of the quarter turn plus the 3.2 m final straight, relative to the 0.61 m pickup stop.
    finish_x,finish_y=.61+4.5+.95,.95+3.2
    docked=(0<finish_y-terminal_pose[1]<=.25 and abs(terminal_pose[0]-finish_x)<=.25 and
            82 <= yaw <=98 and float(trace[-1]['speed_mps']) <= .03)
    retained=min_floor>=.405 and max_lateral_load<=.08 and max_forward_load_error<=.10
    require(mission['checks']['docked']==docked and mission['checks']['load_retained']==retained and
            mission['checks']['protected_margin_respected']==(missed_margin is None), 'Physical classification differs from measured pose')
    chronology=dict(detected_s=rounded(detector[0] if detector else None),
                    detected_speed_mps=rounded(detector[1] if detector else None),
                    detected_front_gap_m=rounded(detector[2] if detector else None),
                    applied_brake_s=rounded(applied_brake),stopped_s=rounded(stop[0] if stop else None),
                    after_detection_travel_to_stop_m=rounded(stop[2]-detector[3] if stop and detector else None),
                    clear_confirmed_s=rounded(release),time_below_stop_threshold_to_clear_s=rounded(dwell),
                    resumed_above_005_mps_s=rounded(resumed),minimum_projected_separation_m=rounded(min_projected))
    return dict(run_id=mission['run_id'],scenario=mission['scenario'],outcome=mission['outcome'],
                step_s=mission['step_s'],terminal_s=rounded(float(trace[-1]['time_s'])),samples=len(trace),
                native_reply_count=native,command_check=command_check,chronology=chronology,minimum_runner_clearance_m=rounded(min_floor),
                docked=docked,retained_load=retained,terminal_yaw_deg=rounded(yaw),
                max_body_lateral_load_displacement_m=rounded(max_lateral_load),
                max_forward_load_position_error_m=rounded(max_forward_load_error),
                minimum_tine_deck_overlap_m=rounded(min_overlap),first_straight_lateral_overlap_s=rounded(first_overlap),
                closest_longitudinal_gap_while_overlapping_m=rounded(closest[0] if closest else None),
                closest_gap_s=rounded(closest[1] if closest else None),reserve_infringement_s=rounded(missed_margin),
                breached_reserve=missed_margin is not None,max_reported_gap_difference_m=rounded(max_gap_error))


def compare_approaches(early, late):
    """Find the earliest differing request and the last shared physical state across two resets."""
    m1,m2=(read_json(d/"mission.json") for d in (early,late))
    require(m1['run_id'] != m2['run_id'] and m1['controller_sha256'] == m2['controller_sha256'] and
            m1['artifact_sha256']['world.sdf'] == m2['artifact_sha256']['world.sdf'],
            'The comparison requires separate runs on the same world and binary')
    a,b=(read_gzip(d/'commands.json.gz')['records'] for d in (early,late))
    pa,pb=(read_gzip(d/'poses.json.gz') for d in (early,late))
    require(pa['link_order']==pb['link_order'], 'The two runs correspond to different bodies')
    def same_message(x,y):
        left,right=x.split(),y.split()
        if len(left)!=len(right):
            return False
        for l,r in zip(left,right):
            if l == r:
                continue
            try:
                if not near(float(l),float(r),1e-8):
                    return False
            except ValueError:
                return False
        return True
    req=next((i for i,(x,y) in enumerate(zip(a,b)) if not same_message(x['request'],y['request'])),None)
    reply=next((i for i,(x,y) in enumerate(zip(a,b)) if not same_message(x['reply'],y['reply'])),None)
    require(req is not None and reply is not None, 'Active and restricted crossings never diverged')
    def equal_frame(x,y):
        return near(x['time_s'],y['time_s']) and all(
            near(m,n,1e-8) for pp,qq in zip(x['poses'],y['poses']) for m,n in zip(pp,qq))
    difference=next((i for i,(x,y) in enumerate(zip(pa['frames'],pb['frames'])) if not equal_frame(x,y)),None)
    require(difference is not None and difference > req//2, 'Physical trajectories diverged before differing decisions')
    return dict(first_different_request_s=rounded(pa['frames'][req//2]['time_s']),
                first_different_reply_s=rounded(pa['frames'][reply//2]['time_s']),
                common_pose_frames=difference,link_count=len(pa['link_order']),
                first_different_pose_s=rounded(pa['frames'][difference]['time_s']),absolute_tolerance=1e-8,
                relative_tolerance=1e-11,ordered_request_bytes_identical=all(x['request']==y['request'] for x,y in zip(a[:req],b[:req])))


def corruption_probes(folder):
    """Alter two logical observations after decoding; physical and command checks must both fire."""
    mission=read_json(folder/'mission.json')
    with (folder/'trace.csv').open(newline='') as f:
        rows=list(csv.DictReader(f))
    series=read_gzip(folder/'commands.json.gz')['records']
    poses=read_gzip(folder/'poses.json.gz')
    tick=next(i for i,r in enumerate(rows) if r['phase']=='carry')
    row=dict(rows[tick]); row['issued_reason']='ALTERED_REASON'
    altered=list(rows); altered[tick]=row
    try:
        command_audit(altered,series,mission['control_step_s'],mission['drive_command_delay_s'])
    except ValueError as exc:
        require('Issued target or reason' in str(exc), 'Wrong command corruption check')
    else:
        raise ValueError('Changed command reason went undetected')
    poses['frames'][tick]['poses'][poses['link_order'].index('cart')][1]+=.25
    try:
        audit_geometry(folder,mission,rows,poses,None,{})
    except ValueError as exc:
        require('Telemetry cart position' in str(exc), 'Wrong pose corruption check')
    else:
        raise ValueError('Changed cart trajectory went undetected')
    return ['changed issued reason at pickup', 'cart shifted 250 mm in one carry frame']


def report():
    names=['host-clear-2ms','host-yield-2ms','host-late-2ms','host-yield-1ms','host-late-1ms',
           'qnx-clear','qnx-yield','qnx-late']
    runs={name:inspect(DATA/name) for name in names}
    require(len(set(row['run_id'] for row in runs.values()))==len(runs),'Duplicate experiment identities')
    paired=compare_approaches(DATA/'qnx-yield',DATA/'qnx-late')
    return dict(schema='loadwise-crossing-independent-audit/1',runs=runs,matched_native_prefix=paired,
                corruption_probes=corruption_probes(DATA/'host-yield-2ms'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check',action='store_true',help='Check the distributed audit receipt.')
    action.add_argument('--out',type=Path,help='Write a new audit to a fresh path.')
    args=parser.parse_args()
    output=report()
    if args.check:
        require(read_json(DATA/'audit.json')==output,'Recomputed crossing audit differs')
    else:
        with args.out.open('x',encoding='utf-8',newline='\n') as f:
            f.write(json.dumps(output,indent=2,allow_nan=False)+'\n')
    print(f"Checked {len(output['runs'])} independent crossing runs and two evidence corruption probes.")
