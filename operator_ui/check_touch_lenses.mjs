// Exercise the expanded dispatch map with trusted touch input on a phone viewport.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {until,withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python,chrome,root,output]=process.argv.slice(2);
const folder=(python==="--check"?chrome:output)||"results/endurance-review/factory-square/corner-front-cameras/touch";
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const ids=["carrier","forklift","scout","forklift-2","carrier-2"];
async function check(report){
  assert.equal(report.schema,"loadwise-touch-mounted-cameras/1");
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
  for(const [name,hash] of Object.entries(report.pictures))
    assert.equal(digest(await readFile(join(folder,name))),hash);
}
if(python==="--check"){
  await check(JSON.parse(await readFile(join(folder,"receipt.json"))));
}else{
  const url=new URL("submission/Fleet-Orders.html?drive=curves",root);
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,exceptions})=>{
    const manifest=await fetch(new URL("manifest.json",root));
    assert.ok(manifest.ok);
    const report={schema:"loadwise-touch-mounted-cameras/1",viewport:[390,844],page:url.href,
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
    await evaluate("for(const [id,v] of [['fleetRate','1'],['deliveryLoad','loaded-pallet'],['deliveryTo','shipping']]){const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}))}");
    await tap("#deliverySend");
    await wait("squareFleetInspection().history.length===1","order accepted");
    await tap("#mapSizeToggle");
    await evaluate("opticsClock.target+=12000");
    await wait("opticsClock.stamp===opticsClock.target","moving shift");
    const tile="[data-camera-preview='forklift']";
    report.tile=await sample(tile+" canvas","forklift");
    await photo("phone-map.jpg");await tap(tile);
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
    report.equipment=await evaluate("document.documentElement.dataset.factoryEquipment");
    report.video_requests=await evaluate("performance.getEntriesByType('resource').filter(e=>/\\.(mp4|webm)(\\?|$)/i.test(e.name)).length");
    report.errors=[...exceptions];
    await check(report);
    await writeFile(join(folder,"receipt.json"),JSON.stringify(report,null,2)+"\n");
  });
}
console.log("PASS expanded touch map, five mounted lenses and return to the same shift");
