from pathlib import Path
import os,sys,json,hashlib,subprocess,itertools
from PIL import Image
p=Path(os.environ['LW_REPO'])/'build'/'relay'
cap=p/'take1'
record=json.loads((cap/'poses.json').read_bytes())
fps=record['fps']
seq=record['frames']
assert record['valid'] and fps==30 and len(seq)==1282
assert seq[-1]['phase']=='delivered'
assert record['manifest']==hashlib.sha256((p/'site'/'manifest.json').read_bytes()).hexdigest()
for n,r in enumerate(seq):
    f=cap/f'{n:05d}.jpg'
    assert hashlib.sha256(f.read_bytes()).hexdigest()==r['sha256']
    assert Image.open(f).size==(1920,1080)
    if n and r.get('time_s') is not None:
        assert r['time_s']>=seq[n-1].get('time_s',0) and r['unit']=='F-N2-L3-B5'
ex=[(k,len(list(g))) for k,g in itertools.groupby(r['owner'] for r in seq if 'owner' in r)]
assert [k for k,n in ex]==['F-N2-L3-B5','F-RT','PT1','West receiving'],ex
print('Owners',ex)
captions=[
(0,82,'Shipping F. One carton needs two different vehicles.'),
(85,165,'A reach truck works the racks. A carrier crosses the factory.'),
(180,310,'F-RT lines up with bay 5 on the third tier of N2.'),
(327,431,'The forks enter the small pallet below 12 kg of gear blanks.'),
(437,509,'F-RT backs straight out and lowers the mast.'),
(519,604,'Only then does the truck turn.'),
(618,716,'The small pallet settles onto the transport pallet.'),
(734,823,'F-RT backs away. The carrier stays still.'),
(828,875,'The operator releases PT1.'),
(887,986,'PT1 carries 36 kg including both pallets.'),
(1009,1096,'The truck stays in Shipping F. PT1 brings the load to West.'),
(1119,1211,'PT1 lowers the stack to the receiving pad and withdraws.'),
(1217,1281,'The same carton is ready to receive.')]
def stamp(frame):
    ms=round(frame*1000/fps)
    return f'00:00:{ms//1000:02d}.{ms%1000:03d}'
(p/'Handoff.vtt').write_text('WEBVTT\n\n'+'\n\n'.join(stamp(a)+' --> '+stamp(b)+'\n'+desc for a,b,desc in captions)+'\n',encoding='utf8',newline='\n')
md=';FFMETADATA1\ntitle=LoadWise Rover • Rack to carrier\ncomment=Browser simulation | Operator demo | Auto speed | F-N2-L3-B5\n'
heads=[(0,'Choose a high bay'),(138,'Reach and extract'),(483,'Lower before turning'),(616,'Transfer the load'),(836,'Release the carrier'),(1106,'Set down at West')]
for i,(n,title) in enumerate(heads):
    end=heads[i+1][0] if i+1<len(heads) else len(seq)
    md+=f'[CHAPTER]\nTIMEBASE=1/{fps}\nSTART={n}\nEND={end}\ntitle={title}\n'
(p/'chapters.ffmeta').write_text(md,encoding='utf8',newline='\n')
ff=os.environ['LW_FF']
target=p/'Handoff.mp4'
subprocess.run([ff,'-hide_banner','-v','error','-n','-nostdin','-framerate',str(fps),'-i',str(cap/'%05d.jpg'),'-f','ffmetadata','-i',str(p/'chapters.ffmeta'),'-i',str(p/'Handoff.vtt'),'-map','0:v','-map','2:s:0','-map_metadata','1','-map_chapters','1','-c:v','libx264','-preset','medium','-crf','15','-threads','9','-g','60','-vf','scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:s','mov_text','-metadata:s:s:0','language=eng','-disposition:s:0','0','-movflags','+faststart',str(target)],check=True)
probe=json.loads(subprocess.check_output([str(Path(ff).with_name('ffprobe.exe')),'-v','error','-show_streams','-show_chapters','-of','json',str(target)]))
assert len(probe['chapters'])==len(heads)
assert int(probe['streams'][0]['nb_frames'])==len(seq)
assert abs(float(probe['streams'][0]['duration'])-len(seq)/fps)<.001
subprocess.run([ff,'-nostdin','-v','error','-xerror','-i',str(target),'-f','null','-'],check=True)
(p/'probe.json').write_text(json.dumps(probe,indent=1),encoding='utf8')
print(target.name,target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())
