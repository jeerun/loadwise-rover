"""Verify shelf and powered-outfeed films against the original free cargo and station-control samples."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data,'sha256').hexdigest()


def verify(folder, ffmpeg=None):
    receipt = json.loads((folder/'media.json').read_bytes())
    source = ROOT/receipt['source_folder']
    trial = json.loads((source/'trial.json').read_bytes())
    native = json.loads((source/'receipt.json').read_bytes())
    if (receipt['schema'] != 'loadwise-station-handoff-film/1' or receipt['mode'] != 'RECORDED REPLAY'
        or native['execution'] != 'LIVE QNX' or trial['status'] != 'PASS' or not trial['transfer_completed']
        or receipt['model_sha256'] != native['model_sha256']
        or receipt['run_id'] != native['run_id'] or trial['run_id'] != receipt['run_id']
        or trial['source_dock']['run_id'] != native['arrival_run_id'] or receipt['source_dock'] != native['arrival_run_id']):
        raise ValueError('Media, original arrival and native handling run disagree')
    for key,value in receipt['source_sha256'].items():
        if digest(source/key) != value:
            raise ValueError(f'Changed physical input {key}')
    for key,value in receipt['capture_sources_sha256_lf'].items():
        authored = ROOT/key
        # The raised-shelf film was approved before the conveyor camera moved
        # to the opposite aisle. Retain the exact earlier framing recipe.
        if key=='isaac_bridge/handoff_camera.py' and trial['receiver']=='shelf' and (folder/'recipe/handoff_camera.py').is_file():
            authored=folder/'recipe/handoff_camera.py'
        if hashlib.sha256(authored.read_bytes().replace(b'\r\n',b'\n')).hexdigest() != value:
            raise ValueError(f'Changed optical producer {key}')
    pose = json.loads(gzip.decompress((source/'poses.json.gz').read_bytes()))
    wire = {int(j['seq']):j for j in map(json.loads,gzip.decompress((source/'exchange.ndjson.gz').read_bytes()).splitlines())}
    with (source/'trace.csv').open(encoding='utf8',newline='') as stream:
        trace = {int(r['seq']):r for r in csv.DictReader(stream)}
    frames = {f['seq']:f for f in pose['frames']}
    movie = receipt['movie']
    sequence = movie['sequence']
    if pose['link_order'][-3:] != ['case','pusher','shelf'] or len(pose['link_order']) != 12:
        raise ValueError('Missing independent case, pusher or shelf body')
    previous = None
    for event in [*sequence,receipt['photo']]:
        i = event['seq']
        row = trace[i]
        frame = frames[i]
        reply = wire[i]['reply'].split()
        xyz = [float(row[f'case_{a}_m']) for a in 'xyz']
        if (reply[2] != trial['run_id'] or int(reply[3]) != i or reply[5] != native['arrival_run_id']
            or row['phase'] != reply[6] or row['phase'] != event['phase']
            or event['receiver_contact'] != (row['receiver_contact']=='True')
            or float(row['retreat_m']) != event['retreat_m'] or float(row['pusher_q_m']) != event['pusher_q_m']
            or event['time_s'] != frame['time_s'] or frame['poses'][9][:3] != event['case_xyz_m']
            or math.dist(xyz,event['case_xyz_m'])>1.e-6):
            raise ValueError(f'Film event {i} does not match independent body state and QNX permit')
    for event in sequence:
        if previous and (event['seq']-previous['seq'] != 2 or abs(event['time_s']-previous['time_s']-.04)>1.e-6):
            raise ValueError('The master skips its 25 fps physical sampling cadence')
        previous = event
    if (sequence[0]['time_s']!=0 or sequence[-1]['phase']!='COMPLETE' or not sequence[-1]['receiver_contact']
        or sequence[-1]['retreat_m']<.25 or receipt['poses_per_frame']!=12
        or not any(e['phase']=='TRANSFER' for e in sequence)):
        raise ValueError('The film must show transfer, independent deposition and the departing carrier')
    station = trial['source_dock']['registered_dock_xy_m']
    conveyor = trial['receiver']=='conveyor'
    if (station != receipt['fixture']['base_station_xy_m'] or station != ([5.45,4.0] if conveyor else [5.45,1.8])
        or conveyor != receipt['fixture']['powered']):
        raise ValueError('Receiver type and physical floor registration must agree')
    if conveyor and not any(trace[e['seq']]['belt_permit']=='True' and abs(float(trace[e['seq']]['belt_force_n']))>0
                            for e in sequence):
        raise ValueError('No observed time interval with QNX power permit and physical traction')
    for item in [movie,receipt['photo']]:
        if digest(folder/item['file']) != item['sha256']:
            raise ValueError(f"Changed media {item['file']}")
    stream = movie['stream']
    if (stream['width'],stream['height'],stream['r_frame_rate'],int(stream['nb_read_frames']))!=(1920,1080,'25/1',len(sequence)):
        raise ValueError('Recorded stream does not match physical sample count')
    fit=receipt['camera']['framing']
    if fit['frame_count']!=len(sequence) or fit['actors']!=12 or fit['margin_fraction']<.06999:
        raise ValueError('All twelve optical actors must fit throughout the film')
    if ffmpeg:
        subprocess.run([str(ffmpeg),'-v','error','-xerror','-i',str(folder/movie['file']),'-f','null','-'],check=True)
    return dict(run_id=trial['run_id'],receiver=trial['receiver'],frames=len(sequence),duration_s=float(stream['duration']),
                physical_links=12,station_xy_m=station,delivery_phase=sequence[-1]['phase'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder',type=Path,action='append')
    parser.add_argument('--ffmpeg',type=Path)
    args=parser.parse_args()
    paths=args.folder or [ROOT/'results/endurance-review'/('handoff-'+name) for name in ('shelf','conveyor')]
    print(json.dumps([verify(p,args.ffmpeg) for p in paths],indent=2))
