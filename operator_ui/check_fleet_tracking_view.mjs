// Open the exterior camera from the map, then switch subjects and return to the cab.
import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {until, withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python, chrome, address, output] = process.argv.slice(2);
const url = new URL("submission/Fleet-Orders.html?drive=curves", address);
if (output) await mkdir(output, {recursive:true});
await withBrowser(python, chrome, async ({cdp, evaluate, exceptions}) => {
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source:"("+testClock.toString()+")()"});
  const wait = (code,label) => until(()=>evaluate(code).catch(()=>false),label,60000);
  async function press(selector) {
    const sel = JSON.stringify(selector);
    await wait(`(()=>{const b=document.querySelector(${sel}); if(!b?.checkVisibility()||b.disabled)return false;
      b.scrollIntoView({block:'nearest',behavior:'instant'}); const r=b.getBoundingClientRect();
      return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))})()`,selector);
    await evaluate(`document.querySelector(${sel}).click()`);
  }
  function sample(which, vehicle) {
    return wait(`(()=>{const c=document.getElementById(${JSON.stringify(which)}),s=JSON.parse(c?.dataset.cameraSample||'null');
      return c?.checkVisibility() && c.dataset.cameraStatus==='ready' && s?.vehicle===${JSON.stringify(vehicle)}
      && Math.abs(s.elapsed_s-squareFleetInspection().time_s)<1e-6 && s})()`,which+" "+vehicle);
  }
  for (const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile});
    await cdp("Page.navigate",{url:url.href});
    await wait("window.fleetEnvironmentInspection && !deliverySend.disabled","dispatch");
    await evaluate("for(const [id,v] of [['fleetRate','1'],['deliveryLoad','loaded-pallet'],['deliveryTo','shipping']]){const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}))}");
    await press("#deliverySend");
    await wait("squareFleetInspection().history.length===1","dispatch order");
    await evaluate("opticsClock.target+=12000");
    await wait("opticsClock.stamp===opticsClock.target","shift at 12 s");
    await press("#mapSizeToggle");
    const vehicle = await wait("document.querySelector('[data-camera-preview]')?.dataset.cameraPreview","moving vehicle");
    await press(`[data-camera-preview="${vehicle}"]`);
    const front = await sample("fleetCameraPicture",vehicle);
    await press("[data-track-vehicle]");
    const tracking = await sample("fleetTrackingPicture",vehicle);
    assert.deepEqual(tracking.xy_m,front.xy_m);
    assert.notDeepEqual(tracking.eye_m,front.eye_m);
    assert.equal(await evaluate("fleetCameraPicture.checkVisibility()"),false);
    await evaluate("opticsClock.target+=900");
    await wait("opticsClock.stamp===opticsClock.target","driving");
    const later = await sample("fleetTrackingPicture",vehicle);
    assert.notDeepEqual(later.xy_m,tracking.xy_m);
    assert.notDeepEqual(later.eye_m,tracking.eye_m);
    if (output) {
      const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
      await writeFile(join(output,name+"-tracking.jpg"),Buffer.from(data,"base64"));
    }
    await press("#fleetCameraTruckStop");
    await evaluate("opticsClock.target+=2400");
    await wait("opticsClock.stamp===opticsClock.target && fleetCameraTruckStop.dataset.command==='resume'","operator brake");
    const held = await sample("fleetTrackingPicture",vehicle);
    await evaluate("opticsClock.target+=600");
    await wait("opticsClock.stamp===opticsClock.target","held");
    assert.deepEqual((await sample("fleetTrackingPicture",vehicle)).xy_m,held.xy_m);
    const peer = vehicle==="forklift-2"?"forklift":"forklift-2";
    await press(`[data-camera-switch="${peer}"]`);
    await sample("fleetTrackingPicture",peer);
    await press("[data-track-vehicle]");
    await sample("fleetCameraPicture",peer);
    assert.equal(await evaluate("fleetTrackingPicture.checkVisibility()"),false);
    await press("#fleetCameraBack");
    await wait("fleetCameraView.hidden && squareFleetInspection().history.length===1","return to map");
    console.log("PASS",name,"cab, exterior camera, moving pose, brake, subject switch and return");
  }
  assert.deepEqual(exceptions,[]);
});
