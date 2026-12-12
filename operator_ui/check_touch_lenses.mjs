// Exercise both mounted-camera entrances with trusted touch input on a phone viewport.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {createHash} from "node:crypto";
import {until,withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";
import {publishedReleases} from "./published_release.mjs";

const [python,chrome,root,output]=process.argv.slice(2);
const archives="results/endurance-review/factory-square/corner-front-cameras";
const archiveFolder=join(archives,"touch");
const directFolder=join(archives,"touch-direct");
const mapFolder=join(archives,"touch-map");
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const ids=["carrier","forklift","scout","forklift-2","carrier-2"];
const current = "loadwise-touch-mounted-cameras/3";
const pairScreens=[[320,640],[390,844],[844,390]];
// The selected truck, bay markers and the first feed share one small map.
// A visible button can still send a tap to the canvas or to another order.
function mapTargets() {
  const floor = document.getElementById("fleetLayer");
  return [...floor.querySelectorAll("button"), ...document.querySelectorAll("#fleetCameraPreviews button,#fleetCameraBrowse,#railPin,#fleetMapTruckStop")]
    .filter(button => button.checkVisibility())
    .map(button => {
      const {x,y,width,height} = button.getBoundingClientRect();
      const hit = document.elementFromPoint(x + width / 2, y + height / 2);
      const id = button.id || button.dataset.fleetStation || button.dataset.fleetActor || "camera-" + button.dataset.cameraPreview;
      // A pointer-transparent trip label can cover a neighbour while every hit test still passes.
      const tripLabel = button.hasAttribute("data-trip-stop") ? getComputedStyle(button, "::before").content : "none";
      return {id, x, y, width, height, reachable:button.contains(hit), tripLabel};
    });
}
function checkMapTargets(targets, viewport, two=false) {
  const names = [...ids, "storage","conveyor","service","packing","dispatch","shipping",
    "packingFloorPin","rackFloorPin","railPin","fleetCameraBrowse","camera-forklift"];
  if(two) names.push("camera-forklift-2","fleetMapTruckStop");
  assert.deepEqual(targets.map(t=>t.id).sort(), names.sort(), "Every vehicle, destination and floor control must be present");
  for (const [i, a] of targets.entries()) {
    assert.equal(a.reachable, true, "Blocked tap on "+a.id);
    assert.equal(a.tripLabel, "none", "Floating trip label beside "+a.id+" on a compact map");
    assert.ok(a.width>0 && a.height>0 && a.x>=0 && a.y>=0 &&
      a.x+a.width<=viewport[0] && a.y+a.height<=viewport[1], "Clipped "+a.id);
    for (const b of targets.slice(i+1)) {
      const dx = Math.min(a.x+a.width,b.x+b.width) - Math.max(a.x,b.x);
      const dy = Math.min(a.y+a.height,b.y+b.height) - Math.max(a.y,b.y);
      assert.ok(dx<=0 || dy<=0, a.id+" overlaps "+b.id);
    }
  }
}

async function check(report,folder){
  assert.ok(["loadwise-touch-mounted-cameras/1","loadwise-touch-mounted-cameras/2",current].includes(report.schema));
  assert.match(report.manifest_sha256,/^[0-9a-f]{64}$/);
  assert.deepEqual(report.viewport,[390,844]);
  assert.deepEqual(report.views.map(v=>v.vehicle),ids);
  for(const v of report.views)assert.ok(v.elapsed_s>0&&v.eye_m.every(Number.isFinite));
  assert.equal(report.tile.vehicle,"forklift");
  for(const key of ["eye_m","forward","xy_m","heading_rad","elapsed_s"])
    assert.deepEqual(report.tile[key],report.views[1][key]);
  assert.equal(report.equipment,"ready");
  assert.equal(report.video_requests,0);
  assert.ok(report.brake.x>=0 && report.brake.right<=report.viewport[0]+1 && report.brake.height>=44);
  assert.deepEqual(report.errors,[]);
  assert.equal(report.returned,true);
  if(report.schema===current) {
    checkMapTargets(report.map_targets,report.viewport);
    assert.deepEqual(report.pair.map(row=>row.viewport),pairScreens);
    for(const row of report.pair) {
      checkMapTargets(row.targets,row.viewport,true);
      assert.ok(report.pictures["two-trucks-"+row.viewport[0]+".jpg"]);
    }
    const stop=report.landscape_stop;
    assert.deepEqual(stop.before.map(v=>v.id),["forklift","forklift-2"]);
    assert.deepEqual(stop.before.map(v=>v.seq),[99,65]);
    assert.ok(stop.before.every(v=>v.state==="Moving" && v.speed>0));
    assert.equal(stop.command[1].stop,"braking");
    assert.equal(stop.held[1].stop,"held");
    assert.equal(stop.held[1].speed,0);
    assert.equal(stop.held[0].stop,null);
    assert.ok(stop.held[0].speed>0);
    assert.ok(stop.moving[1].speed>0 && !stop.moving[1].stop);
    assert.equal(stop.resume,"stop");
    assert.deepEqual(stop.orders,[1,2]);
  }
  if(report.schema!=="loadwise-touch-mounted-cameras/1"){
    const direct=report.direct_camera;
    assert.equal(direct.vehicle,"forklift-2");
    assert.equal(direct.frame.vehicle,direct.vehicle);
    assert.equal(direct.frame.elapsed_s,report.tile.elapsed_s);
    assert.match(direct.shortcut.label,/Front camera/i);
    assert.ok(direct.shortcut.label.includes(direct.vehicle_name));
    assert.ok(direct.shortcut.width>=44 && direct.shortcut.height>=44);
    assert.equal(direct.expanded,true);
    assert.equal(direct.returned_to_shortcut,true);
    assert.equal(direct.shift_before_sha256,direct.shift_after_sha256);
    assert.match(direct.shift_before_sha256,/^[0-9a-f]{64}$/);
    assert.equal(direct.embedded_previews_rendered,0);
    assert.match(report.pictures["phone-vehicle-camera-entry.jpg"],/^[0-9a-f]{64}$/);
  }
  for(const [name,hash] of Object.entries(report.pictures))
    assert.equal(digest(await readFile(join(folder,name))),hash);
}
if(python==="--check"){
  const sources=chrome?[[chrome,null]]:[
    [archiveFolder,"loadwise-touch-mounted-cameras/1"],
    [directFolder,"loadwise-touch-mounted-cameras/2"],
    [mapFolder,current]
  ];
  for(const [folder,schema] of sources){
    const report=JSON.parse(await readFile(join(folder,"receipt.json")));
    if(schema)assert.equal(report.schema,schema);
    if(resolve(folder)===resolve(mapFolder)){
      // Later deployments must leave this visit bound to its own map.
      const release=(await publishedReleases()).releases.find(r=>r.id==="pages-2026-12-12-touch-map");
      assert.ok(release,"Missing public touch map release");
      assert.equal(report.page,new URL("submission/Fleet-Orders.html?drive=curves",release.base).href);
      assert.equal(report.manifest_sha256,release.manifest_sha256);
    }
    await check(report,folder);
  }
}else{
  const folder=output||"build/touch-map";
  for(const previous of [archiveFolder,directFolder,mapFolder])
    assert.notEqual(resolve(folder),resolve(previous),"Use a fresh directory to preserve earlier touch-camera receipts");
  const url=new URL("submission/Fleet-Orders.html?drive=curves",root);
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,exceptions})=>{
    const manifest=await fetch(new URL("manifest.json",root));
    assert.ok(manifest.ok);
    const report={schema:current,viewport:[390,844],page:url.href,
      manifest_sha256:digest(Buffer.from(await manifest.arrayBuffer())),views:[],pictures:{}};
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:2,mobile:true});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:5});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    await cdp("Page.navigate",{url:url.href});
    const wait=(expression,label)=>until(()=>evaluate(expression).catch(()=>false),label,60000);
    await wait("window.squareFleetInspection && !deliverySend.disabled && document.documentElement.dataset.factoryEquipment==='ready' && !document.querySelector('[data-loadwise-intro]')","factory and orders");
    const tap=async selector=>{
      const s=JSON.stringify(selector);
      const point=await wait(`(()=>{const e=document.querySelector(${s});if(!e||e.disabled||!e.checkVisibility())return false;
        e.scrollIntoView({block:'nearest',inline:'center',behavior:'instant'});const r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
        return e.contains(document.elementFromPoint(x,y))&&{x,y};})()`,"touchable "+selector);
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    };
    const sample=(selector,id)=>wait(`(()=>{const c=document.querySelector(${JSON.stringify(selector)}),s=JSON.parse(c?.dataset.cameraSample||"null");
      return c?.dataset.cameraStatus==="ready"&&s?.vehicle===${JSON.stringify(id)}&&Math.abs(s.elapsed_s-squareFleetInspection().time_s)<1e-6&&s;})()`,"mounted lens "+id);
    const photo=async name=>{
      const snap=await cdp("Page.captureScreenshot",{format:"jpeg",quality:85});
      const bytes=Buffer.from(snap.data,"base64");await writeFile(join(folder,name),bytes);report.pictures[name]=digest(bytes);
    };
    await wait("!fleetCameras.checkVisibility()","embedded map stays clear");
    await evaluate(`(()=>{
      const render=window.renderFleetVehicleCameras;
      if(typeof render!=="function")throw Error("Mounted camera renderer is unavailable");
      window.embeddedPreviewCount=0;
      window.renderFleetVehicleCameras=function(views){
        if(!document.getElementById("map").closest(".mapExpanded"))
          window.embeddedPreviewCount+=views.filter(v=>v.canvas.closest("#fleetCameraPreviews")).length;
        return render.call(this,views);
      };
    })()`);
    await evaluate("for(const [id,v] of [['fleetRate','1'],['deliveryLoad','loaded-pallet'],['deliveryTo','shipping']]){const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}))}");
    await tap("#deliverySend");
    await wait("squareFleetInspection().history.length===1","order accepted");
    await evaluate("opticsClock.target+=12000");
    await wait("opticsClock.stamp===opticsClock.target","moving shift");
    const shortcut="[data-touch-vehicle-camera]";
    assert.equal(await evaluate(`Boolean(document.querySelector("${shortcut}")?.checkVisibility())`),true,
      "The embedded phone map needs a visible direct vehicle-camera shortcut");
    await evaluate("fleetVehicle.value='forklift-2';fleetVehicle.dispatchEvent(new Event('change',{bubbles:true}))");
    const vehicle=await evaluate("fleetVehicleCameraScene().selected()");
    const shiftHash=async()=>digest(await evaluate(`(()=>{
      const {time_s,selected,vehicles,history,arrivals,station_inventory}=squareFleetInspection();
      return JSON.stringify({time_s,selected,vehicles,history,arrivals,station_inventory});
    })()`));
    const direct=report.direct_camera={vehicle,shift_before_sha256:await shiftHash()};
    direct.vehicle_name=await evaluate("fleetVehicle.selectedOptions[0].text");
    direct.shortcut=await evaluate(`(()=>{
      const button=document.querySelector("${shortcut}");
      button.scrollIntoView({block:"center",behavior:"instant"});
      const {width,height}=button.getBoundingClientRect();
      return {label:button.innerText,width,height};
    })()`);
    await photo("phone-vehicle-camera-entry.jpg");
    await tap(shortcut);
    direct.frame=await sample("#fleetCameraPicture",vehicle);
    direct.expanded=await evaluate("fleetCameraView.checkVisibility() && mapSizeToggle.getAttribute('aria-expanded')==='true'");
    await tap("#fleetCameraBack");
    direct.returned_to_shortcut=await wait(`!fleetCameras.checkVisibility() && mapSizeToggle.getAttribute("aria-expanded")==="false" &&
      document.activeElement===document.querySelector("${shortcut}")`,"single tap to return to embedded map and originating camera shortcut");
    direct.shift_after_sha256=await shiftHash();
    await tap("#mapSizeToggle");
    const tile="[data-camera-preview='forklift']";
    report.tile=await sample(tile+" canvas","forklift");
    report.map_targets=await evaluate("("+mapTargets.toString()+")()");
    await photo("phone-map.jpg");
    checkMapTargets(report.map_targets,report.viewport);
    await tap(tile);
    await sample("#fleetCameraPicture","forklift");
    report.brake=await evaluate("fleetCameraTruckStop.getBoundingClientRect().toJSON()");
    await photo("phone-lens.jpg");
    for(const id of ids){
      await tap("[data-camera-switch='"+id+"']");
      report.views.push(await sample("#fleetCameraPicture",id));
    }
    await tap("#fleetCameraBack");
    await tap("#mapSizeToggle");
    report.returned=await wait("!fleetCameras.checkVisibility() && squareFleetInspection().history.length===1","return to embedded map");
    // Let the second truck finish its pick so both feeds are on the floor.
    // Rotate a short screen with two orders intact, then stop and resume by touch.
    await evaluate("deliveryTo.value='packing';deliveryTo.dispatchEvent(new Event('change',{bubbles:true}))");
    await tap("#deliverySend");
    await wait("squareFleetInspection().history.length===2","second order");
    await evaluate("opticsClock.target+=13000");
    await wait("opticsClock.stamp===opticsClock.target","second pickup");
    await tap("#mapSizeToggle");
    await sample(tile+" canvas","forklift");
    await sample("[data-camera-preview='forklift-2'] canvas","forklift-2");
    report.pair=[];
    for (const [width,height] of pairScreens) {
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:2,mobile:true});
      await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))");
      const targets=await evaluate("("+mapTargets.toString()+")()");
      const shot={viewport:[width,height],targets};
      report.pair.push(shot);
      await photo("two-trucks-"+width+".jpg");
      checkMapTargets(targets,shot.viewport,true);
    }
    const trucks=()=>evaluate(`squareFleetInspection().vehicles.filter(v=>v.kind==="forklift").map(v=>
      ({id:v.id,seq:v.seq,state:v.state,speed:v.turn_motion.speed_m_s,stop:v.operator_stop?.phase??null}))`);
    const stop=report.landscape_stop={before:await trucks()};
    await tap("#fleetMapTruckStop");
    stop.command=await trucks();
    await evaluate("opticsClock.target+=2000");
    await wait("opticsClock.stamp===opticsClock.target","controlled stop");
    stop.held=await trucks();
    await tap("#fleetMapTruckStop");
    stop.resume=await evaluate("fleetMapTruckStop.dataset.command");
    await evaluate("opticsClock.target+=800");
    await wait("opticsClock.stamp===opticsClock.target","resume from map");
    stop.moving=await trucks();
    stop.orders=await evaluate("squareFleetInspection().history.map(o=>o.order)");
    direct.embedded_previews_rendered=await evaluate("window.embeddedPreviewCount");
    report.equipment=await evaluate("document.documentElement.dataset.factoryEquipment");
    report.video_requests=await evaluate("performance.getEntriesByType('resource').filter(e=>/\\.(mp4|webm)(\\?|$)/i.test(e.name)).length");
    report.errors=[...exceptions];
    await check(report,folder);
    await writeFile(join(folder,"receipt.json"),JSON.stringify(report,null,2)+"\n");
  });
}
console.log("PASS touch camera receipt, five mounted lenses and return to the same shift");
