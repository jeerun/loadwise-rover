import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
const [py,chrome,html="submission/Floor-Course.html",out="results/industrial-floor-course/browser"]=process.argv.slice(2);
const raw=await readFile(html),record=JSON.parse(raw.toString().match(/id="record">([^<]+)<\/script>/)[1]);await mkdir(out,{recursive:true});
await withBrowser(py,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:960,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});await until(()=>evaluate("document.body.dataset.ready==='true'"),"offline crossing");
  const val=id=>evaluate("document.querySelector('#"+id+"').textContent");
  const frame=()=>evaluate("+document.querySelector('#plot').dataset.frame");
  const snap=async file=>{const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:92});await writeFile(path.join(out,file+".jpg"),Buffer.from(shot.data,"base64"));};
  assert.equal(await frame(),record.photo.frame);await snap("crossing");await click("detail");assert.equal(await frame(),record.cable_photo.frame);
  assert.ok((await val("left")).includes("cover"));assert.ok((await val("right")).includes("cover"));
  await click("full");assert.ok(await evaluate("document.querySelector('dialog').open"));await click("close");
  await click("orbitToggle");await until(()=>evaluate("!!document.querySelector('#orbit')?.dataset.frame||!document.querySelector('#error').hidden"),"3D evidence");assert.ok(await evaluate("document.querySelector('#error').hidden"));
  await click("raw");await click("raw");await evaluate("document.querySelector('#waypoints button:nth-child(3)').click()");assert.equal(await frame(),record.waypoints.find(w=>w.name==="Deck").frame);
  await snap("orbit");await evaluate("document.querySelector('[data-view=plan]').click()");await click("play");const start=await frame();await until(async()=>(await frame())>start,"played recorded crossing");await click("play");
  await evaluate("document.querySelector('#nativeSeek').value=400;document.querySelector('#nativeSeek').dispatchEvent(new Event('input'))");
  assert.equal(await val("nativeTorque"),record.native_course.samples[400][2].toFixed(3)+" N·m");assert.equal(await val("nativeTick"),"#"+record.native_course.samples[400][1]);
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});await click("orbitToggle");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));await snap("mobile");assert.deepEqual(exceptions,[]);
  const proof={page_sha256:createHash("sha256").update(raw).digest("hex"),browser:info.product,offline:true,host_run:record.run_id,
    native_run:record.native_course.run_id,photo_frame:record.photo.frame+1,cable_frame:record.cable_photo.frame+1,tested_native_command:record.native_course.samples[400][1]};
  await writeFile(path.join(out,"receipt.json"),JSON.stringify(proof,null,2)+"\n");console.log(JSON.stringify(proof));
});
