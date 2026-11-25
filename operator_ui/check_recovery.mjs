// Exercise the complete recorded recovery and threshold desk without network access.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,html="submission/Recovery.html",out="build/recovery-browser"]=process.argv.slice(2);
if(!chrome)throw Error("Pass the project Python and Chromium executables");
const sha=x=>createHash("sha256").update(x).digest("hex");
const raw=await readFile(html),rec=JSON.parse(gunzipSync(Buffer.from(raw.toString().match(/id="records">([^<]+)</)[1],"base64")));
assert.equal(rec.schema,"loadwise-recovery-desk/1");
for(const photo of Object.values(rec.cameras))for(const shot of [photo,photo.sequence].filter(Boolean)){
  const inline=raw.toString().match(new RegExp('id="'+shot.id+'">([^<]+)<'))[1];assert.equal(sha(Buffer.from(inline,"base64")),shot.sha256);
}
for(const trial of Object.values(rec.trials)){
  const receipt=await readFile(path.join(trial.source,"receipt.json"));
  assert.equal(sha(receipt),trial.receipt_sha256);assert.equal(JSON.parse(receipt).run_id,trial.run_id);
}
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1512,height:982,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(async()=>{const s=await evaluate("({ready:document.body?.dataset.ready,error:document.querySelector('#error:not([hidden])')?.textContent})");
    if(s.error)throw Error(s.error);if(exceptions.length)throw Error(String(exceptions[0]));return s.ready==="true";},"offline dynamics workstation");
  async function snap(n){const r=await cdp("Page.captureScreenshot",{format:"jpeg",quality:89});await writeFile(path.join(out,n+".jpg"),Buffer.from(r.data,"base64"));}
  const query="({seq:+document.querySelector('#stamp').dataset.seq,metrics:document.querySelector('#metrics').innerText,case:document.querySelector('#trial').value,phase:document.querySelector('#phase').innerText,failed:[...document.querySelectorAll('#gates .failed')].map(x=>x.textContent)})";
  assert.ok(await evaluate("document.querySelector('#start').textContent==='Restart' && document.title==='Scout recovery · LoadWise Rover'"));
  if(rec.camera){
    assert.ok(await evaluate("!document.querySelector('#space').disabled && !document.querySelector('#cameraImage').hidden && document.querySelector('#cameraImage').naturalWidth===3840"));
    assert.equal((await evaluate(query)).seq,rec.camera.seq);await snap("station-camera");
    await click("fullPhoto");await until(()=>evaluate("document.querySelector('#photoDialog').open && document.querySelector('#nativePhoto').naturalWidth===3840"),"registered UHD frame");
    await click("photoScale");assert.equal(await evaluate("document.querySelector('#nativePhoto').getBoundingClientRect().width"),3840);
    await click("closePhoto");
  }
  await click("space");
  assert.ok(await evaluate("!document.querySelector('#stage').hidden && !!document.querySelector('#stage').getContext('webgl2')"));
  await evaluate("document.querySelector('#events').children[1].click()");
  const fallen=await evaluate(query);const expected=rec.trials["active-1ms"].frames.find(f=>f[0]>=rec.trials["active-1ms"].summary.first_settled_fall_s);
  assert.equal(fallen.seq,expected[1]);await snap("fallen");
  await click("sourceShape");assert.equal(await evaluate("document.querySelector('#sourceShape').getAttribute('aria-pressed')"),"true");await click("sourceShape");
  await click("play");await until(()=>evaluate("Number(document.querySelector('#stamp').dataset.seq)>"+(fallen.seq+8)),"actual physical recording playing");await click("play");
  await evaluate("document.querySelector('#events').children[3].click()");
  const upright=await evaluate(query);const wanted=rec.trials["active-1ms"].frames.find(f=>f[0]>=rec.trials["active-1ms"].summary.continuous_qualified_upright_from_s);
  assert.equal(upright.seq,wanted[1]);await snap("upright");
  const pick=async k=>evaluate("document.querySelector('#trial').value="+JSON.stringify(k)+";document.querySelector('#trial').dispatchEvent(new Event('change'));");
  await pick("off-1ms");assert.ok((await evaluate(query)).failed.some(x=>/recovered/i.test(x)));
  await pick("contact-ablation");assert.ok((await evaluate(query)).failed.some(x=>/contained/i.test(x)));
  await evaluate("Array.from(document.querySelector('#events').children).find(x=>x.textContent==='End').click()");
  assert.ok(await evaluate("document.querySelector('#interpret').innerText.includes('touched the floor')"));
  await click("side");assert.ok(await evaluate("!document.querySelector('#section').hidden"));
  await snap("lost-case");
  await click("stepsTab");assert.equal((await evaluate(query)).case,"native-10mm");
  await evaluate("document.querySelector('details').open=true");
  assert.ok(await evaluate("document.querySelector('#sourceMode').innerText==='Recorded QNX control' && document.querySelector('#proof').innerText.includes('2300')"));
  await evaluate("document.querySelector('details').open=false");
  await evaluate("document.querySelector('#events').children[1].click()");await snap("native-steps");
  await pick("20mm-1ms");await click("side");await evaluate("Array.from(document.querySelector('#events').children).find(x=>x.textContent==='End').click()");
  const stalled=await evaluate(query);
  assert.equal(stalled.seq,rec.trials["20mm-1ms"].frames.at(-1)[1]);assert.ok(stalled.failed.some(x=>/reached/i.test(x)));
  assert.ok(stalled.metrics.includes("None observed"));await snap("threshold");
  await click("pushTab");await pick("push-active-1ms");
  await evaluate("document.querySelector('#events').children[1].click()");
  const push=await evaluate(query);assert.ok(push.metrics.includes("None observed"));
  assert.ok(push.failed.some(x=>/whole machine airborne/i.test(x)));await click("space");await snap("push-off");
  await click("hopTab");
  const jump=rec.trials["hop-active-1ms"];
  assert.ok(jump.summary.whole_machine_airborne&&jump.summary.terminal_balance);
  if(rec.cameras["hop-active-1ms"]){
    assert.equal((await evaluate(query)).seq,rec.cameras["hop-active-1ms"].seq);
    await until(()=>evaluate("document.querySelector('#cameraImage').naturalWidth===3840"),"registered flight photograph");
    await snap("jump-camera");
    const strip=rec.cameras["hop-active-1ms"].sequence;
    if(strip){await evaluate("Array.from(document.querySelector('#events').children).find(x=>x.textContent.includes('sequence')).click()");
      await until(()=>evaluate("document.querySelector('#photoDialog').open && document.querySelector('#nativePhoto').naturalHeight===720"),"three real flight photographs");
      await snap("jump-sequence");await evaluate("document.querySelector('#stripFrames').children[1].click()");
      assert.equal((await evaluate(query)).seq,strip.frames[1].seq);}
  }
  await evaluate("Array.from(document.querySelector('#events').children).find(x=>x.textContent==='Peak clearance').click()");
  const apex=await evaluate(query),atPeak=jump.frames.find(f=>f[0]>=jump.summary.apex_time_s);
  assert.equal(apex.seq,atPeak[1]);assert.equal(apex.phase,"Airborne");
  assert.ok(apex.metrics.includes("None")&&apex.metrics.includes((atPeak[3]*1000).toFixed(1)+" mm"));
  await snap("jump");await click("side");await snap("jump-elevation");
  await evaluate("Array.from(document.querySelector('#events').children).find(x=>x.textContent==='End').click()");assert.ok((await evaluate(query)).metrics.includes("L tire, R tire"));
  await pick("hop-off-1ms");assert.ok((await evaluate(query)).failed.some(x=>/airborne/i.test(x)));
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
  await click("impactTab");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));await snap("mobile");
  assert.deepEqual(exceptions,[]);
  const receipt={schema:"loadwise-recovery-browser/1",page_sha256:sha(raw),product:info.product,offline:true,webgl2:true,
    viewports:[[1512,982],[390,844]],camera_sha256:rec.camera?.sha256??null,camera_frame:rec.camera?.seq??null,native_replies:rec.trials["native-10mm"].native.commands,
    fall_and_upright_frames:[fallen.seq,upright.seq],stalled_threshold_frame:stalled.seq,push_off_peak_frame:push.seq,
    hop_apex_pose:apex.seq,hop_longest_flight_s:jump.summary.longest_full_vehicle_airborne_s,
    verified_runs:Object.fromEntries(Object.entries(rec.trials).map(([k,t])=>[k,t.run_id]))};
  await writeFile(path.join(out,"receipt.json"),JSON.stringify(receipt,null,2)+"\n");console.log(JSON.stringify(receipt));
});

