// Inspect the rendered map at a common time with both front cameras.
import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {until,withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python,chrome,stage="build/judge-online/dist",out="build/survey-desk",address]=process.argv.slice(2);
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,origin,evaluate,exceptions,onEvent,info})=>{
  const errors=[];
  onEvent("Runtime.consoleAPICalled",e=>{
    if(e.type==="error")errors.push(e.args.map(v=>v.value||v.description).join(" "));
  });
  await cdp("Emulation.setDeviceMetricsOverride",{width:1600,height:960,mobile:false,deviceScaleFactor:1});
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
  await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",address||origin+"/").href});
  await until(()=>evaluate("document.documentElement?.dataset.factoryEquipment==='ready' && !deliverySend.disabled && fleetCameras.dataset.ready==='true' && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"interactive factory");
  const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  const choose=(id,value)=>evaluate(`(()=>{const e=document.getElementById("${id}");e.value="${value}";e.dispatchEvent(new Event("change",{bubbles:true}));return e.value;})()`);
  const photograph=async name=>{
    const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:95});
    await writeFile(join(out,name+".jpg"),Buffer.from(data,"base64"));
  };
  await choose("fleetRate","1");
  await choose("deliveryLoad","loaded-pallet");
  for(const to of ["shipping","packing"]){
    await choose("deliveryTo",to);await click("#deliverySend");
  }
  await click("#mapSizeToggle");
  const orders=await evaluate("squareFleetInspection().history.map(h=>[h.vehicle,h.to,h.seq,h.decision,h.mode])");
  assert.deepEqual(orders,[["forklift","shipping",99,"ADMIT","RECORDED_QNX"],["forklift-2","packing",65,"ADMIT","RECORDED_QNX"]]);
  const sample=async seconds=>{
    await evaluate("opticsClock.target="+(1000+1000*seconds));
    const state=await until(()=>evaluate(`(()=>{
      const snap=squareFleetInspection(),scene=fleetVehicleCameraScene();
      if(Math.abs(snap.time_s-${seconds})>1e-6)return false;
      const rings=scene.world.getObjectByName("Survey cutaway · dispatched vehicles");
      const markers=Array.from({length:rings.count},(_,i)=>Array.from(rings.instanceMatrix.array.slice(i*16+12,i*16+14)));
      const trucks=snap.vehicles.filter(v=>v.kind==="forklift").map(v=>{
        const tile=document.querySelector('[data-camera-preview="'+v.id+'"] canvas'),p=scene.rigs.get(v.id).position;
        const frame=JSON.parse(tile?.dataset.cameraSample||"null");
        return {id:v.id,xy:v.xy,state:v.state,model:[p.x,p.y],camera:frame?.xy_m,t:frame?.elapsed_s};
      });
      return trucks.every(v=>Math.abs(v.t-snap.time_s)<1e-6) && {markers,trucks};
    })()`),"synchronised map and cameras");
    assert.equal(state.trucks.length,2);
    for(const v of state.trucks){
      assert.deepEqual(v.xy,v.camera);assert.deepEqual(v.xy,v.model);
      assert.ok(state.markers.some(p=>Math.hypot(p[0]-v.xy[0],p[1]-v.xy[1])<.00001),"marker at "+v.id);
    }
    return state.trucks;
  };
  const moving=await sample(12);
  await photograph("two-orders");
  await choose("fleetVehicle","forklift");await click("#fleetMapTruckStop");
  const held=await sample(14),later=await sample(15);
  assert.equal(held[0].state,"Stopped");assert.deepEqual(held[0].xy,later[0].xy);
  assert.notDeepEqual(held[1].xy,later[1].xy);
  await photograph("one-stopped");
  await click("#fleetMapTruckStop");
  const resumed=await sample(17);
  assert.notDeepEqual(later[0].xy,resumed[0].xy);
  await click('[data-camera-preview="forklift"]');
  await until(()=>evaluate("JSON.parse(fleetCameraPicture.dataset.cameraSample||'null')?.vehicle==='forklift' && fleetCameraPicture.checkVisibility()"),"expanded front camera");
  await photograph("front");
  await click("#fleetCameraBack");
  await sample(17);
  assert.deepEqual([...errors,...exceptions],[]);
  await writeFile(join(out,"map.json"),JSON.stringify({browser:info.product,orders,moving,held,later,resumed},null,2));
  console.log("PASS two registered orders, map markers, camera poses, independent stop and resume");
},["--stage",resolve(stage)],"operator_ui/serve_camera_stage.py");
