"""Join saved desktop and mobile floor-monitor captures to the native physical sample they display."""
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(read):
    receipt = json.loads(read('results/rover-site/floor-browser.json'))
    site_hash = hashlib.sha256(read('submission/LoadWise-Rover.html')).hexdigest()
    if receipt['page_sha256'] != site_hash or set(receipt['views']) != {'desktop','mobile'}:
        raise ValueError('Floor-monitor screenshots belong to a different site or viewport set')
    folder = 'results/platform-lift/qnx-high/'
    mission = json.loads(read(folder+'mission.json'))
    turn = mission['turn']
    trace = read(folder+'trace.csv')
    if hashlib.sha256(trace).hexdigest() != mission['artifacts']['trace.csv']:
        raise ValueError('Floor-monitor source trace differs from the physical run')
    entries = csv.DictReader(io.StringIO(trace.decode('ascii')))
    row = next(r for r in entries if r['phase']=='carry' and float(r['s_m'])>=4.5)
    film = json.loads(read('results/lift-height-review/media.json'))['clips']['platform']
    if float(row['time_s']) != turn['time_s'] or float(row['approved_mps']) != turn['approved_mps']:
        raise ValueError('Turn reference does not match the observed trajectory')
    for viewport, recorded in receipt['views'].items():
        image = viewport+'-floor-monitor.jpg'
        expected = {'file': image, 'run': mission['run'], 'tick': int(row['tick']),
                    'approved': f"{float(row['approved_mps']):.3f} m/s",
                    'measured': f"{float(row['speed_mps']):.3f} m/s",
                    'deck': f"{float(row['deck_z_m']):.3f} m", 'horizontalOverflow': False,
                    'angle': 'film', 'filmReady': True, 'canvas': [1920,1080],
                    'sha256': hashlib.sha256(read('results/rover-site/'+image)).hexdigest()}
        when = film['first_sim_time_s']+recorded['filmTime']
        if any(recorded[key]!=value for key,value in expected.items()) or film['source_run'] != recorded['run'] or (
                abs(when-turn['time_s']) > .5/film['fps']+1e-6):
            raise ValueError('Floor monitor and recorded sample differ on '+viewport)
        plan_image = viewport+'-floor-plan.jpg'
        if recorded['plan'] != {'file':plan_image, 'sha256':hashlib.sha256(read('results/rover-site/'+plan_image)).hexdigest()}:
            raise ValueError('Saved plan differs from the browser view on '+viewport)
    return receipt


if __name__ == '__main__':
    proof = check(lambda name:(ROOT/name).read_bytes())
    print('Verified two recorded floor views, native turn sample and standalone HTML.',proof['browser'])
