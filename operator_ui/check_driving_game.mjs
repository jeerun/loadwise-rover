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
const text=artifact.toString(),vendor=text.match(/<script id="three-r160">([\s\S]*?)<\/script>/);
assert.ok(vendor);assert.equal(sha(vendor[1]),"170c6789f43217c96b3170f4b42fafe135de7f7cd48497a4218f9757ee1d49fa");
assert.doesNotMatch(text.replace(vendor[0],""),/data:image|<img\b|new\s+Image\s*\(|drawImage\s*\(|\.(?:jpg|jpeg|png|webp)\b/i);
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await resize(1280,800,false);
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`
    window.textureSources=[];
    for(const proto of [WebGLRenderingContext.prototype,WebGL2RenderingContext.prototype]){
      for(const key of ["texImage2D","texSubImage2D"]){
        const upload=proto[key];proto[key]=function(...args){
          const type=args.at(-1)?.constructor?.name;
          if(["HTMLCanvasElement","HTMLImageElement","ImageBitmap","HTMLVideoElement","OffscreenCanvas"].includes(type))
            window.textureSources.push(type);
          return upload.apply(this,args);
        };
      }
    }`});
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
  await resize(1920,1080,false);
  await evaluate("document.querySelector('[data-camera=Detail]').click()");
  await snap("inspection-hd");
  const fullHD=await current();
  assert.ok(fullHD.camera.mode==="Detail" && fullHD.renderBuffer[0]>=1920 && fullHD.guardTriangles>40 && fullHD.elapsed===0);
  assert.match(fullHD.graphicsPipeline,/articulated USD chassis/);
  assert.equal(fullHD.vehicleArt.links,9);assert.ok(fullHD.vehicleArt.meshBatches>25&&fullHD.vehicleArt.warehouseInstances>1000);
  assert.ok(Math.abs(fullHD.vehicleArt.trafficBumperRadiusM-fullHD.vehicleArt.trafficMeshRadiusM)<.00001,
    "The instantiated crossing shuttle mesh must fit its 210 mm contact radius");
  await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x:710,y:445,button:"left",buttons:1,clickCount:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:924,y:460,buttons:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:924,y:460,button:"left",buttons:0});
  await cdp("Input.dispatchMouseEvent",{type:"mouseWheel",x:720,y:448,deltaX:0,deltaY:-200});
  await snap("vehicle-hd");const hero=await current();assert.ok(hero.camera.distance<1.5&&hero.simulationSteps===fullHD.simulationSteps);
  await evaluate("document.querySelector('[data-camera=Chase]').click()");
  await resize(1280,800,false);
  await click("start");await has(s=>s.x>.55,"Auto climbs");
  await key("KeyC");await has(s=>s.camera.mode==="Cockpit"&&s.x>2.50,"Cockpit approaching cart crossing");
  await snap("cockpit");
  await key("KeyC");const orbit=await has(s=>s.camera.mode==="Orbit","Orbit camera");
  await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x:560,y:360,button:"left",buttons:1,clickCount:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:720,y:324,buttons:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:720,y:324,button:"left",buttons:0});
  await cdp("Input.dispatchMouseEvent",{type:"mouseWheel",x:700,y:345,deltaX:0,deltaY:-125});
  await has(s=>Math.abs(s.camera.pan)>.5&&s.camera.distance<orbit.camera.distance,"Orbit drag and zoom");
  await snap("orbit");
  const physical=s=>[s.x,s.y,s.yaw,s.speed,s.steer,s.elapsed,s.simulationSteps,s.checkpoint,s.contacts,s.carts,s.frontStroke,s.rearStroke];
  // Both state reads occur in the actual click task, so no intervening animation frame can disguise a reset.
  const switchView=id=>evaluate("(()=>{const before=drive3d.state();document.getElementById('"+id+"').click();return [before,drive3d.state()]})()");
  const [sceneToPlan,livePlan]=await switchView("view-plan");
  assert.equal(livePlan.view,"plan");assert.equal(livePlan.running,true);assert.deepEqual(physical(sceneToPlan),physical(livePlan));
  const [planToScene,backInScene]=await switchView("view-3d");
  assert.deepEqual(physical(planToScene),physical(backInScene));assert.deepEqual(backInScene.camera,planToScene.camera);
  await click("view-plan");
  await has(s=>s.actionLog.length>1&&s.x>3,"Live Plan drives into the first crossing");
  await snap("plan");
  const [source,open]=await switchView("compare");
  assert.ok(open.forkOpen&&!open.running);assert.deepEqual(physical(open),physical(source));
  await key("KeyW");await key("KeyD");await sleep(230);
  const encounter=id=>evaluate("(()=>{const s=document.getElementById('fork-source');s.value='"+id+"';s.dispatchEvent(new Event('change'));return drive3d.state()})()");
  const shuttle=await encounter("shuttle");await evaluate("document.querySelector('[data-branch=route]').click()");
  await evaluate("(()=>{const s=document.getElementById('fork-slider');s.value='1.8';s.dispatchEvent(new Event('input'))})()");
  await snap("fork");
  const returner=await encounter("returner");assert.equal(returner.fork.routeContacts,0);
  assert.equal(shuttle.fork.assistContacts,0);assert.equal(shuttle.fork.routeContacts,1);assert.equal(returner.fork.assistContacts,0);
  const [locked,resumed]=await switchView("resume-fork");
  assert.deepEqual(physical(locked),physical(source));assert.deepEqual(physical(resumed),physical(source));
  assert.ok(resumed.running&&!resumed.forkOpen&&resumed.view==="plan");assert.deepEqual(resumed.camera,source.camera);
  await has(s=>s.elapsed>source.elapsed+.15,"Finite model resumes from the original frozen tick");
  await click("view-3d");
  const trafficCaptures=[];
  for(const [id,name,ready] of [["shuttle","transfer-cart-hd",c=>c.y>-.72&&c.speedY>.3],["returner","return-bay-hd",c=>c.y<1.54&&c.speedY<-.3]]){
    await has(s=>ready(s.carts.find(c=>c.id===id)),"Finite motion at the "+id+" transfer station",30000);
    await click("start");await resize(1920,1080,false);
    await evaluate("document.querySelector('[data-camera=Traffic]').click()");await snap(name);
    const observed=await current(),cart=observed.carts.find(c=>c.id===id);
    assert.ok(observed.camera.mode==="Traffic"&&cart.visible&&Math.abs(cart.wheelAngle)>.1);
    trafficCaptures.push({image:name,actor:id,simulation_tick:observed.simulationSteps,x_m:cart.x,y_m:cart.y,
      speed_y_mps:cart.speedY,heading_rad:cart.yaw,wheel_rotation_rad:cart.wheelAngle});
    await cdp("Input.dispatchMouseEvent",{type:"mouseWheel",x:820,y:445,deltaX:0,deltaY:440});
    await snap(id==="shuttle"?"infeed-zone":"return-zone");
    await evaluate("document.querySelector('[data-camera=Chase]').click()");await resize(1280,800,false);await click("start");
  }
  const delivered=await has(s=>s.delivered,"Auto delivery through both gates and two crossings",90000);
  assert.equal(delivered.checkpoint,4);assert.equal(delivered.contacts,0);assert.equal(delivered.cartContacts,0);
  assert.ok(delivered.actionLog.some(k=>k==="left"||k==="right")&&delivered.actionLog.includes("brake"));
  assert.ok(delivered.maxY>.60&&delivered.minY<-.60&&delivered.maxStroke>.018&&delivered.minStroke<-.018);
  assert.ok(delivered.minCartClearance>0&&Math.abs(delivered.x-11)<.25);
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
    if(s.contacts>0)throw Error("Manual lane contact at "+JSON.stringify({x:s.x,y:s.y,hit:s.lastContact,cart:s.cartContacts}));
    const ahead=.62+.18*Math.abs(s.speed),target=aim(s.x+ahead);
    const yawError=Math.atan2(Math.sin(Math.atan2(target-s.y,ahead)-s.yaw),Math.cos(Math.atan2(target-s.y,ahead)-s.yaw));
    const desired=Math.atan(1.36*Math.sin(yawError)/Math.hypot(ahead,target-s.y));
    const active=[];
    if(desired>.035&&s.steer<desired+.018)active.push("KeyA");
    if(desired<-.035&&s.steer>desired-.018)active.push("KeyD");
    const waitFirst=s.x>3.65&&s.x<4.6&&s.carts[0].y<1.95;
    const waitSecond=s.x>7.47&&s.x<8.43&&s.carts[1].y<2.2;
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
  await click("view-plan");await snap("mobile-plan");
  const mobilePlan=await current();assert.equal(mobilePlan.view,"plan");
  const [mobileMotion,mobileHeld]=await switchView("compare");
  const pedalVisible=await evaluate("getComputedStyle(document.getElementById('touch')).display!=='none'");
  assert.equal(pedalVisible,false);assert.equal(mobileHeld.running,false);
  await encounter("shuttle");await snap("mobile-fork");
  const mobileGeometry=await evaluate("(()=>{const g=id=>document.getElementById(id).getBoundingClientRect().toJSON();return {plan:g('plan'),comparison:g('comparison'),resume:g('resume-fork'),innerW:innerWidth,innerH:innerHeight}})()");
  assert.ok(mobileGeometry.plan.height>180&&mobileGeometry.comparison.y>=mobileGeometry.plan.bottom-1&&mobileGeometry.resume.right<=mobileGeometry.innerW);
  assert.deepEqual(physical(await current()),physical(mobileMotion));await click("resume-fork");await key("KeyR");
  assert.ok((await current()).auto&&!(await current()).running&&(await current()).x===0);
  assert.equal(await evaluate("performance.getEntriesByType('resource').filter(e=>/^https?:/.test(e.name)).length"),0);
  const textureSources=await evaluate("[...new Set(window.textureSources)]");assert.deepEqual(textureSources,["HTMLCanvasElement"]);
  assert.deepEqual(await evaluate("performance.getEntriesByType('resource').filter(e=>e.initiatorType==='img').map(e=>e.name)"),[]);
  assert.deepEqual(exceptions,[]);
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"{const original=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){return type==='webgl2'?null:original.call(this,type,...args)}};"});
  await cdp("Page.reload");await until(()=>evaluate("Boolean(window.drive3d)&&drive3d.state().graphicsPipeline==='Directional WebGL 1'&&drive3d.state().renderedFrames>1"),"WebGL1 geometry fallback",16000);
  const legacy=await current();await click("start");await has(s=>s.x>.10&&s.speed>0,"WebGL1 delivery drives");assert.deepEqual(exceptions,[]);
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"{const original=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){return String(type).includes('webgl')?null:original.call(this,type,...args)}};"});
  await cdp("Page.reload");await until(()=>evaluate("Boolean(window.drive3d)&&drive3d.state().yardTriangles===0"),"Pure-2D rendering fallback",15000);
  const noGL=await current();assert.ok(noGL.view==="plan"&&await evaluate("document.getElementById('view-3d').disabled"));
  await click("start");await has(s=>s.x>.10&&s.speed>0,"2D-only fallback can drive");assert.deepEqual(exceptions,[]);
  const report={schema:"loadwise-driving-browser/5",browser:info.product,renderer:initial.glVersion,html_sha256:sha(artifact),transfer_carts:trafficCaptures,
    offline:true,http_requests:0,image_requests:0,texture_sources:textureSources,graphics_pipeline:fullHD.graphicsPipeline,art:fullHD.vehicleArt,
    webgl1_fallback:legacy.glVersion,
    yard_triangles:initial.yardTriangles,static_shadow_map:initial.directionalShadows,
    inspection:{viewport_px:[1920,1080],webgl_buffer_px:fullHD.renderBuffer,
      wheel_guard_triangles:fullHD.guardTriangles,simulation_steps:fullHD.simulationSteps,image:"inspection-hd",
      matched_camera:fullHD.camera,product_image:"vehicle-hd",product_camera:hero.camera},
    plan:{same_tick_switch:true,round_trip_camera:backInScene.camera,offscreen_webgl_required:false,
      mobile_plan_height_px:mobileGeometry.plan.height,plan_without_webgl_drives:true,images:["plan","mobile-plan"]},
    fork:{freeze_at_s:source.elapsed,freeze_tick:source.simulationSteps,resume_at_same_tick:resumed.simulationSteps===source.simulationSteps,
      held_input_mutations:0,shuttle:shuttle.fork,returner:returner.fork,phone_controls_within_screen:true,images:["fork","mobile-fork"]},
    doorway_parallax:{method:"GPU object IDs after a depth prepass; actual Shift-drag camera translation in metres, visible centroid changes in pixels",left,right,relative_to_door_px:relative},
    auto:{duration_sim_s:delivered.elapsed,contacts:delivered.contacts,cart_contacts:delivered.cartContacts,
      closest_cart_m:delivered.minCartClearance,checkpoints:delivered.checkpoint,actions:delivered.actionLog,
      max_left_m:delivered.maxY,max_right_m:delivered.minY,front_stroke_range_m:[delivered.minStroke,delivered.maxStroke]},
    manual:{first_collision_x_m:collision.x,contact:collision.lastContact,reverse_verified_at_x_m:back.x,
      left_gate_x_m:manualGate.x,left_gate_y_m:manualGate.y,manual_gate_contacts:manualGate.contacts,brake_and_reset:true,
      full_keyboard_delivery:{contacts:keyboardFinish.contacts,checkpoints:keyboardFinish.checkpoint,sim_s:keyboardFinish.elapsed,final_x_m:keyboardFinish.x,final_y_m:keyboardFinish.y}},
    input:{real_keys:["W","A","D","S","Space","C","R"],touch_x_m:touch.x,mouse_pan_and_zoom:true},screenshots:screens};
  await writeFile(path.join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report));
});
