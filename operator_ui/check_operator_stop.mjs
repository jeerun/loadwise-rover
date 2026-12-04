// PYTHON CHROME SITE_ROOT [OUT], or --check [OUT]. Drive only the browser shift clock.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {until, withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python, chrome, address, output] = process.argv.slice(2);
const saved = "results/endurance-review/twin-mobile-pick/operator-stop";
const folder = (python === "--check" ? chrome : output) || saved;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const distance = (a,b) => Math.hypot(a[0]-b[0], a[1]-b[1]);
const close = (a,b) => assert.ok(Math.abs(a-b)<1e-6, `${a} differs from ${b}`);

function checkSample(row) {
  const actor = row.trucks.find(t => t.id === row.subject);
  assert.ok(actor);
  assert.deepEqual(row.rig.xy, actor.xy);
  close(row.rig.yaw, actor.yaw);
  assert.ok(row.trucks.every(t => Number.isFinite(t.speed) && t.speed >= 0));
  if (row.camera) {
    assert.equal(row.camera.vehicle, actor.id);
    close(row.camera.elapsed_s, row.time);
    assert.deepEqual(row.camera.xy_m, actor.xy);
    const [x,y,z] = row.camera.local_mount_m;
    const c = Math.cos(actor.yaw), s = Math.sin(actor.yaw);
    const eye = [actor.xy[0]+x*c-y*s, actor.xy[1]+x*s+y*c, z];
    eye.forEach((v,i) => close(v,row.camera.eye_m[i]));
  }
  assert.deepEqual(row.orders,[[1,"forklift",99,"ADMIT","RECORDED_QNX"],[2,"forklift-2",65,"ADMIT","RECORDED_QNX"]]);
  return actor;
}

async function verify(run) {
  assert.equal(run.schema,"loadwise-operator-stop/1");
  assert.deepEqual(run.exceptions,[]);
  assert.match(run.edition_sha256,/^[0-9a-f]{64}$/);
  for (const group of [run.front_stop, run.map_stop]) {
    const {before, command, braking, settled, later, resume, moving} = group;
    const [a,b,c,d,e,f,g] = [before,command,braking,settled,later,resume,moving].map(checkSample);
    assert.ok(a.speed>.1);
    assert.equal(a.stop,null);
    for (const actor of [b,c]) {
      assert.equal(actor.stop.phase,"braking");
      assert.equal(actor.stop.source,"browser operator");
    }
    close(command.time,before.time);
    close(a.speed,b.speed);
    assert.deepEqual(a.xy,b.xy);
    assert.ok(c.speed<b.speed && c.speed>0,"finite moving brake");
    assert.ok(distance(c.xy,b.xy)>0);
    close(d.speed,0); close(e.speed,0);
    assert.equal(d.stop.phase,"held"); assert.equal(e.stop.phase,"held");
    assert.deepEqual(d.xy,e.xy); close(d.yaw,e.yaw);
    assert.deepEqual(d.roll,e.roll);
    close(f.speed,0); assert.deepEqual(e.xy,f.xy);
    assert.ok(g.speed>0 && distance(g.xy,f.xy)>0,"resumed along the route");
    assert.equal(g.stop,null);
    assert.ok(later.time-settled.time>=.99);
    const other = row => row.trucks.find(t => t.id!==row.subject);
    assert.ok(distance(other(later).xy,other(settled).xy)>.01,"the independent order continues");
  }
  assert.ok(run.front_stop.command.camera && run.front_stop.settled.camera);
  assert.match(run.front_stop.settled.monitor_phase,/stop/i);
  assert.match(run.front_stop.braking.monitor_phase,/brak/i);
  assert.equal(run.map_stop.command.camera,null);
  assert.ok(run.map_stop.later.camera);
  const touch=run.touch_map;
  assert.deepEqual(touch.viewport,[390,844]);
  assert.ok(touch.stop.height>=44 && touch.resume.height>=44);
  assert.ok(touch.before.speed>0 && touch.held.speed===0 && touch.after.speed>0);
  assert.equal(touch.held.phase,"held");
  assert.deepEqual(touch.held.xy,touch.later.xy);
  for (const [file,digest] of Object.entries(run.photos)) assert.equal(sha(await readFile(join(folder,file))),digest);
}

