import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,writeFile,stat,readFile,copyFile} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {resolve,join,dirname} from 'node:path';
import {until,withBrowser} from './chromium.mjs';
import {filmFactoryFloor,inspectEnvironmentFilm} from './check_factory_environment_film.mjs';
const [python,chrome,ffmpeg,origin,edition]=process.argv.slice(2);
assert.ok(!edition||["--turns","--environment"].includes(edition));
const curved=edition==="--turns";
const environment=edition==="--environment";
assert.ok(python && chrome && ffmpeg && origin,'Usage: PYTHON CHROME FFMPEG VERIFIED_LOOPBACK_ORIGIN');
assert.ok(['127.0.0.1','localhost','[::1]'].includes(new URL(origin).hostname));
const base=resolve(environment?'build/factory-environment-film':curved?'build/curved-forklift-capture':'build/cinematic-ops-v2');
const file=environment?'LoadWise-factory-floor.mp4':'LoadWise-factory-run.mp4', dest=join(base,file);
const proof=resolve('results/endurance-review/twin-mobile-pick',environment?'factory-environment':curved?'curved-travel':'paired-optics');
const final=curved||environment?base:resolve('build/cinematic-ops-final');
const receipt=JSON.parse(await readFile(join(proof,curved?'turns.json':'candidate.json')));
const sha=b=>createHash('sha256').update(b).digest('hex');
const manifest=Buffer.from(await(await fetch(new URL('manifest.json',origin))).arrayBuffer());
assert.equal(createHash('sha256').update(manifest).digest('hex'),receipt.manifest_sha256,'The film must use the verified optical release');
const scratch=join(base,'shoot','frames-'+Date.now());
await mkdir(scratch,{recursive:true});
const frames=[],marks=[];
const width=1600,height=900;
await withBrowser(python,chrome,async({cdp,evaluate,info,onEvent,exceptions})=>{
  await cdp('Emulation.setDeviceMetricsOverride',{width,height,mobile:false,deviceScaleFactor:1});
  await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'no-preference'}]});
  await cdp('Page.navigate',{url:new URL('submission/Run-Forklifts.html',origin).href});
  await until(()=>evaluate("document.body?.dataset.pair==='ready'"),'normal two-forklift launch');
  const inside = fn=>evaluate("document.getElementById('pairFloor').contentWindow.eval("+JSON.stringify("("+fn.toString()+")()")+")");
  async function state(){const s=await inside(()=>{const s=squareFleetInspection();return {t:s.time_s,rate:s.rate,rows:s.history.map(h=>({seq:h.seq,id:h.order,arrived:h.arrived_at,placed:h.placed_at})),
    trucks:s.vehicles.filter(v=>v.id==='forklift'||v.id==='forklift-2').map(v=>({id:v.id,xy:v.xy,state:v.state})),inventory:s.station_inventory.map(x=>x.order)};});
    if(environment)s.view=await inspectEnvironmentFilm(evaluate);
    return s;
  }
  const mark=async name=>{const s=await state();marks.push({name,s,...(frames.length?{video_s:frames.at(-1).t-frames[0].t}:{})});console.log(name,s.t,s.rows.map(x=>x.placed||null));};
  const waitSim=t=>until(async()=>(await state()).t>=t,'sim '+t);
  async function click(selector,framed=false){
    const point=await evaluate(`(()=>{const f=document.getElementById('pairFloor'),doc=${framed?'f.contentDocument':'document'},el=doc.querySelector(${JSON.stringify(selector)});
      if(!el||el.disabled)throw Error("Action unavailable "+${JSON.stringify(selector)});
      el.scrollIntoView({block:"nearest",behavior:"instant"});const rect=el.getBoundingClientRect(),x=rect.left+rect.width/2,y=rect.top+rect.height/2;
      if(!el.contains(doc.elementFromPoint(x,y)))throw Error("Action covered");
      const fr=f.getBoundingClientRect();return {x:x+${framed?'fr.left':'0'},y:y+${framed?'fr.top':'0'}}})()`);
    for(const type of ['mouseMoved','mousePressed','mouseReleased']){
      const opts=type==='mouseMoved'?{}:{button:'left',clickCount:1};
      await cdp('Input.dispatchMouseEvent',{type,...point,...opts});
    }
  }
  await until(async()=>{const wire=await inside(()=>document.querySelectorAll('#fleetWireConsole code').length);return wire===4;},'original archival exchanges');
  if(!curved&&!environment)await waitSim(10.6);
  // Choose the operator's ordinary 1x clock. The clip keeps compositor timestamps.
  await inside(()=>{const speed=document.getElementById('fleetRate');speed.value='1';speed.dispatchEvent(new Event('change',{bubbles:true}));});
  const firstTurn=curved?receipt.measured.vehicles.forklift.corners[0]:null;
  if(curved)await waitSim(firstTurn.entry_sample_s-1.65);
  if(environment){
    await until(()=>inside(()=>document.documentElement.dataset.factoryEnvironment==='industrial-floor/1'),'new environment ready');
    if(await evaluate('!trackingRoom.hidden'))await click('#pairTracking');
    if(await inside(()=>squareFleetInspection().section!==null))await click('#whole',true);
    await until(async()=>(await state()).trucks.every(v=>v.state==='Moving'),'both loaded forklifts moving');
  }else{
    await click('#trackExpand');
    await until(()=>evaluate("trackingRoom.hasAttribute('data-large') && trackingCanvas.height>800 && trackingCanvas.dataset.cameraStatus==='ready'"),'enlarged live tracking');
  }
  const opening=await state();
  assert.ok(opening.trucks.every(v=>v.state==='Moving'),'Both forklifts moving at first film frame');
  if(curved)await evaluate(`window.turnCameraLog=[];window.turnFilmObserver=new MutationObserver(()=>{
    const s=JSON.parse(trackingCanvas.dataset.cameraSample);if(!trackingRoom.hidden&&s&&turnCameraLog.at(-1)?.frame!==s.frame){
      const a=pairFloor.contentWindow.fleetVehicleCameraScene().actors.get(s.vehicle);
      turnCameraLog.push({frame:s.frame,elapsed_s:s.elapsed_s,vehicle:s.vehicle,xy_m:s.xy_m,heading_rad:s.heading_rad,
        phase:a.turnState.phase,waypoint:a.turnState.waypoint,radius_m:a.turnState.radius,source_seq:a.job.route.seq});
    }});turnFilmObserver.observe(trackingCanvas,{attributes:true,attributeFilter:['data-camera-sample']})`);
  const off=onEvent('Page.screencastFrame',f=>{
    cdp('Page.screencastFrameAck',{sessionId:f.sessionId}).catch(()=>{});
    if(f.metadata.timestamp>0 && (!frames.length||f.metadata.timestamp>frames.at(-1).t))frames.push({t:f.metadata.timestamp,jpg:Buffer.from(f.data,'base64')});
  });
  await cdp('Page.startScreencast',{format:'jpeg',quality:92,maxWidth:width,maxHeight:height,everyNthFrame:1});
  await until(()=>frames.length>=1,'first real compositor frame');
  const untilScreen=t=>until(()=>frames.length>1 && frames.at(-1).t-frames[0].t>=t,'compositor '+t+' s');
  async function filmVehicleCameras(){
  await mark('Forklift 01 • exterior tracking');
  if(curved)await waitSim(firstTurn.exit_sample_s+1);
  await untilScreen(curved?5:4.5);
  // Right-hand option through a real focused select; do not replace the active actor.
  await evaluate('trackingVehicle.focus()');
  for(const [key,code] of [['End',35],['Enter',13]])for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key,code:key,windowsVirtualKeyCode:code});
  await until(()=>evaluate("JSON.parse(trackingCanvas.dataset.cameraSample||'null')?.vehicle==='forklift-2'"),'second tracking camera');
  await mark('Forklift 02 • exterior tracking');
  assert.ok((await state()).trucks.every(v=>v.state==='Moving'),'Second tracking selection while both are moving');
  await untilScreen(curved?9.4:8.4);
  for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await until(()=>evaluate("!trackingRoom.hasAttribute('data-large') && !trackingRoom.hidden"),'original split restored');
  await click('#pairCameras');
  await until(()=>evaluate("!pairLenses.hidden && [...pairLenses.querySelectorAll('canvas')].every(c=>c.dataset.cameraStatus==='ready')"),'dual rendered fronts');
  await mark('Independent front cameras above the map');
  await untilScreen(curved?13.3:12.8);
  for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await until(()=>evaluate("pairLenses.hidden && trackingRoom.hidden"),'dispatch map restored');
  await mark('Factory map • routes and handling status');
  await untilScreen(16.25);
  }
  if(environment)await filmFactoryFloor({cdp,evaluate,click,mark,untilScreen});
  else await filmVehicleCameras();
  const turnTrack=curved?await evaluate('turnFilmObserver.disconnect();turnCameraLog'):null;
  const last=await state();
  assert.equal(last.rate,1);assert.deepEqual(last.rows.map(h=>h.seq),[99,65]);assert.deepEqual(exceptions,[]);
  await cdp('Page.stopScreencast');off();
  if(curved||environment)await cdp('Page.navigate',{url:'about:blank'});
  const duration=frames.at(-1).t-frames[0].t;
  assert.ok(duration<=18 && duration>=12,'Actual compositor duration '+duration);
  const list=['ffconcat version 1.0'];
  const toMS=f=>Math.round((f.t-frames[0].t)*1000);
  let prev=-1, valid=[];
  for(const frame of frames){const ms=toMS(frame);if(ms>prev){valid.push({...frame,ms});prev=ms;}}
  for(let i=0;i<valid.length;i++){
    const name='f'+String(i).padStart(4,'0')+'.jpg';
    await writeFile(join(scratch,name),valid[i].jpg);
    list.push("file '"+name+"'","option framerate 1000");
    if(i+1<valid.length)list.push('duration '+((valid[i+1].ms-valid[i].ms)/1000).toFixed(3));
  }
  await writeFile(join(scratch,'frames.ffconcat'),list.join('\n')+'\n');
  const enc=spawnSync(ffmpeg,['-y','-hide_banner','-v','error','-f','concat','-safe','0','-i',join(scratch,'frames.ffconcat'),'-an','-fps_mode','vfr','-enc_time_base','1:1000','-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-preset','veryfast','-threads','4','-video_track_timescale','1000','-movflags','+faststart',dest],{windowsHide:true,encoding:'utf8'});
  if(enc.error || enc.status!==0)throw Error(enc.error??enc.stderr);
  const gaps=valid.slice(1).map((v,i)=>v.ms-valid[i].ms).sort((a,b)=>a-b);
  await writeFile(join(scratch,'capture.json'),JSON.stringify({browser:info.product,duration,frames:valid.length,dimensions:[width,height],source:origin,marks,gap_p50_ms:gaps[Math.floor(gaps.length/2)],gap_p95_ms:gaps[Math.floor(gaps.length*.95)]},null,2));
  const artifact=await readFile(dest);
  const probe=spawnSync(join(dirname(ffmpeg),'ffprobe.exe'),['-v','error','-print_format','json','-show_format','-show_streams',dest],{windowsHide:true,encoding:'utf8'});
  if(probe.error || probe.status!==0)throw Error(probe.error??probe.stderr);
  const encoded=JSON.parse(probe.stdout),video=encoded.streams.find(s=>s.codec_type==='video');
  assert.deepEqual([video.codec_name,video.width,video.height],["h264",width,height]);
  assert.equal(Number(video.nb_frames),valid.length);
  assert.ok(Math.abs(Number(encoded.format.duration)-duration)<.15);
  const shots=[];
  const shotsAt=environment?[['map',marks[0].video_s+1],['section',marks[1].video_s+1],
    ['poster',marks[2].video_s+1.1],['fronts',marks[3].video_s+1]]:curved?[
    ['turn',(firstTurn.entry_sample_s+firstTurn.exit_sample_s)/2-marks[0].s.t+marks[0].video_s],
    ['poster',marks[1].video_s+.75],['fronts',marks[2].video_s+.75],['map',marks[3].video_s+1]
  ]:[['poster',2],['truck-02',6],['fronts',10.7],['map',14.3]];
  for(const [label,at] of shotsAt){
    const sample=spawnSync(ffmpeg,['-y','-v','error','-ss',String(at),'-i',dest,'-frames:v','1','-q:v','2',join(base,'factory-run-'+label+'.jpg')],{windowsHide:true,encoding:'utf8'});
    if(sample.error || sample.status!==0)throw Error(sample.error??sample.stderr);
    const chosen=valid.find(f=>f.ms>=at*1000);
    shots.push({view:label,seek_s:at,source_frame_ms:chosen.ms,source_jpeg_sha256:sha(chosen.jpg),
      decoded_jpeg_sha256:sha(await readFile(join(base,'factory-run-'+label+'.jpg')))});
  }
  const sheet='factory-run-contact.jpg',poster='factory-run-poster.jpg';
  const sheetInputs=shots.flatMap(s=>['-i',join(base,'factory-run-'+s.view+'.jpg')]);
  const grid=spawnSync(ffmpeg,['-y','-v','error',...sheetInputs,'-filter_complex',
    '[0:v][1:v]hstack[a];[2:v][3:v]hstack[b];[a][b]vstack,scale=1400:-2','-frames:v','1','-q:v','2',join(final,sheet)],{windowsHide:true,encoding:'utf8'});
  if(grid.error || grid.status!==0)throw Error(grid.error??grid.stderr);
  assert.ok(artifact.length<25*1024*1024,'Portable clip must fit the evidence budget');
  if(final!==base)await copyFile(join(base,poster),join(final,poster));
  await copyFile(join(base,poster),join(proof,poster));
  await copyFile(dest,join(proof,file));
  const journal='results/endurance-v2/square-dispatch/wire.json.gz';
  const record={schema:environment?'loadwise-factory-environment-film/1':curved?'loadwise-forklift-turn-film/1':'loadwise-factory-browser-film/1',file,manifest_sha256:receipt.manifest_sha256,
    source_document:'submission/Run-Forklifts.html',sha256:sha(artifact),bytes:artifact.length,poster,
    poster_sha256:shots.find(s=>s.view==='poster').decoded_jpeg_sha256,
    native_run:receipt.native_run,route_evidence:{path:journal,sha256:sha(await readFile(journal)),sequences:[99,65]},browser:info.product,
    codec:video.codec_name,dimensions:[width,height],duration_s:Number(encoded.format.duration),actual_frames:valid.length,
    frame_rate:'Variable rate; retains Chrome compositor timestamps rounded to milliseconds',mean_compositor_fps:(valid.length-1)/duration,
    interval_p50_ms:gaps[Math.floor(gaps.length/2)],interval_p95_ms:gaps[Math.floor(gaps.length*.95)],
    time_basis:'Browser fleet at 1x throughout the film; native QNX route decisions were recorded separately',samples:shots,marks,
    ...(environment?{environment_sha256:receipt.environment_sha256,drive_application_sha256:receipt.application}:{}),
    ...(curved?{turn_track:turnTrack,drive_application_sha256:receipt.drive_application_sha256,
      poster_vehicle:'forklift-2',poster_seek_s:shots.find(s=>s.view==='poster').seek_s}:{})};
  const summary=JSON.stringify(record,null,2)+'\n';
  await writeFile(join(base,'factory-run-capture.json'),summary);
  await writeFile(join(proof,'factory-run-capture.json'),summary);
  console.log(JSON.stringify({output:dest,duration,actual_frames:valid.length,bytes:(await stat(dest)).size,source_frames:scratch,marks:marks.map(m=>[m.name,m.video_s]),p95_ms:gaps[Math.floor(gaps.length*.95)]}));
});
