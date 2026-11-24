"""Verify native driving decisions against four onboard lift trials without Gazebo or a guest."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import body, world
from gazebo_bridge.check_lift_cycle import matches, require
from scripts.recorded_source import source_matches
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'results/platform-lift'
PROOF = ROOT/'results/qnx_native/trial04/proof.json'
TURN = 4.5
RADIUS = .95
LENGTH = TURN + math.pi*RADIUS/2 + 3.2


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close(a,b,tol=1e-8):
    return math.isclose(float(a),float(b),abs_tol=tol,rel_tol=0.)


def local_xyz(element):
    xyzrpy = [float(v) for v in element.findtext('pose', '0 0 0 0 0 0').split()]
    require(xyzrpy[3:] == [0.,0.,0.],'Unsupported rotated inertial frame')
    return xyzrpy[:3]


def geometry(m,sdf,plan):
    model=sdf.find(".//model[@name='rover']")
    require(set(p.get('name') for p in sdf.findall('./world/model'))=={'ground','rover'}
            and close(sdf.findtext('.//physics/max_step_size'),m['step_s']), 'World mismatch')
    for name,kind,p,c in [('mount','fixed','base','guide'),('elevator','prismatic','guide','platform'),
                          ('retainer','fixed','platform','cargo')]:
        joint=model.find(f"joint[@name='{name}']")
        require(joint.get('type')==kind and joint.findtext('parent')==p and joint.findtext('child')==c,
                'Missing deck mechanical connection')
    axis=model.find("joint[@name='elevator']/axis")
    require([float(s) for s in axis.findtext('xyz').split()]==[0.,0.,1.]
            and close(axis.findtext('limit/effort'),plan['lift_force_limit_n'])
            and float(axis.findtext('limit/lower'))<=0. and float(axis.findtext('limit/upper'))>=.5,'Joint limits')
    weighted=[0.,0.,0.]
    total=mobile=0.
    mounts={}
    for link in model.findall('link'):
        name=link.get('name')
        mounts[name]=local_xyz(link)
        center=local_xyz(link.find('inertial'))
        mass=float(link.findtext('inertial/mass'))
        total+=mass
        if name in ('cargo','platform'):
            mobile+=mass
        for k in range(3):
            weighted[k]+=mass*(mounts[name][k]+center[k])
    p=m['loaded_parameters']
    require(close(total,plan['gross_kg']) and close(total,p['mass_kg']) and close(mobile,32.)
            and close(model.findtext("link[@name='cargo']/inertial/mass"),plan['cargo_kg'])
            and close(mounts['cargo'][1],plan['case_center_y_m']), 'Mass or lateral configuration')
    z0=weighted[2]/total
    require(all(close(a,b) for a,b in zip(p['com_m'],[weighted[0]/total,weighted[1]/total,z0+mobile*m['target_m']/total])),
            'Controller COM differs from independently mass-weighted links')
    tray=model.find("link[@name='platform']/collision")
    half=.5*float(tray.findtext('geometry/box/size').split()[2])
    require(local_xyz(tray)==[0.,0.,0.],'Unexpected tray collision offset')
    radii={float(model.findtext(f"link[@name='wheel_{tag}']/collision/geometry/sphere/radius"))
           for tag in ('fl','fr','rl','rr')}
    require(len(radii)==1 and next(iter(radii))>0.,'Unsupported wheel contact geometry')
    return mounts,half,total,mobile,z0,radii.pop()


def route_coordinate(x,y):
    """Nearest of the straight approach, quarter circle, and dock lane."""
    approach=max(0.,min(TURN,x))
    angle=max(0.,min(math.pi/2, math.atan2(x-TURN,RADIUS-y)))
    straight=max(0.,y-RADIUS)
    nearest=min([(math.hypot(x-approach,y),approach),
        (math.hypot(x-TURN-RADIUS*math.sin(angle),y-RADIUS+RADIUS*math.cos(angle)),TURN+RADIUS*angle),
        (math.hypot(x-TURN-RADIUS,y-RADIUS-straight),TURN+math.pi*RADIUS/2+straight)])
    return nearest


def wheel_pose_diagnostic(frames,order,tick,radius):
    """Average world contact-point velocity from adjacent positions and principal quaternion rotation."""
    estimates={}
    dt=frames[tick]['time_s']-frames[tick-1]['time_s']
    for name in ('wheel_fl','wheel_fr','wheel_rl','wheel_rr'):
        index=order.index(name)
        a,b=(frames[i]['poses'][index] for i in (tick-1,tick))
        x,y,z,w=b[3:]
        h,k,l,s=-a[3],-a[4],-a[5],a[6]
        # World relative rotation b * inverse(a), scalar last.
        u,v,n,r=w*h+x*s+y*l-z*k,w*k-x*l+y*s+z*h,w*l+x*k-y*h+z*s,w*s-x*h-y*k-z*l
        norm=math.sqrt(u*u+v*v+n*n)
        scale=math.copysign(2*math.atan2(norm,abs(r)),r)/(norm*dt) if norm else 0.
        vx,vy=(b[0]-a[0])/dt,(b[1]-a[1])/dt
        estimates[name]=math.hypot(vx-radius*scale*v,vy+radius*scale*u)
    return estimates


def native_journal(path,m,proof):
    folder=path/'native-session'
    receipt=json.loads((folder/'native.json').read_bytes())
    require(receipt['status']=='passed' and receipt['ssh_remote_exit']==0 and receipt['run_id']==m['run']
            and receipt['height']==m['preset'] and receipt['proof_sha256']==sha(PROOF)
            and receipt['proof_run_id']==proof['run_id'] and receipt['guest_identity']==proof['guest_identity']
            and receipt['guest_identity']['system']=='QNX' and receipt['guest_identity']['release']=='8.0.0'
            and receipt['guest_identity']['processor']=='x86_64', 'Unlinked QNX guest')
    require(receipt['route_governor_sha256']==proof['guest_roundtrip_sha256']['route_governor']
            ==proof['local_bundle_sha256']['route_governor']
            and receipt['adapter_sha256_lf']==source_sha256(ROOT/'runtime/takeover_qnx.py'), 'Unlinked native executable')
    require(receipt['route_source_sha256_lf'] and all(source_matches(ROOT/p,h) and h==proof['checkout_source_sha256_lf'][p]
            for p,h in receipt['route_source_sha256_lf'].items()), 'Native source identity')
    hashes=m['artifacts']
    require(set(hashes)=={'world.sdf','trace.csv','poses.json.gz','commands.json.gz'}
            and {name:sha(path/name) for name in hashes}==hashes
            and receipt['physical_artifact_sha256']=={'mission.json':sha(path/'mission.json'),**hashes}
            and receipt['interactions_sha256']==sha(folder/'interactions.jsonl.gz'), 'Native physical artifact hash')
    with gzip.open(folder/'interactions.jsonl.gz','rt') as fp:
        guest=[json.loads(line) for line in fp]
    with gzip.open(path/'commands.json.gz','rt') as fp:
        log=json.load(fp)
    cmds=log['records']
    require(log['run_id']==m['run'] and len(cmds)==len(guest)==receipt['response_count']==2*m['samples'],
            'Incomplete native exchanges')
    for i,(driver,reply) in enumerate(zip(cmds,guest)):
        prefix='LWSTEER1 adaptive ' if i%2 else 'LWROUTE1 adaptive '
        require(driver['request'].startswith(prefix) and driver['tick']==i//2 and reply['index']==i
                and driver['request']==reply['request'] and driver['reply']==reply['reply']
                and math.isfinite(reply['host_roundtrip_ms']) and reply['host_roundtrip_ms']>=0.,
                'Physical sample and native exchange differ')
    return cmds


def trial(path,plan,proof,*,mutation=None):
    m=json.loads((path/'mission.json').read_bytes())
    require(m['plan_sha256']==sha(path.parent/'plan.json') and m['schema']=='loadwise-onboard-platform/1'
            and m['target_m']==plan['strokes_m'][m['preset']] and m['control_step_s']==.02
            and m['drive_delay_s']==.08, 'Wrong native plan or clock')
    for name,h in m['sources_sha256_lf'].items():
        require(source_matches(ROOT/name,h),'Changed producer '+name)
    cmds=native_journal(path,m,proof)
    mounts,half,mass,moving,z0,radius=geometry(m,ET.parse(path/'world.sdf'),plan)
    with (path/'trace.csv').open() as fp:
        rows=list(csv.DictReader(fp))
    with gzip.open(path/'poses.json.gz','rt') as fp:
        log=json.load(fp)
    frames=log['frames']
    order=log['link_order']
    require(len(frames)==len(rows)==m['samples'] and log['run_id']==m['run']
            and log['frame']=='world' and log['units']=='m'
            and len(order)==7 and set(order)=={'base','platform','cargo','wheel_fl','wheel_fr','wheel_rl','wheel_rr'},
            'Pose stream identity')
    phases={}
    turn=travel=dock=None
    max_drift=max_speed=max_stroke_error=max_lift_force=0.
    carry_traction=dict(max_slip_mps=0.,peak_tick=None,peak_sim_s=None,samples_above_0_1_mps=0,max_wheel_gap_m=-1.)
    issued=[]
    phase_sequence=[]
    previous_reference=0.
    for i,(r,f) in enumerate(zip(rows,frames)):
        t=float(r['time_s'])
        require(int(r['tick'])==i==f['tick'] and close(t,(i+1)*.02) and t==f['time_s'],'Time/sequence')
        poses=f['poses']
        require(len(poses)==7 and all(len(p)==7 and all(map(math.isfinite,p))
                and close(sum(v*v for v in p[3:]),1.,1e-7) for p in poses),'Malformed pose')
        base,tray,case=[poses[order.index(k)] for k in ('base','platform','cargo')]
        x,y,z,w=base[3:]
        pitch=math.degrees(math.asin(max(-1.,min(1.,2*(w*y-z*x)))))
        roll=math.degrees(math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)))
        require(close(roll,r['roll_deg']) and close(pitch,r['pitch_deg']),'Base attitude and trace differ')
        tray_xyz,case_xyz=body(base,[tray[:3],case[:3]])
        stroke=tray_xyz[2]-mounts['platform'][2]
        if mutation=='freeze' and i==450:
            stroke=0.
        max_stroke_error=max(max_stroke_error,abs(float(r['stroke_m'])-stroke))
        require(max_stroke_error<=plan['tracking_tolerance_m']
                and all(close(a,b,plan['tracking_tolerance_m']) for a,b in zip(case_xyz,
                    [*mounts['cargo'][:2],mounts['cargo'][2]+stroke]))
                and close(abs(sum(a*b for a,b in zip(tray[3:],case[3:]))),1.,1e-4)
                and close(world(tray,[(0.,0.,half)])[0][2],r['deck_z_m'])
                and close(case[2],r['cargo_z_m']), 'Tray or cargo disagrees with physical poses')
        require(close(z0+moving*float(r['stroke_m'])/mass,r['com_z_body_m']),'Incorrect measured COM')
        cross,s=route_coordinate(*base[:2])
        require(close(r['s_m'],s) and close(r['cross_track_m'],cross),'Physical route coordinate')
        require(max(abs(float(r[k])) for k in ('roll_deg','pitch_deg'))<60 and s<LENGTH,'Rollover or crossed line')
        command,steer=cmds[2*i:2*i+2]
        request=command['request'].split()
        steer_request=steer['request'].split()
        reply,steering=command['reply'].split(),steer['reply'].split()
        require(len(request)==18 and len(steer_request)==14 and len(reply)==5 and len(steering)==2
                and all(close(request[k],v) for k,v in [(2,r['speed_mps']),(3,r['proposed_mps']),
                    (4,LENGTH-s),(5,TURN-s),(7,mass),(8,m['loaded_parameters']['com_m'][0]),
                    (9,m['loaded_parameters']['com_m'][1]),(10,r['com_z_body_m']),(17,r['com_z_body_m'])])
                and close(steer_request[2],r['speed_mps']) and close(steer_request[10],r['com_z_body_m'])
                and close(reply[0],r['approved_mps']) and reply[3]==r['reason'] and close(steering[0],r['curvature_1pm'])
                and steering[1]==r['steer_reason'],'Native decision and sample differ')
        issued.append(float(reply[0]))
        expected=issued[i-4] if i>=4 else 0.
        if mutation=='delay' and abs(issued[i]-expected)>.01:
            expected=issued[i]
        require(close(expected,r['applied_target_mps']), 'Applied wheel target and delayed QNX reply differ')
        force=float(r['wheel_force_n'])
        require(-float(request[15])-.000001<=force<=float(request[14])+.000001
                and close(steer_request[4],force/mass), 'Wheel effort outside bounds or detached from steering')
        max_lift_force=max(max_lift_force,abs(float(r['lift_force_previous_n'])))
        require(max_lift_force<=plan['lift_force_limit_n']+.000001,'Mast force limit')
        phase=r['phase']
        if not phase_sequence or phase!=phase_sequence[-1]:
            phase_sequence.append(phase)
        reference=float(r['reference_m'])
        require(-1e-10<=reference<=m['target_m']+1e-10 and
                abs(reference-previous_reference)<=plan['lift_rate_mps']*m['control_step_s']+1e-10,
                'Carriage reference slew or stroke range exceeded')
        previous_reference=reference
        first=phase not in phases
        if first:
            phases[phase]=(t,base[:2])
        speed=float(r['speed_mps'])
        if phase in ('lift','lower'):
            max_speed=max(max_speed,speed)
            max_drift=max(max_drift,math.dist(base[:2],phases[phase][1]))
            require(float(r['proposed_mps'])==0. and speed<=plan['hold_speed_limit_mps'],'Wheel motion during lift')
        if phase=='carry':
            # Wheel surfaces are spheres in this fixture. Their bottom points give
            # a geometric floor clearance without interpreting the solver's forces.
            wheel_gap=max(poses[order.index('wheel_'+tag)][2]-radius for tag in ('fl','fr','rl','rr'))
            require(close(wheel_gap,r['wheel_gap_m']), 'Wheel gap and observed wheel poses differ')
            carry_traction['max_wheel_gap_m']=max(carry_traction['max_wheel_gap_m'],wheel_gap)
            slip=float(r['slip_mps'])
            require(math.isfinite(slip) and slip>=0.,'Invalid slip observation')
            if carry_traction['peak_tick'] is None or slip>carry_traction['max_slip_mps']:
                carry_traction.update(max_slip_mps=slip,peak_tick=i,peak_sim_s=t)
            if slip>.1:
                carry_traction['samples_above_0_1_mps']+=1
            require(abs(stroke-m['target_m'])<=plan['tracking_tolerance_m'],'Carriage height during carry')
            if first:
                require(close(t,plan['departure_sim_s']) and abs(float(r['stroke_speed_mps']))<=plan['hold_speed_limit_mps'],
                        'Unsafe departure')
                travel=dict(stroke_m=stroke,cargo_z_m=case[2],deck_z_m=float(r['deck_z_m']),com_z_body_m=float(r['com_z_body_m']))
            if turn is None and s>=TURN:
                turn=dict(tick=i,time_s=t,s_m=s,approved_mps=issued[-1],speed_mps=speed,reason=reply[3])
        if phase=='dock' and first:
            require(0<LENGTH-s<=.25 and cross<=.25 and speed<=.03,'Dock criteria')
            dock=t
    expected_phases=['settle','lift','carry','dock','lower']
    require(phase_sequence==expected_phases and all(close(phases[k][0],m['events'][k]) for k in expected_phases[1:])
            and m['outcome']=='docked' and abs(stroke)<=plan['tracking_tolerance_m']
            and abs(float(r['stroke_speed_mps']))<=plan['hold_speed_limit_mps'] and close(t,m['events']['end']),
            'Unverified terminal lower or chronology')
    require(turn and all(close(turn[k],v) if k!='reason' else turn[k]==v for k,v in m['turn'].items()),'Turn record')
    carry_traction['pose_interval_mps_at_peak']=wheel_pose_diagnostic(frames,order,carry_traction['peak_tick'],radius)
    return dict(run_id=m['run'],height=m['preset'],step_s=m['step_s'],samples=len(rows),native_exchanges=len(cmds),
                carry=travel,turn=turn,dock_time_s=dock,terminal_time_s=t,outcome=m['outcome'],
                max_base_drift_while_lifting_or_lowering_m=max_drift,max_base_speed_while_lifting_or_lowering_mps=max_speed,
                max_joint_vs_pose_discrepancy_m=max_stroke_error,max_lift_force_n=max_lift_force,
                carry_traction=carry_traction)


def verify(root=DATA,negative=False):
    plan=json.loads((root/'plan.json').read_bytes())
    proof=json.loads(PROOF.read_bytes())
    runs=[trial(root/('qnx-'+preset+suffix),plan,proof) for suffix in ('','-1ms') for preset in ('low','high')]
    require([r['step_s'] for r in runs]==[.002,.002,.001,.001] and len({r['run_id'] for r in runs})==4,'Trial set')
    for first,second in zip(runs[:2],runs[2:]):
        require(first['height']==second['height'] and first['outcome']==second['outcome']
                and abs(first['turn']['approved_mps']-second['turn']['approved_mps'])<=.03
                and abs(first['carry']['cargo_z_m']-second['carry']['cargo_z_m'])<=.005
                and abs(first['dock_time_s']-second['dock_time_s'])<=.25,'Timestep repeat criteria')
    if negative:
        for mutation,expected_error in [('freeze','Tray or cargo disagrees with physical poses'),
                                        ('delay','Applied wheel target and delayed QNX reply differ')]:
            try:
                trial(root/'qnx-high',plan,proof,mutation=mutation)
            except ValueError as exc:
                if str(exc)!=expected_error:
                    raise
            else:
                raise ValueError('Undetected platform mutation '+mutation)
    return dict(schema='loadwise-onboard-platform-audit/1',trials=runs,total_native_exchanges=sum(r['native_exchanges'] for r in runs),
                plan_sha256=sha(root/'plan.json'),passed=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--write',action='store_true')
    mode.add_argument('--check',action='store_true')
    p.add_argument('--negative',action='store_true')
    p.add_argument('--root',type=Path,default=DATA)
    p.add_argument('--output',type=Path,help='Audit path; defaults to audit.json inside the trial collection')
    args=p.parse_args()
    report=verify(args.root,args.negative)
    output=args.output or args.root/'audit.json'
    if args.write:
        with output.open('x',encoding='utf-8',newline='\n') as fp:
            fp.write(json.dumps(report,indent=2,allow_nan=False)+'\n')
    else:
        require(matches(report,json.loads(output.read_bytes())),'Published platform audit differs')
    print('Verified four matched platform physical/QNX trials,',report['total_native_exchanges'],'native exchanges,',
          '80 ms delayed wheel application and dock/lower outcomes.')