async function acquire() {
  const root = new URL(address);
  assert.ok(["localhost","127.0.0.1","[::1]"].includes(root.hostname) ||
    (root.href==="https://jeerun.github.io/loadwise-rover/" && /^build[\\/]/.test(output || "")));
  const manifest = await (await fetch(new URL("manifest.json",root))).json();
  const report = {schema:"loadwise-operator-stop/1", edition_sha256:manifest.forklift_driving_application_sha256,
    source:"Two independent dispatch orders in the browser. Stop and Resume act locally on the selected vehicle. Route grants were recorded on QNX.",
    photos:{}};
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async ({cdp,evaluate,exceptions,info}) => {
    report.browser=info.product;
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",root).href});
    await until(()=>evaluate("!!window.squareFleetInspection && !deliverySend.disabled && document.getElementById('fleetMapTruckStop') && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"map with stop control");
    async function press(selector,touch=false) {
      const at=await until(()=>evaluate(`(()=>{const b=document.querySelector(${JSON.stringify(selector)});if(!b||b.disabled)return false;
        b.scrollIntoView({block:'center',behavior:'instant'});const r=b.getBoundingClientRect(), x=r.x+r.width/2,y=r.y+r.height/2;
        return b.contains(document.elementFromPoint(x,y))&&{x,y,height:r.height};})()`),"clickable "+selector,20000);
      const {x,y}=at;
      if(touch){
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});
        await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      } else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,x,y,button:"left",clickCount:1});
      return at;
    }
    const choose = (id,value) => evaluate(`(()=>{const el=document.getElementById(${JSON.stringify(id)});
      el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('change',{bubbles:true}));return el.value})()`);
    await choose("fleetRate","1"); await choose("deliveryLoad","loaded-pallet");
    for(const [index,to] of ["shipping","packing"].entries()){
      await choose("deliveryTo",to); await press("#deliverySend");
      await until(()=>evaluate("squareFleetInspection().history.length==="+(index+1)),"delivery admitted");
    }
    await press("#mapSizeToggle");
    async function advance(seconds) {
      const target=await evaluate(`(()=>{opticsClock.target+=${Math.round(seconds*1000)};return opticsClock.target;})()`);
      await until(()=>evaluate("opticsClock.stamp==="+target),"simulation clock");
    }
    const view = id => press("[data-camera-preview='"+id+"']");
    async function snapshot(id, lens) {
      if(lens) await until(()=>evaluate(`(()=>{const c=document.getElementById('fleetCameraPicture'),f=JSON.parse(c.dataset.cameraSample||'null');
        return c.dataset.cameraStatus==='ready' && f?.vehicle===${JSON.stringify(id)} && Math.abs(f.elapsed_s-squareFleetInspection().time_s)<1e-6;})()`),"displayed lens catches accepted poses");
      return evaluate(`(()=>{const s=squareFleetInspection(), id=${JSON.stringify(id)},r=fleetVehicleCameraScene().rigs.get(id);
        return {time:s.time_s,subject:id,rig:{xy:[r.position.x,r.position.y],yaw:r.rotation.z},
          monitor_phase:document.querySelector("#motionMonitor .motionPhase")?.textContent,
          camera:${lens?"JSON.parse(fleetCameraPicture.dataset.cameraSample)":"null"},
          trucks:s.vehicles.filter(v=>v.turn_motion).map(v=>({id:v.id,xy:v.xy_m??v.xy,yaw:v.heading_rad,speed:v.turn_motion.speed_m_s,roll:v.turn_motion.wheel_roll_rad,stop:v.operator_stop??null})),
          orders:s.history.map(h=>[h.order,h.vehicle,h.seq,h.decision,h.mode])};})()`);
    }
    async function photo(file) {
      const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:86});
      const bytes=Buffer.from(data,"base64"); await writeFile(join(folder,file),bytes); report.photos[file]=sha(bytes);
    }
    await advance(12);
    const first="forklift", second="forklift-2";
    await view(first);
    const front=report.front_stop={};
    front.before=await snapshot(first,true);
    await press("#fleetCameraTruckStop"); front.command=await snapshot(first,true);
    await advance(.12); front.braking=await snapshot(first,true);
    await advance(1.9); front.settled=await snapshot(first,true);
    await photo("front-held.jpg");
    await advance(1.2); front.later=await snapshot(first,true);
    await press("#fleetCameraBack"); await choose("fleetVehicle",first);
    await press("#fleetMapTruckStop"); front.resume=await snapshot(first,false);
    await advance(.6); front.moving=await snapshot(first,false);

    const map=report.map_stop={};
    await choose("fleetVehicle",second); map.before=await snapshot(second,false);
    await press("#fleetMapTruckStop"); map.command=await snapshot(second,false);
    await advance(.12); map.braking=await snapshot(second,false);
    await advance(1.9); map.settled=await snapshot(second,false); await photo("map-held.jpg");
    await press("#fleetCameraBrowse");
    await advance(1.2); map.later=await snapshot(second,true);
    await press("#fleetCameraTruckStop"); map.resume=await snapshot(second,true);
    await advance(.6); map.moving=await snapshot(second,true);
    const mobile=report.touch_map={viewport:[390,844]};
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:5});
    await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",root).href});
    await until(()=>evaluate("!!window.squareFleetInspection && !deliverySend.disabled && squareFleetInspection().time_s===0 && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"fresh phone dispatch");
    await choose("fleetRate","1"); await choose("deliveryLoad","loaded-pallet");
    await choose("deliveryTo","shipping"); await press("#deliverySend",true);
    await press("#mapSizeToggle",true); await advance(12); await choose("fleetVehicle",first);
    const phonePose=()=>evaluate(`(()=>{const v=squareFleetInspection().vehicles.find(a=>a.id==='forklift');
      return {xy:v.xy,speed:v.turn_motion.speed_m_s,phase:v.operator_stop?.phase??null};})()`);
    mobile.before=await phonePose(); mobile.stop=await press("#fleetMapTruckStop",true);
    await advance(1.8); mobile.held=await phonePose(); await advance(1); mobile.later=await phonePose();
    mobile.resume=await press("#fleetMapTruckStop",true); await advance(.6); mobile.after=await phonePose();
    report.exceptions=[...exceptions];
  });
  await verify(report);
  await writeFile(join(folder,"browser.json"),JSON.stringify(report,null,2)+"\n");
}

if(python==="--check") await verify(JSON.parse(await readFile(join(folder,"browser.json"))));
else await acquire();
console.log("PASS selected-vehicle braking, stationary map and front camera, independent traffic and resumption");
