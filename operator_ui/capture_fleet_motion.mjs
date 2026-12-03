// Capture the operator's actual browser window and its renderer clocks.
// See results/endurance-review/factory-square/usability/warehouse-motion/README.md.
import {withBrowser, until} from './chromium.mjs';
import {writeFile, mkdir, readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {setTimeout as sleep} from 'node:timers/promises';
const [py, chrome, html, out, ffmpeg, expectedHash, rateArg = '25'] = process.argv.slice(2);
assert.ok(py && chrome && html && out && ffmpeg && /^[0-9a-f]{64}$/.test(expectedHash),
  'Usage: node operator_ui/capture_fleet_motion.mjs <python> <chrome> <page> <output-dir> <ffmpeg> <page-sha256> [25|60]');
const fps = Number(rateArg);
assert.ok([25, 60].includes(fps), 'The matched run uses 25 fps. The presentation cut uses 60 fps.');
const sha=b=>createHash('sha256').update(b).digest('hex');
const path = resolve(html);
const dir = resolve(out);
await mkdir(dir,{recursive:true});
const results={schema:'loadwise-fleet-motion-appearance/1',html_sha256:sha(await readFile(path)),browser_viewport:[1600,1000],actions:[],frames:{},metrics:{},job_samples:[]};
assert.equal(results.html_sha256,expectedHash);
await withBrowser(py,chrome,async({cdp,evaluate,info,exceptions,logs,onEvent})=>{
 results.browser=info.product;
 const errors = [];
 onEvent('Runtime.consoleAPICalled', event => {
   if (event.type === 'error') errors.push(event.args.map(arg => arg.description || arg.value).join(' '));
 });
 await cdp('Log.enable');
 const ev=(func,...args)=>evaluate('('+func.toString()+')('+args.map(arg=>JSON.stringify(arg)).join(',')+')');
 await cdp('Emulation.setDeviceMetricsOverride',{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
 await cdp('Page.navigate',{url:pathToFileURL(path).href});
 await until(()=>evaluate("!!window.fleetVehicleCameraScene && !!document.querySelector('#fleetCameras[data-ready=true]') && !deliverySend.disabled && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),'fleet ready',60000);
 results.gpu=await ev(()=>{const canvas=document.getElementById('world'),gl=canvas.getContext('webgl2')||canvas.getContext('webgl');
  if(!gl)return {api:'unavailable'};
  const ext=gl.getExtension('WEBGL_debug_renderer_info');
  return {api:gl.getParameter(gl.VERSION),vendor:gl.getParameter(ext?.UNMASKED_VENDOR_WEBGL||gl.VENDOR),
    renderer:gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL||gl.RENDERER),unmasked:Boolean(ext)};
 });
 const settle=()=>evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))");
 const mouse=async(type,x,y,other={})=>cdp('Input.dispatchMouseEvent',{type,x,y,...other});
 async function press(selector) {
   const point = await ev(selector => {
     const node = document.querySelector(selector);
     if (!node || node.disabled) return null;
     const before = node.getBoundingClientRect();
     if (before.bottom > innerHeight || before.top < 0) node.scrollIntoView({block: 'center', behavior: 'instant'});
     const box = node.getBoundingClientRect();
     const x = box.x + box.width / 2, y = box.y + box.height / 2;
     return node.contains(document.elementFromPoint(x, y)) ? {x, y} : null;
   }, selector);
   assert.ok(point, 'Reachable control ' + selector);
   await mouse('mousePressed', point.x, point.y, {button: 'left', buttons: 1, clickCount: 1});
   await mouse('mouseReleased', point.x, point.y, {button: 'left', clickCount: 1});
   await settle();
   results.actions.push(selector);
 }
 async function drag(x, y, dx, dy, orbit = false) {
   const button = orbit ? 'right' : 'left', buttons = orbit ? 2 : 1;
   await mouse('mouseMoved', x, y);
   await mouse('mousePressed', x, y, {button, buttons, clickCount: 1});
   await mouse('mouseMoved', x + dx, y + dy, {button, buttons});
   await mouse('mouseReleased', x + dx, y + dy, {button, clickCount: 1});
   await settle();
 }
 async function aim(id) {
   const target = await ev(id => {
     const map = document.getElementById('map');
     const pin = document.querySelector('#fleetLayer [data-fleet-actor="' + id + '"]');
     const rect = map.getBoundingClientRect();
     return {x: rect.x + map.clientWidth / 2, y: rect.y + map.clientHeight / 2,
       dx: map.clientWidth / 2 - parseFloat(pin.style.left), dy: map.clientHeight / 2 - parseFloat(pin.style.top)};
   }, id);
   await drag(target.x, target.y, target.dx, target.dy);
   results.actions.push({center: id, dx: target.dx, dy: target.dy});
   return {x: target.x, y: target.y};
 }
 async function shot(name, selector) {
   const clip = await ev(selector => {
     const box = document.querySelector(selector).getBoundingClientRect();
     return {x: box.x + scrollX, y: box.y + scrollY, width: box.width, height: box.height, scale: 1};
   }, selector);
   assert.ok(clip.width > 300 && clip.height > 200);
   const {data} = await cdp('Page.captureScreenshot', {format:'jpeg', quality:94, clip, captureBeyondViewport:false});
   const file = name + '.jpg', bytes = Buffer.from(data, 'base64');
   await writeFile(join(dir, file), bytes);
   const facts = await ev(selector => {
     const map = squareInspection(), fleet = squareFleetInspection();
     const actor = fleet.vehicles.find(vehicle => vehicle.id === 'forklift');
     const canvas = document.getElementById('fleetCameraPicture');
     const sample = selector === '#fleetCameraPicture' ? JSON.parse(canvas.dataset.cameraSample) : null;
     return {station:actor.station, state:actor.state, xy:actor.xy, heading_rad:actor.heading_rad, kind:actor.kind,
       carrying:actor.cargo_aboard?.cargo_id || null, rendered:fleet.rendered_bodies[actor.id],
       camera:map.camera, rotation:map.cameraQuaternion, orthographic:map.orthographic, projection:map.mode,
       front:sample && {eye_m:sample.eye_m, forward:sample.forward, local_mount_m:sample.local_mount_m, pitch_rad:sample.pitch_rad},
       time_s:fleet.time_s, seq:actor.seq ?? null, run_id:actor.run_id ?? null};
   }, selector);
   results.frames[name] = {file, sha256: sha(bytes), clip, facts};
 }
 const cameraReady=()=>until(()=>evaluate("fleetCameraPicture.dataset.cameraStatus==='ready' && JSON.parse(fleetCameraPicture.dataset.cameraSample).vehicle==='forklift'").catch(()=>false),'onboard drawn',12000);
 // Count completed map draws and newly delivered front-camera samples, independently of the encoder.
 async function perf(label, onboard = false) {
   const measured = await ev(onboard => new Promise(resolve => {
     const begin = performance.now(), rafGaps = [], paints = [], cameraFrames = [];
     const observe = window.observeFleetMapCanvas;
     if (!onboard && observe) window.observeFleetMapCanvas = function (...args) {
       const result = observe.apply(this, args);
       if (args[0]?.id === 'world') paints.push(performance.now());
       return result;
     };
     let last = begin, previousId = null;
     function percentile(samples, p) {
       return [...samples].sort((a, b) => a - b)[Math.floor(samples.length * p)];
     }
     function gaps(stamps) { return stamps.slice(1).map((time, i) => time - stamps[i]); }
     function frame(now) {
       if (now > last) rafGaps.push(now - last);
       last = now;
       if (onboard) {
         const canvas = document.getElementById('fleetCameraPicture');
         if (canvas?.dataset.cameraStatus === 'ready' && canvas.dataset.cameraSample) {
           const id = JSON.parse(canvas.dataset.cameraSample).frame;
           if (id !== previousId) { cameraFrames.push(now); previousId = id; }
         }
       }
       if (now - begin < 2800) { requestAnimationFrame(frame); return; }
       const wall = (now - begin) / 1000;
       const stats = {wall_s: wall, raf_count: rafGaps.length, raf_fps: rafGaps.length / wall,
         raf_median_ms: percentile(rafGaps, .5), raf_p95_ms: percentile(rafGaps, .95)};
       if (!onboard && observe) window.observeFleetMapCanvas = observe;
       if (paints.length > 1) {
         const gap = gaps(paints);
         stats.map_paint_count = paints.length;
         stats.map_paint_fps = 1000 * (paints.length - 1) / (paints.at(-1) - paints[0]);
         stats.map_median_gap_ms = percentile(gap, .5);
         stats.map_p95_gap_ms = percentile(gap, .95);
       }
       if (cameraFrames.length > 1) {
         stats.front_frames = cameraFrames.length;
         stats.front_interval_s = (cameraFrames.at(-1) - cameraFrames[0]) / 1000;
         stats.front_observed_fps = (cameraFrames.length - 1) / stats.front_interval_s;
         stats.front_p95_ms = percentile(gaps(cameraFrames), .95);
       }
       resolve(stats);
     }
     requestAnimationFrame(frame);
   }), onboard);
   assert.ok((onboard ? measured.front_frames : measured.map_paint_count) > 5, 'Renderer stopped drawing');
   results.metrics[label] = measured;
 }
 const sim=async(label)=>{
  const f=await ev(()=>{const s=squareFleetInspection(),a=s.vehicles.find(v=>v.id==='forklift'),rig=s.rendered_bodies.forklift;
   const c=document.getElementById('fleetCameraPicture'),p=c?.dataset.cameraSample;
   return {sim_s:s.time_s,rate:s.rate,paused:s.paused,state:a.state,xy:a.xy,heading_rad:a.heading_rad,mast_z_m:rig.fork_link_z_m,
    cargo_visible:rig.load_visible,mass_kg:a.handling?.mass_kg??a.cargo_aboard?.mass_kg??null,handling_progress:a.handling?.progress??null,seq:a.seq,run:a.run_id,authority:a.authority,
    camera_vehicle:document.getElementById('fleetCameras').dataset.vehicle,front_sample:p?JSON.parse(p):null};});
  if(!f.camera_vehicle)delete f.front_sample;results.job_samples.push({label,...f});return f;
 };
 await press('#mapSizeToggle');await settle();
 const center = await aim('forklift');
 await drag(center.x, center.y, -330, -35, true);
 results.actions.push({orbit:[-330,-35]});
 for(let i=0;i<10;i++)await press('#mapZoomIn');
 await shot('packing-parked','#world');
 await press('#fleetCameraBrowse');await cameraReady();await shot('packing-front','#fleetCameraPicture');
 // Inspect one real lens draw while the parked truck is being viewed. The callback
 // restores itself before the cadence measurement starts.
 results.optics = await ev(() => new Promise((resolve, reject) => {
   const {world, rigs, reg} = fleetVehicleCameraScene();
   const previous = world.onBeforeRender;
   const timer = setTimeout(() => { world.onBeforeRender = previous; reject(Error('Onboard scene was not rendered')); }, 5000);
   world.onBeforeRender = function(renderer, scene, camera, ...rest) {
     previous.call(this, renderer, scene, camera, ...rest);
     if (!camera.isPerspectiveCamera) return;
     clearTimeout(timer);
     world.onBeforeRender = previous;
     const shades = [...rigs].filter(([, rig]) => rig.getObjectByName('Tire contact shade')).map(([id]) => id);
     const ceiling = reg.packingCeiling;
     resolve({horizontal_fov_deg: 360/Math.PI*Math.atan(Math.tan(camera.fov*Math.PI/360)*camera.aspect),
       vertical_fov_deg: camera.fov, aspect: camera.aspect, tire_shades:shades,
       roof_in_front_draw:ceiling ? ceiling.visible : null});
   };
 }));
 const rawFront=await ev(()=>{const e=fleetCameraPicture;return {buffer:[e.width,e.height],display:[e.clientWidth,e.clientHeight]};});
 results.front_resolution=rawFront;
 await perf('front_parked',true);await press('#fleetCameraBack');
 results.optics.roof_after_return = await ev(() => fleetVehicleCameraScene().reg.packingCeiling?.visible ?? null);
 // Leave the unmodified fleet scheduler at normal speed. The dispatch is the same physical action as a user clicking Send delivery.
 await press('#mapSizeToggle');await press('#deliverySend');await press('#mapSizeToggle');await settle();
 const received=await sim('pickup started');
 assert.equal(received.seq,99);assert.equal(received.state,'Lifting');assert.equal(received.authority,'RECORDED_QNX');assert.equal(received.rate,1);
 const compositor=[];
 const stop=onEvent('Page.screencastFrame',f=>{cdp('Page.screencastFrameAck',{sessionId:f.sessionId}).catch(()=>{});compositor.push({time:f.metadata.timestamp,data:f.data});});
 await cdp('Page.startScreencast',{format:'jpeg',quality:86,maxWidth:1600,maxHeight:1000,everyNthFrame:fps === 25 ? 2 : 1});
 await until(()=>compositor.length>0,'first compositor frame');
 const begin=performance.now(),mark=seconds=>sleep(Math.max(0,seconds*1000-(performance.now()-begin)));
 await mark(1.2);await sim('lifting');
 await mark(2.7);await sim('toward travel height');
 const mapPerf=perf('map_lifting_and_departing_while_recording');
 await until(async()=> (await ev(()=>squareFleetInspection().vehicles.find(v=>v.id==='forklift').state))==='Moving','travel');
 await sim('travel started');
 await shot('moving-pallet','#world');
 await mapPerf;await sim('leaving pickup');
 await press('#fleetCameraPreviews [data-camera-preview="forklift"]');await cameraReady();
 const windowStart=await sim('opened front camera');
 await shot('moving-front','#fleetCameraPicture');
 await perf('front_moving_while_recording',true);
 await sim('moving front camera');
 await mark(13.2);await sim('moving through packing aisle');
 await mark(15);await cdp('Page.stopScreencast');stop();
 const end=await sim('end of cut');
 assert.equal(end.rate,1);assert.equal(end.paused,false);assert.equal(end.seq,99);
 const dist=Math.hypot(end.xy[0]-windowStart.xy[0],end.xy[1]-windowStart.xy[1]);
 assert.ok(dist>2,'A real moving vehicle is required');
 assert.ok(results.job_samples.some(s=>s.handling_progress>0&&s.handling_progress<1&&s.mass_kg===33));
 results.observed_front_displacement_m=dist;assert.deepEqual(exceptions,[]);
 results.errors = {javascript:[...exceptions], console:errors, webgl:logs.filter(entry =>
   entry.level === 'error' && /webgl|shader|three\.js/i.test(entry.text)).map(entry=>entry.text)};
 assert.deepEqual(results.errors, {javascript:[], console:[], webgl:[]});
 const stamps=compositor.map(f=>f.time-compositor[0].time),duration=stamps.at(-1)+1/fps;
 assert.ok(duration>12&&duration<20,'cut length: '+duration);
 const outFile=join(dir,'packing-motion.mp4');
 const encode=spawn(ffmpeg,['-y','-v','error','-f','image2pipe','-vcodec','mjpeg','-framerate',String(fps),'-i','pipe:0','-an','-c:v','libx264','-preset','veryfast','-threads','4','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',outFile],{stdio:['pipe','ignore','inherit'],windowsHide:true});
 const closed=once(encode,'close');let index=0,encoded=0;
 const presented = new Set();
 for(;encoded<Math.ceil(fps*duration);encoded++){
   while(index+1<compositor.length && stamps[index+1]<=encoded/fps)++index;
   presented.add(index);
   if(!encode.stdin.write(Buffer.from(compositor[index].data,'base64')))await once(encode.stdin,'drain');
 }
 encode.stdin.end();assert.equal((await closed)[0],0);
 const movie=await readFile(outFile);results.movie={file:'packing-motion.mp4',sha256:sha(movie),bytes:movie.length,codec:'H.264',fps,frames:encoded,
 duration_s:encoded/fps,observed_compositor_s:duration,captured_compositor_frames:stamps.length,distinct_compositor_frames_used:presented.size};
 results.scope='Browser kinematics of FL1 on the existing route with a modeled 33 kg pallet. QNX route admission is the archived reply, not a new guest run. Frame cadence is observed in this Chrome instance. Encoding resamples actual compositor images on their capture timestamps.';
 await writeFile(join(dir,'measurements.json'),JSON.stringify(results,null,2)+'\n');
 console.log(JSON.stringify({html:results.html_sha256,job:results.job_samples.map(s=>[s.state,s.sim_s,s.mast_z_m]),metrics:results.metrics,movie:results.movie,front:rawFront,distance:dist}));
});
