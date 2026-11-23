// Film the shipped practice yard via normal camera, pointer, and keyboard controls.
// Capture paces the browser's animation callbacks. The game still advances its own 120 Hz model.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,out,expected]=process.argv.slice(2);
if(!expected)throw Error("Pass Python, Chrome, a fresh capture folder, and a frozen HTML SHA-256 (or --rehearse).");
const source="submission/Drive-3D.html",hash=b=>createHash("sha256").update(b).digest("hex");
const html=await readFile(source),htmlHash=hash(html),rehearsal=expected==="--rehearse",fps=12;
if(!rehearsal)assert.equal(expected,htmlHash,"The recording requires the frozen playable build");
const rasterImages=html.toString("utf8").match(/data:image\/(?:jpeg|png|webp|avif|gif|bmp)[;,]/gi)||[];
assert.equal(rasterImages.length,0,"The filmed yard must use the geometry-only renderer");
await mkdir(out,{recursive:false});
const capture={scenes:[],clip_index:[],evidence:{source,html_sha256:htmlHash,offline:true,
  embedded_raster_images:rasterImages.length,
  capture_fps:fps,physics_owner:"Browser practice yard",clock:"One browser animation callback every 1/12 s. The game performs all fixed-step updates.",
  input_log:[],rehearsal}},states=[];
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`(() => {
    const work=new Map();let id=0,t=100;
    window.requestAnimationFrame=fn=>{work.set(++id,fn);return id;};
    window.cancelAnimationFrame=key=>work.delete(key);
    Object.defineProperty(performance,"now",{value:()=>t});
    window.advanceCameraClock=()=>{t+=1000/12;const callbacks=[...work.values()];work.clear();for(const fn of callbacks)fn(t);return callbacks.length;};
  })();`});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(source)).href});
  await until(()=>evaluate("Boolean(window.drive3d?.state)"),"practice game",20000);
  assert.equal(await evaluate("navigator.onLine"),false);
  const advance=()=>evaluate("advanceCameraClock();drive3d.state()");
  const start=await advance();assert.match(start.glVersion,/WebGL/);
  const events=capture.evidence.input_log;
  async function mouse(type,x,y,extra={}){
    await cdp("Input.dispatchMouseEvent",{type,x,y,...extra});
  }
  async function click(query){
    const target=await evaluate(`(()=>{const a=document.querySelector(${JSON.stringify(query)}).getBoundingClientRect();return [a.x+a.width/2,a.y+a.height/2]})()`);
    await mouse("mouseMoved",...target);await mouse("mousePressed",...target,{button:"left",buttons:1,clickCount:1});
    await mouse("mouseReleased",...target,{button:"left",buttons:0,clickCount:1});
    events.push({frame:states.length,click:query});
  }
  async function key(code,on){
    const name={KeyW:"w",KeyA:"a",KeyD:"d",Space:" "}[code];
    await cdp("Input.dispatchKeyEvent",{type:on?"rawKeyDown":"keyUp",key:name,code,windowsVirtualKeyCode:name===" "?32:name.toUpperCase().charCodeAt(0)});
    events.push({frame:states.length,code,pressed:on});
  }
  async function shot(seconds,caption,before,sequence){
    await before();const frames=[],samples=[],scene=capture.scenes.length;
    for(let i=0;i<seconds*fps;i++){
      if(sequence)await sequence(i);
      const s=await advance();states.push(s);samples.push(s);
      if(!rehearsal||i===Math.floor(seconds*fps/2)){
        const name="s"+scene+"-"+String(i).padStart(3,"0")+".jpg";
        const img=await cdp("Page.captureScreenshot",{format:"jpeg",quality:91});
        await writeFile(path.join(out,name),Buffer.from(img.data,"base64"));frames.push(name);
      }
    }
    const summary=s=>({x_m:s.x,y_m:s.y,yaw_rad:s.yaw,elapsed_s:s.elapsed,speed_mps:s.speed,checkpoints:s.checkpoint,
      delivered:s.delivered,contacts:s.contacts,pedestrian_contacts:s.peopleContacts,auto:s.auto});
    capture.scenes.push({seconds,caption,frames});
    capture.clip_index.push({source,kind:"playable-browser-controls",camera:samples[0].camera.mode,
      first_camera_eye_m:samples[0].camera.eye,last_camera_eye_m:samples.at(-1).camera.eye,first:summary(samples[0]),
      last:summary(samples.at(-1)),min_speed_mps:Math.min(...samples.map(s=>s.speed)),max_speed_mps:Math.max(...samples.map(s=>s.speed)),
      observed_actions:[...new Set(samples.map(s=>s.action))],min_axle_stroke_m:Math.min(...samples.map(s=>s.frontStroke)),
      max_axle_stroke_m:Math.max(...samples.map(s=>s.frontStroke))});
    return samples;
  }
  const orbit=await shot(4,"Transfer Yard runs in the browser. Drag the orbit camera to inspect the secured load and its front and rear wheel supports.",
    async()=>{await click('[data-camera="Orbit"]');await mouse("mouseMoved",720,305);await mouse("mousePressed",720,305,{button:"left",buttons:1});
      events.push({frame:states.length,drag:"orbit",from:[720,305],to:[500,287]});},
    async i=>{if(i<36)await mouse("mouseMoved",720-220*(i+1)/36,305-18*(i+1)/36,{button:"left",buttons:1});
      if(i===36)await mouse("mouseReleased",500,287,{button:"left",buttons:0});});
  assert.equal(orbit.at(-1).camera.mode,"Orbit");assert.ok(Math.abs(orbit.at(-1).camera.pan)>.8);
  const cockpit=await shot(7,"Start auto delivery and switch to the cockpit. The picker approaches the first crossing and the vehicle yields.",
    async()=>{await click('[data-camera="Cockpit"]');await click("#start");});
  assert.equal(cockpit[0].camera.mode,"Cockpit");assert.ok(cockpit.some(s=>s.action==="brake"&&s.conflictId));
  assert.ok(cockpit.some(s=>s.people.some(p=>p.visible)));
  const chase=await shot(7,"Chase view shows the vehicle clearing the next gate and responding to the second pedestrian crossing.",
    async()=>click('[data-camera="Chase"]'));
  assert.equal(chase.at(-1).camera.mode,"Chase");assert.ok(chase.some(s=>s.action==="brake"&&s.conflictId));
  const dock=await shot(6,"The vehicle returns to the center line and settles inside the marked dock. Check the contact count at delivery.",
    async()=>{});
  assert.equal(dock.at(-1).delivered,true);assert.equal(dock.at(-1).contacts,0);assert.equal(dock.at(-1).peopleContacts,0);
  const manual=await shot(6,"A fresh run under manual control. W accelerates, A and D steer, and Space applies the service brake.",
    async()=>{await click("#reset");await click("#yard");await key("KeyW",true);},
    async i=>{if(i===7)await key("KeyA",true);if(i===13){await key("KeyA",false);await key("KeyD",true);}
      if(i===20)await key("KeyD",false);if(i===26){await key("KeyW",false);await key("Space",true);}
      if(i===40)await key("Space",false);});
  assert.ok(manual.every(s=>!s.auto));assert.ok(Math.max(...manual.map(s=>s.speed))>.7);
  assert.ok(Math.max(...manual.map(s=>s.steer))>.2&&Math.min(...manual.map(s=>s.steer))<-.2);
  assert.ok(Math.abs(manual[40].speed)<.015);assert.equal(manual.at(-1).peopleContacts,0);
  assert.deepEqual(exceptions,[]);capture.browser=info.product;capture.evidence.gl=start.glVersion;
  capture.evidence.http_requests=await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length");
  assert.equal(capture.evidence.http_requests,0);capture.evidence.frames_observed=states.length;
});
await writeFile(path.join(out,"capture.json"),JSON.stringify(capture,null,2)+"\n");
console.log(JSON.stringify({html_sha256:htmlHash,frames:states.length,scenes:capture.scenes.map(s=>s.seconds),rehearsal}));
