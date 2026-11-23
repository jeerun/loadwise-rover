// Exercise the shipped WebGL practice using a real browser, keyboard, pointer and touch events.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {setTimeout as sleep} from "node:timers/promises";
import {pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,html="submission/Drive-3D.html",out="results/driving-game"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python and a Chromium binary");
const sha=data=>createHash("sha256").update(data).digest("hex");
const artifact=await readFile(html);
assert.doesNotMatch(artifact.toString(),/data:image|<img\b|new\s+Image\s*\(|drawImage\s*\(|\.(?:jpg|jpeg|png|webp)\b/i);
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await resize(1280,800,false);
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`
    window.textureSources=[];const upload=WebGLRenderingContext.prototype.texImage2D;
    WebGLRenderingContext.prototype.texImage2D=function(...args){
      if(args.length===6)window.textureSources.push(args[5]?.constructor?.name);
      return upload.apply(this,args);
    };`});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  const current=()=>evaluate("drive3d.state()");
  await until(()=>evaluate("Boolean(window.drive3d) && drive3d.state().renderedFrames>2 && drive3d.state().yardTriangles>1000"),"Offline WebGL scene",16000);
  const has=async(fn,label,timeout=15000)=>until(async()=>{const s=await current();return fn(s)?s:null;},label,timeout);
  const press=(code,down)=>cdp("Input.dispatchKeyEvent",{type:down?"rawKeyDown":"keyUp",code,key:({Space:" ",ArrowUp:"ArrowUp",ArrowDown:"ArrowDown"})[code]||code.slice(-1).toLowerCase(),
    windowsVirtualKeyCode:code==="Space"?32:code==="ArrowUp"?38:code==="ArrowDown"?40:code.charCodeAt(code.length-1)});
  const key=async c=>{await press(c,true);await press(c,false);};
  const click=id=>evaluate("document.getElementById('"+id+"').click()");
  const screens={};
  async function snap(name){
    await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))");
    const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
    await writeFile(path.join(out,name+".png"),bytes);screens[name]=sha(bytes);
  }
  const initial=await current();assert.ok(initial.auto&&!initial.running&&initial.contacts===0&&initial.directionalShadows);
  await snap("chase");
  await click("start");await has(s=>s.x>.55,"Auto climbs");
  await key("KeyC");await has(s=>s.camera.mode==="Cockpit"&&s.x>2.50,"Cockpit approaching worker crossing");
  await snap("cockpit");
  await key("KeyC");const orbit=await has(s=>s.camera.mode==="Orbit","Orbit camera");
  await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x:560,y:360,button:"left",buttons:1,clickCount:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:720,y:324,buttons:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:720,y:324,button:"left",buttons:0});
  await cdp("Input.dispatchMouseEvent",{type:"mouseWheel",x:700,y:345,deltaX:0,deltaY:-125});
  await has(s=>Math.abs(s.camera.pan)>.5&&s.camera.distance<orbit.camera.distance,"Orbit drag and zoom");
  await snap("orbit");
  const delivered=await has(s=>s.delivered,"Auto delivery through both gates and two crossings",90000);
  assert.equal(delivered.checkpoint,4);assert.equal(delivered.contacts,0);assert.equal(delivered.peopleContacts,0);
  assert.ok(delivered.actionLog.some(k=>k==="left"||k==="right")&&delivered.actionLog.includes("brake"));
  assert.ok(delivered.maxY>.60&&delivered.minY<-.60&&delivered.maxStroke>.018&&delivered.minStroke<-.018);
  assert.ok(delivered.minPedestrianClearance>0&&Math.abs(delivered.x-11)<.25);
  const choose=mode=>evaluate("document.querySelector('[data-camera="+mode+"]').click()");
  async function drag(dx,dy,shift=false){
    const modifiers=shift?8:0;
    await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x:550,y:370,button:"left",buttons:1,clickCount:1,modifiers});
    await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:550+dx,y:370+dy,buttons:1,modifiers});
    await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:550+dx,y:370+dy,button:"left",buttons:0,modifiers});
    await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))");
  }
  await choose("Chase");await drag(61,49);
  await drag(-86,0,true);const left=await evaluate("drive3d.probeScene()");
  await drag(172,0,true);const right=await evaluate("drive3d.probeScene()");
  function featureShift(id){
    const a=left.features.find(f=>f.name===id),b=right.features.find(f=>f.name===id);
    return a?.visible_pixels&&b?.visible_pixels?b.u-a.u:null;
  }
  const candidates=["apron-bollard","warehouse-sign","dispatch-canopy"].map(name=>[name,featureShift(name)]).filter(row=>row[1]!==null);
  const doorShift=featureShift("door-lintel");
  const relative=Object.fromEntries(candidates.map(([name,delta])=>[name,delta-doorShift]));
  assert.ok(doorShift!==null&&candidates.length>=1&&Object.values(relative).some(v=>Math.abs(v)>1),JSON.stringify({left,right,relative}));
  await snap("dock-apron");
  // Forward with no steering hits the first solid, then backs away under independent control.
  await key("KeyR");await press("KeyW",true);
  const collision=await has(s=>!s.auto&&s.contacts>0,"Actual W drives into the A barrier");
  assert.equal(collision.lastContact,"Gate A");assert.equal(collision.checkpoint,0);
  await press("KeyW",false);await press("KeyS",true);
  const back=await has(s=>s.x<collision.x-.18&&s.speed<0,"Reverse from the stop");
  await press("KeyS",false);await press("Space",true);await has(s=>Math.abs(s.speed)<.015,"Service brake");await press("Space",false);
  // Steer deliberately into the marked left passage using normal binary controls.
  await key("KeyR");await press("KeyA",true);await press("KeyW",true);
  await has(s=>s.yaw>.46,"Manual left turn",10000);await press("KeyA",false);
  await has(s=>s.y>.66,"Left approach",10000);await press("KeyD",true);
  await has(s=>s.yaw<.12,"Countersteer",10000);await press("KeyD",false);
  const manualGate=await has(s=>s.checkpoint>=1,"Manual slalom first gate",8000);
  await press("KeyW",false);await press("Space",true);await has(s=>s.speed<.02,"Manual stop after first gate");await press("Space",false);
  assert.equal(manualGate.auto,false);assert.equal(manualGate.contacts,0);
  // Finish a separate, fully keyboard-driven delivery. This test driver observes the
  // displayed world and sends physical W/A/D/Space events only. The game stays manual.
  await key("KeyR");const held=new Set(),waypoints=[[0,0],[.35,0],[2.25,.96],[3.68,.96],[6.35,-.97],[7.70,-.97],[9.72,0],[11,0]];
  function aim(x){
    for(let i=1;i<waypoints.length;i++)if(x<=waypoints[i][0]){
      const [a,b]=waypoints[i-1],[c,d]=waypoints[i],q=Math.max(0,(x-a)/(c-a));
      return b+(d-b)*q*q*(3-2*q);
    }
    return 0;
  }
  async function keyboard(active) {
    for(const k of ["KeyW","KeyA","KeyD","Space"]){
      const next=active.includes(k);
      if(next!==held.has(k)){await press(k,next);if(next)held.add(k);else held.delete(k);}
    }
  }
  let keyboardFinish;
  const deadline=Date.now()+110000;
  while(Date.now()<deadline){
    const s=await current();
    if(s.delivered){keyboardFinish=s;break;}
    if(s.contacts>0)throw Error("Manual lane contact at "+JSON.stringify({x:s.x,y:s.y,hit:s.lastContact,person:s.peopleContacts}));
    const ahead=.62+.18*Math.abs(s.speed),target=aim(s.x+ahead);
    const yawError=Math.atan2(Math.sin(Math.atan2(target-s.y,ahead)-s.yaw),Math.cos(Math.atan2(target-s.y,ahead)-s.yaw));
    const desired=Math.atan(1.36*Math.sin(yawError)/Math.hypot(ahead,target-s.y));
    const active=[];
    if(desired>.035&&s.steer<desired+.018)active.push("KeyA");
    if(desired<-.035&&s.steer>desired-.018)active.push("KeyD");
    const waitFirst=s.x>3.65&&s.x<4.6&&s.people[0].y<1.95;
    const waitSecond=s.x>7.47&&s.x<8.43&&s.people[1].y<2.2;
    if(waitFirst||waitSecond||s.x>=10.88||s.speed>.87)active.push("Space");
    else if(s.speed<.77)active.push("KeyW");
    await keyboard(active);
    await sleep(28);
  }
  await keyboard([]);
  assert.ok(keyboardFinish?.delivered&&!keyboardFinish.auto&&keyboardFinish.contacts===0,"Manual keys should finish all gates and dock");
  await choose("Orbit");await drag(-47,17);await cdp("Input.dispatchMouseEvent",{type:"mouseWheel",x:650,y:355,deltaX:0,deltaY:-250});
  await snap("manual-close");
  await key("KeyR");assert.equal((await current()).contacts,0);
  await resize(390,844,true);await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:5});
  const xy=await evaluate("(()=>{const b=document.querySelector('[data-key=forward]').getBoundingClientRect();return{x:b.x+b.width/2,y:b.y+b.height/2}})()");
  await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});
  const touch=await has(s=>!s.auto&&s.x>.13&&s.speed>.2,"Touch pedal");
  await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  await snap("mobile");
  assert.equal(await evaluate("performance.getEntriesByType('resource').filter(e=>/^https?:/.test(e.name)).length"),0);
  assert.deepEqual(await evaluate("window.textureSources"),["HTMLCanvasElement"]);
  assert.deepEqual(await evaluate("performance.getEntriesByType('resource').filter(e=>e.initiatorType==='img').map(e=>e.name)"),[]);
  assert.deepEqual(exceptions,[]);
  const report={schema:"loadwise-driving-browser/2",browser:info.product,renderer:initial.glVersion,html_sha256:sha(artifact),
    offline:true,http_requests:0,image_requests:0,texture_sources:["HTMLCanvasElement (code-drawn signage and glazing)"],
    yard_triangles:initial.yardTriangles,static_shadow_map:initial.directionalShadows,
    doorway_parallax:{method:"GPU object IDs after a depth prepass; actual Shift-drag camera translation in metres, visible centroid changes in pixels",left,right,relative_to_door_px:relative},
    auto:{duration_sim_s:delivered.elapsed,contacts:delivered.contacts,pedestrian_contacts:delivered.peopleContacts,
      closest_pedestrian_m:delivered.minPedestrianClearance,checkpoints:delivered.checkpoint,actions:delivered.actionLog,
      max_left_m:delivered.maxY,max_right_m:delivered.minY,front_stroke_range_m:[delivered.minStroke,delivered.maxStroke]},
    manual:{first_collision_x_m:collision.x,contact:collision.lastContact,reverse_verified_at_x_m:back.x,
      left_gate_x_m:manualGate.x,left_gate_y_m:manualGate.y,manual_gate_contacts:manualGate.contacts,brake_and_reset:true,
      full_keyboard_delivery:{contacts:keyboardFinish.contacts,checkpoints:keyboardFinish.checkpoint,sim_s:keyboardFinish.elapsed,final_x_m:keyboardFinish.x,final_y_m:keyboardFinish.y}},
    input:{real_keys:["W","A","D","S","Space","C","R"],touch_x_m:touch.x,mouse_pan_and_zoom:true},screenshots:screens};
  await writeFile(path.join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report));
});
