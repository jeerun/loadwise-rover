// Film the shipped practice yard via normal camera, pointer, and keyboard controls.
// Capture paces the browser's animation callbacks. The game still advances its own 120 Hz model.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,out,expected,source="submission/Drive-3D.html"]=process.argv.slice(2);
if(!expected)throw Error("Pass Python, Chrome, a fresh capture folder, and a frozen HTML SHA-256 (or --rehearse).");
const hash=b=>createHash("sha256").update(b).digest("hex");
const html=await readFile(source),htmlHash=hash(html),rehearsal=expected==="--rehearse",fps=12;
if(!rehearsal)assert.equal(expected,htmlHash,"The recording requires the frozen playable build");
const sourceText=html.toString("utf8"),vendor=sourceText.match(/<script id="three-r160">([\s\S]*?)<\/script>/);
if(vendor)assert.equal(hash(vendor[1]),"170c6789f43217c96b3170f4b42fafe135de7f7cd48497a4218f9757ee1d49fa");
const rasterImages=sourceText.replace(vendor?.[0]||"","").match(/data:image\/(?:jpeg|png|webp|avif|gif|bmp)[;,]/gi)||[];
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
  const transferCarts=Array.isArray(start.carts),movingTraffic=s=>s.carts||s.people,trafficContacts=s=>s.cartContacts??s.peopleContacts;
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
      delivered:s.delivered,contacts:s.contacts,[transferCarts?"cart_contacts":"pedestrian_contacts"]:trafficContacts(s),auto:s.auto});
    capture.scenes.push({seconds,caption,frames});
    capture.clip_index.push({source,kind:"playable-browser-controls",view:samples[0].view,camera:samples[0].camera.mode,
      ...(samples[0].forkOpen?{decision_comparison:{source:samples[0].fork.source,start_s:samples[0].fork.start_s,
        branches:[...new Set(samples.map(s=>s.fork.branch))],preview_time_range_s:[Math.min(...samples.map(s=>s.fork.time_s)),Math.max(...samples.map(s=>s.fork.time_s))],
        assisted_contacts:samples[0].fork.assistContacts,route_only_contacts:samples[0].fork.routeContacts}}:{}),
      first_camera_eye_m:samples[0].camera.eye,last_camera_eye_m:samples.at(-1).camera.eye,first:summary(samples[0]),
      last:summary(samples.at(-1)),min_speed_mps:Math.min(...samples.map(s=>s.speed)),max_speed_mps:Math.max(...samples.map(s=>s.speed)),
      observed_actions:[...new Set(samples.map(s=>s.action))],min_axle_stroke_m:Math.min(...samples.map(s=>s.frontStroke)),
      max_axle_stroke_m:Math.max(...samples.map(s=>s.frontStroke))});
    return samples;
  }
  const orbit=await shot(2,"Transfer Yard. The loaded four-wheel rover must pass two crossings and stop in the docking bay.",
    async()=>{await click('[data-camera="Orbit"]');await mouse("mouseMoved",720,305);await mouse("mousePressed",720,305,{button:"left",buttons:1});
      events.push({frame:states.length,drag:"orbit",from:[720,305],to:[500,287]});},
    async i=>{if(i<20)await mouse("mouseMoved",720-220*(i+1)/20,305-18*(i+1)/20,{button:"left",buttons:1});
      if(i===20)await mouse("mouseReleased",500,287,{button:"left",buttons:0});});
  assert.equal(orbit.at(-1).camera.mode,"Orbit");assert.ok(Math.abs(orbit.at(-1).camera.pan)>.8);
  await shot(2,"Start delivery. The first barrier leaves a passage on the left.",
    async()=>{await click('[data-camera="Chase"]');await click("#start");});
  const approach=await shot(1.5,"The plan view follows the same vehicle as it approaches the first crossing.",
    async()=>click("#view-plan"));
  assert.equal(approach[0].view,"plan");
  let slider;
  const compared=await shot(6,"Pause here. Two copies of the same situation follow different policies for eight seconds.",
    async()=>{await click("#compare");
      slider=await evaluate("(()=>{const r=document.querySelector('#fork-slider').getBoundingClientRect();return [r.x+7,r.right-7,r.y+r.height/2]})()");
      await mouse("mousePressed",slider[0],slider[2],{button:"left",buttons:1,clickCount:1});
      events.push({frame:states.length,drag:"decision preview",from_s:0,to_s:8});
    },async i=>{
      if(i<39)await mouse("mouseMoved",slider[0]+(slider[1]-slider[0])*i/38,slider[2],{button:"left",buttons:1});
      if(i===39)await mouse("mouseReleased",slider[1],slider[2],{button:"left",buttons:0});
      if(i===43)await click('[data-branch="route"]');
    });
  const decision=compared[0].fork;
  assert.ok(compared.every(s=>s.forkOpen&&s.elapsed===approach.at(-1).elapsed&&s.x===approach.at(-1).x));
  assert.equal(decision.source,"live");assert.equal(decision.assistContacts,0);assert.ok(decision.routeContacts>0);
  assert.equal(compared.at(-1).fork.branch,"route");
  assert.ok(Math.min(...compared.map(s=>s.fork.time_s))<.4 && Math.max(...compared.map(s=>s.fork.time_s))>7.6);
  const plan=await shot(5,"The route-only preview made contact. Resume the original assisted drive and watch the crossing from above.",
    async()=>click("#resume-fork"));
  assert.ok(plan.every(s=>s.view==="plan"&&!s.forkOpen));assert.ok(plan.some(s=>s.action==="brake"));
  const cockpit=await shot(5,transferCarts?"Return to the front camera as the second transfer shuttle reverses.":"Return to the cab as the next worker enters the route. The driver checks the forecast again.",
    async()=>{await click("#view-3d");await click('[data-camera="Cockpit"]');});
  assert.equal(cockpit[0].camera.mode,"Cockpit");assert.ok(cockpit.some(s=>movingTraffic(s).some(p=>p.visible)));
  const dock=await shot(transferCarts?6.5:6,"The rover returns to center and settles inside the marked dock. The run recorded zero contacts.",
    async()=>click('[data-camera="Chase"]'));
  assert.equal(dock.at(-1).delivered,true);assert.equal(dock.at(-1).contacts,0);assert.equal(trafficContacts(dock.at(-1)),0);
  const manual=await shot(5,"Reset and drive by hand. W accelerates, A and D steer, and Space brakes.",
    async()=>{await click("#reset");await click("#yard");await key("KeyW",true);},
    async i=>{if(i===7)await key("KeyA",true);if(i===13){await key("KeyA",false);await key("KeyD",true);}
      if(i===20)await key("KeyD",false);if(i===26){await key("KeyW",false);await key("Space",true);}
      if(i===40)await key("Space",false);});
  assert.ok(manual.every(s=>!s.auto));assert.ok(Math.max(...manual.map(s=>s.speed))>.7);
  assert.ok(Math.max(...manual.map(s=>s.steer))>.2&&Math.min(...manual.map(s=>s.steer))<-.2);
  assert.ok(Math.abs(manual[40].speed)<.015);assert.equal(trafficContacts(manual.at(-1)),0);
  assert.deepEqual(exceptions,[]);capture.browser=info.product;capture.evidence.gl=start.glVersion;
  capture.evidence.http_requests=await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length");
  assert.equal(capture.evidence.http_requests,0);capture.evidence.frames_observed=states.length;
});
await writeFile(path.join(out,"capture.json"),JSON.stringify(capture,null,2)+"\n");
console.log(JSON.stringify({html_sha256:htmlHash,frames:states.length,scenes:capture.scenes.map(s=>s.seconds),rehearsal}));
