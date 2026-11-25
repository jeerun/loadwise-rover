// Exercise the released single-file pickup desk with networking disabled.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,html="submission/Scout-Grip.html",out="build/grip-browser"]=process.argv.slice(2);
if(!chrome)throw Error("Pass the project Python and Chrome executables");
const hash=raw=>createHash("sha256").update(raw).digest("hex");
const bytes=await readFile(html),page=bytes.toString();
const record=JSON.parse(gunzipSync(Buffer.from(page.match(/id="records">([^<]+)</)[1],"base64")));
const art=JSON.parse(gunzipSync(Buffer.from(page.match(/id="mesh">([^<]+)</)[1],"base64")));
assert.equal(art.run_id,record.run_id);
const pivot=record.kind==="pivot"||record.kind==="industrial";
const src=path.resolve(record.source),files=record.source_sha256;
const proof=JSON.parse(await readFile(path.join(src,"native.json")));
assert.equal(proof.run_id||proof.session_id,record.run_id);
for(const [file,digest] of Object.entries(files))assert.equal(hash(await readFile(file)),digest);
const expected=record.frames.find(f=>f[1]===record.media.photo.seq);
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(async()=>{
    const state=await evaluate("({ready:document.body?.dataset.ready,error:document.querySelector('#error:not([hidden])')?.textContent})");
    if(state.error)throw Error(state.error);
    if(exceptions.length)throw Error(String(exceptions[0]));
    return state.ready==="true";
  },"offline desk ready");
  const seen=()=>evaluate("({seq:+document.querySelector('#stamp').dataset.seq,bits:+document.querySelector('#stamp').dataset.bits,clear:document.querySelector('#clear').textContent,stamp:document.querySelector('#stamp').textContent,error:document.querySelector('#error').hidden?'':document.querySelector('#error').textContent})");
  const inspect=await seen();assert.deepEqual(inspect,{seq:expected[1],bits:3,clear:expected[3].toFixed(2)+" mm",stamp:expected[0].toFixed(2)+" s",error:""});
  async function snap(name){const d=await cdp("Page.captureScreenshot",{format:"jpeg",quality:91});await writeFile(path.join(out,name),Buffer.from(d.data,"base64"));}
  await snap("desktop.jpg");
  if(pivot){
    await click("detailPhoto");
    await until(()=>evaluate("document.querySelector('#photograph').open&&document.querySelector('#fullPhoto').naturalWidth===3840"),"4K editorial photograph");
    const detail=await evaluate("({seq:document.querySelector('#photoFrame').textContent,href:document.querySelector('#savePhoto').href})");
    assert.ok(detail.seq.includes("frame "+expected[1]));
    assert.equal(hash(Buffer.from(detail.href.split(",")[1],"base64")),record.media.editorial.sha256);
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",windowsVirtualKeyCode:27});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Escape",windowsVirtualKeyCode:27});
    await until(()=>evaluate("!document.querySelector('#photograph').open"),"close photo with Escape");
  }
  if(record.kind==="industrial"){
    const weights=await evaluate("Array.from(document.querySelectorAll('#weights tr'),r=>Array.from(r.cells,c=>c.textContent))");
    assert.deepEqual(weights.map(r=>r[0]),record.payload_trials.map(t=>t.kg+" kg"));
    assert.deepEqual(weights.map(r=>r[3].startsWith("Placed back")),record.payload_trials.map(t=>t.passed));
    const angles=await evaluate("Array.from(document.querySelectorAll('#jointRows tr'),r=>Array.from(r.cells,c=>c.textContent))");
    assert.equal(angles.length,4);assert.deepEqual(angles[1],["Above-deck pivot",expected[8][1].toFixed(1)+"°",expected[8][5].toFixed(1)+"°"]);
    await click("hingePhoto");
    await until(()=>evaluate("document.querySelector('#photograph').open&&document.querySelector('#fullPhoto').naturalWidth===3840"),"registered deck-pin photograph");
    const href=await evaluate("document.querySelector('#savePhoto').href");
    assert.equal(hash(Buffer.from(href.split(",")[1],"base64")),record.media.hinge_photo.sha256);
    await snap("deck-pivots.jpg");await click("closePhoto");
  }
  await click("play");await until(()=>evaluate("!document.querySelector('#film').paused&&document.querySelector('#film').currentTime>0.12"),"local film decoding and playing");await click("play");
  assert.ok(await evaluate("document.querySelector('#film').paused"));
  const receiverTime=pivot?record.events.returned:record.events.first_receiver;
  await evaluate("document.querySelectorAll('#events button')[3].click()");
  await until(()=>evaluate("!!document.querySelector('#orbit').getContext('webgl2')&&document.querySelector('#orbitMode').getAttribute('aria-pressed')==='true'&&document.querySelector('#error').hidden"),"measured 3D inspection");
  const witness=await seen(),next=record.frames.find(f=>f[0]>=receiverTime-1e-8);assert.equal(witness.seq,next[1]);assert.equal(witness.bits,next[5]);
  await click("raw");assert.ok(await evaluate("document.querySelector('#raw').checked"));await click("raw");
  await evaluate("document.querySelectorAll('#events button')[2].click();document.querySelector('#orbit').focus()");
  await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowRight"});await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowRight"});
  await snap("joints.jpg");
  await click("play");await until(()=>evaluate("Number(document.querySelector('#stamp').dataset.seq)>"+expected[1]),"playing measured link poses");await click("play");
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
  await click("filmMode");await evaluate("document.querySelector('#time').value="+expected[1]+"-1;document.querySelector('#time').dispatchEvent(new Event('input'));window.scrollTo(0,0)");
  await until(()=>evaluate("!document.querySelector('#film').seeking"),"mobile film seek");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  assert.deepEqual(await seen(),inspect);await snap("mobile.jpg");
  let transfer;
  if(record.kind==="industrial"){
    const declared=JSON.parse(await readFile("results/shoulder-transfer/review.json"));
    const supplied=await evaluate("JSON.parse(document.getElementById('relayData').textContent)");
    const {photographs,...series}=supplied;assert.deepEqual(series,declared);
    const optics=JSON.parse(await readFile("results/shoulder-transfer/service-finish/camera.json"));
    for(const [name,tag] of [["carrying","relayCarryingJpeg"],["delivered","relayPlacedJpeg"],["assembly","serviceAssembly"]]){
      const shot=name==="assembly"?optics.assembly:optics.shots[name];
      await evaluate("document.querySelector('[data-service="+name+"]').click()");
      await until(()=>evaluate("document.querySelector('#serviceImage').naturalWidth===3840 && document.querySelector('#serviceTime').textContent.includes('Frame "+shot.seq+"')"),"registered Scout service photograph");
      assert.equal(photographs[name].sha256,shot.sha256);assert.equal(photographs[name].seq,shot.seq);
      const embedded=page.match(new RegExp('id="'+tag+'">([^<]+)<'))[1];
      assert.equal(hash(Buffer.from(embedded,"base64")),shot.sha256);
    }
    await evaluate("document.querySelector('a[href=\"#transfer\"]').click();document.querySelector('#relayEvent').selectedIndex=6;document.querySelector('#relayEvent').dispatchEvent(new Event('change'))");
    await until(()=>evaluate("location.hash==='#transfer' && document.getElementById('relayContact').textContent==='Receiving stand'"),"case fully supported after withdrawal");
    const travel=await evaluate("document.querySelector('#relayX').textContent");
    assert.equal(travel,declared.source.metrics.case_transport_m.toFixed(3)+" m");
    assert.deepEqual(await evaluate("Array.from(document.querySelectorAll('#relayTrials tr'), r=>r.lastElementChild.textContent)"),["Receiver supports case","Receiver supports case","Case stayed at pickup"]);
    await evaluate("document.getElementById('transfer').scrollIntoView({block:'start',behavior:'instant'})");
    await snap("transfer-phone.jpg");
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await evaluate("document.querySelector('#relayEvent').selectedIndex=3;document.querySelector('#relayEvent').dispatchEvent(new Event('change'));document.getElementById('transfer').scrollIntoView({block:'start',behavior:'instant'})");
    assert.equal(await evaluate("document.querySelector('#relayContact').textContent"),"Left pad + Right pad");
    await snap("transfer.jpg");
    const moment=await evaluate("Number(document.querySelector('#relayFrame').value)");
    await click("relayPlay");await until(()=>evaluate("Number(document.querySelector('#relayFrame').value)>"+moment),"advance recorded transfer");await click("relayPlay");
    await evaluate("document.getElementById('relayCameras').open=true");
    await until(()=>evaluate("document.getElementById('relayPhotoPlaced').naturalWidth===3840"),"actual receiver photograph decoded");
    await evaluate("document.querySelector('[data-shot=delivered]').click();document.getElementById('relayCameras').scrollIntoView({block:'start',behavior:'instant'})");
    assert.equal(await evaluate("document.querySelector('#relayClock').textContent"),optics.shots.delivered.time_s.toFixed(2)+" s");
    assert.equal(await evaluate("document.querySelector('#relayContact').textContent"),"Receiving stand");
    await snap("transfer-photos.jpg");
    transfer={run_id:declared.run_id,review_sha256:hash(await readFile("results/shoulder-transfer/review.json")),released_on_receiver:true};
  }
  assert.deepEqual(exceptions,[]);
  const result={schema:"loadwise-pickup-browser/1",kind:record.kind,run_id:record.run_id,page_sha256:hash(bytes),browser:info.product,offline:true,
    windows_px:[[1600,1000],[390,844]],poster:inspect,return_frame:witness,film_sha256:record.media.movie.sha256,...(transfer?{transfer}:{})};
  await writeFile(path.join(out,"receipt.json"),JSON.stringify(result,null,2)+"\n");console.log(JSON.stringify(result));
});
