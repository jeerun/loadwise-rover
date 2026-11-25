// Bind the interactive front to the same authored surfaces as the registered factory portrait.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,html="submission/index.html",out="build/carrier-front-browser"]=process.argv.slice(2);
if(!browser) throw Error("Pass Python and Chromium executables.");
const root=fileURLToPath(new URL("../",import.meta.url));
const page=await readFile(html);
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
function packed(id) {
  const tag=page.toString().match(new RegExp('id="'+id+'">([^<]+)</script>'));
  assert.ok(tag,"Missing "+id);
  return Buffer.from(tag[1],"base64");
}
const frontBytes=packed("carrierFront");
assert.deepEqual(frontBytes,await readFile(path.join(root,"operator_ui/static/carrier-front.json.gz")));
const front=JSON.parse(gunzipSync(frontBytes));
const vehicle=JSON.parse(gunzipSync(packed("meshData")));
const station=JSON.parse(gunzipSync(packed("stationMesh")));
const source=await readFile(path.join(root,"isaac_bridge/carrier_bodywork.py"),"utf8");
assert.equal(front.source_lf_sha256,sha(source.replaceAll("\r\n","\n")));
assert.equal(front.model_sha256,vehicle.canonical_sha256);
assert.equal(front.model_sha256,station.model_sha256);
for (const name of ["DeepBrow","Optic0CoatedLens","Optic1CoatedLens","ImpactShoe0","ImpactShoe1"]) {
  assert.ok(front.parts.base.includes("WorkcellBody/"+name),name);
}
assert.deepEqual(Object.keys(front.trim).sort(),["base","knuckle_fl","knuckle_fr","knuckle_rl","knuckle_rr"]);
const normal={...vehicle.geometry,...front.geometry};
const released={...normal,...station.geometry};
for (const ids of Object.values(front.bases)) for(const id of ids) assert.ok(normal[id],id);
for (const ids of Object.values(front.released_bases)) for(const id of ids) assert.ok(released[id],id);
for (const ids of Object.values(front.trim)) for(const id of ids) assert.ok(normal[id],id);
const proof={schema:"loadwise-interactive-carrier-front/1",html_sha256:sha(page),front_sha256:sha(frontBytes),
  physical_model_sha256:front.model_sha256,bodywork_sha256:front.source_lf_sha256,routes:{},handoffs:{}};
await mkdir(out,{recursive:true});
await withBrowser(python,browser, async ({cdp,evaluate,click,info,exceptions})=>{
  proof.browser=info.product;
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(()=>evaluate("document.body?.dataset.ready==='true'"),"standalone load");
  const select=(id,value)=>evaluate(`{const el=document.getElementById(${JSON.stringify(id)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event("change"));}`);
  async function inspectMargins(){
    const bounds=await evaluate("vehicleView.dataset.detailFrame.split(',').map(Number)");
    assert.ok(bounds.every(Number.isFinite) && bounds[0]>=-.861 && bounds[1]<=.861 && bounds[2]>=-.801 && bounds[3]<=.801);
    assert.ok(bounds[0]<bounds[1] && bounds[2]<bounds[3]);
    return bounds;
  }
  await select("pair","single");
  for (const profile of Object.keys(front.bases)) {
    await select("profile",profile);
    await click("intervention");
    await until(()=>evaluate("vehicleView.dataset.carrierFinish==='workcell-body' && !vehicleView.hidden"),"vehicle shading");
    await evaluate('document.querySelector(\'[data-view="detail"]\').click()');
    proof.routes[profile]=await evaluate("({profile:run.profile,id:run.run_id,links:run.links.length,view})");
    assert.equal(proof.routes[profile].profile,profile);
    assert.equal(proof.routes[profile].links,9);
    assert.equal(proof.routes[profile].view,"detail");
    proof.routes[profile].frame_ndc=await inspectMargins();
    if(profile==="raised_offset"){
      await evaluate("vehicleView.scrollIntoView({block:'center'})");
      const result=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
      await writeFile(path.join(out,"interactive-front.jpg"),Buffer.from(result.data,"base64"));
    }
    await click("sourceShape");
    await until(()=>evaluate("vehicleView.dataset.carrierFinish==='source-shapes'"),"recorded source geometry");
    await click("sourceShape");
    await until(()=>evaluate("vehicleView.dataset.carrierFinish==='workcell-body'"),"reinstated bodywork");
  }
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
  await evaluate("vehicleView.scrollIntoView({block:'center'})");
  await evaluate('document.querySelector(\'[data-view="detail"]\').click()');
  proof.phone_frame_ndc=await inspectMargins();
  proof.phone_toolbar_clearance_px=await evaluate("angleBar.getBoundingClientRect().top-vehicleView.getBoundingClientRect().bottom");
  assert.ok(proof.phone_toolbar_clearance_px>=-.5,"Mobile toolbar covers the recorded vehicle.");
  const mobileImage=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
  await writeFile(path.join(out,"interactive-front-phone.jpg"),Buffer.from(mobileImage.data,"base64"));
  await select("pair","load");
  proof.phone_comparison_ndc=await inspectMargins();
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
  await evaluate("document.getElementById('shelftransfer').scrollIntoView()");
  for (const key of ["low","raised","conveyor"]) {
    await evaluate(`factoryHandoffSelect(${JSON.stringify(key)},true)`);
    const expected=await evaluate(`data.handoffs.find(x=>x.key===${JSON.stringify(key)}).run_id`);
    await until(()=>evaluate(`handoffMap.dataset.carrierFinish==='workcell-body' && handoffMap.dataset.run===${JSON.stringify(expected)}`),"case release "+key);
    proof.handoffs[key]=expected;
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(proof,null,2)+"\n");
console.log(proof.browser,Object.keys(proof.routes).length+" recorded carrier profiles, original source shapes, and both released decks.");
