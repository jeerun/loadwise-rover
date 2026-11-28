// Exercise the photographic and moving views against the actual offline traffic journals.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

// A local file the page loaded, named relative to the checkout (never as a workstation path).
function checkoutFile(href){
  assert.ok(href.startsWith("file:"),"Expected a local evidence file: "+href);
  const relative=path.relative(process.cwd(),fileURLToPath(href)).replaceAll("\\","/");
  assert.ok(relative&&!relative.startsWith("..")&&!path.isAbsolute(relative),"Film outside the checkout: "+href);
  return relative;
}

const [python,chrome,html="submission/index.html",output="results/endurance-review/working-hall/browser"]=process.argv.slice(2);
if(!chrome&&python!=="--check")throw Error("Supply the project Python and Chromium executables or --check.");
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
const raw=await readFile(html), page=raw.toString("utf8");
const model=JSON.parse(gunzipSync(Buffer.from(page.match(/id="recordData">([^<]+)/)[1],"base64")));
const photos="results/endurance-review/working-hall";
const manifest=await readFile(path.join(photos,"camera.json"));
assert.equal(hash(manifest),model.working_hall.receipt_sha256);
const metadata=JSON.parse(manifest);
const observed=model.traffic.find(trial=>trial.key==="rolling-pass");
const packets=gunzipSync(await readFile(path.join(metadata.source,"exchange.ndjson.gz")))
  .toString("utf8").trim().split(/\r?\n/).map(line=>JSON.parse(line));
const fall=JSON.parse(await readFile("results/industrial-retention/active-1ms/receipt.json","utf8"));
const recovery=await readFile(path.join(path.dirname(html),"Recovery.html"));
const selfRightFile="results/industrial-retention/motion/self-right.mp4";
const url=pathToFileURL(path.resolve(html)).href;
await mkdir(output,{recursive:true});
const result={schema:"loadwise-working-hall-browser/1",page_sha256:hash(raw),camera_sha256:hash(manifest),
  run_id:observed.run_id,recovery_page_sha256:hash(recovery),offline:true,viewports:{},screenshots:{}};

async function verify(report) {
  assert.equal(report.schema,result.schema);assert.equal(report.page_sha256,hash(raw));
  assert.equal(report.camera_sha256,hash(manifest));assert.equal(report.run_id,observed.run_id);
  assert.equal(report.recovery_page_sha256,hash(recovery));assert.equal(report.self_right_film_sha256,hash(await readFile(selfRightFile)));
  assert.ok(report.offline);assert.ok(report.browser);assert.deepEqual(Object.keys(report.viewports),["desktop","mobile"]);
  for(const [size,viewport] of Object.entries(report.viewports)){
    assert.deepEqual(viewport.size,size==="desktop"?[1440,900]:[390,844]);
    assert.ok(model.bay_camera.sequence.some(frame=>frame.seq===viewport.movie_sample));
    assert.equal(viewport.primary_fall_run,fall.run_id);assert.equal(viewport.control_room_fall_run,fall.run_id);
    for(const name of ["hall","carriers"]){
      const photo=viewport.views[name],section=metadata[name],row=observed.rows[photo.seq-1];
      assert.equal(photo.seq,section.seq);assert.equal(photo.time_s,row[0]);assert.equal(photo.permit,packets[photo.seq-1].reply);
      assert.equal(photo.physical_pose_sha256,section.pose_sha256);
      assert.equal(photo.sha256,hash(await readFile(path.join(photos,section.file))));
    }
    for(const [name,key] of [["shelf","raised"],["conveyor","conveyor"]]){
      const handoff=viewport.receiving[name],station=model.handoffs.find(h=>h.key===key);
      assert.deepEqual([handoff.station,handoff.run_id,handoff.arrival,handoff.receipt],
        [station.station,station.run_id,station.arrival,station.receipt_sha256]);
      const sample=station.samples[handoff.terminal_seq-1];assert.ok(handoff.receiver_contact&&sample[5]);
      assert.equal(sample[1],"COMPLETE");assert.ok(Math.abs(station.complete_s-sample[0])<1e-9);
      const film="results/endurance-review/handoff-"+name+"/handoff.mp4";
      assert.equal(handoff.movie_file,film);assert.equal(handoff.movie_sha256,hash(await readFile(film)));
    }
  }
  assert.deepEqual(Object.keys(report.screenshots).sort(),["carriers-mobile.jpg","hall.jpg"]);
  for(const [image,digest] of Object.entries(report.screenshots))
    assert.equal(hash(await readFile(path.join(output,image))),digest);
}
if(python==="--check"){
  await verify(JSON.parse(await readFile(path.join(output,"receipt.json"))));
  console.log("PASS current offline page, two genuine 4K images, joined traffic, destination handoffs and recovery links.");
  process.exit(0);
}
await withBrowser(python,chrome,async({cdp,evaluate,click,info,exceptions})=>{
  result.browser=info.product;
  await cdp("Network.enable");
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const ready=()=>until(()=>evaluate("document.body?.dataset.ready==='true' && !!document.querySelector('#trafficProof')?.textContent"),"offline traffic scene");
  async function selectPhoto(name) {
    const meta=metadata[name], packet=packets[meta.seq-1], row=observed.rows[meta.seq-1];
    await evaluate("document.querySelector('[data-bay-shot="+name+"]').click()");
    await until(()=>evaluate("document.querySelector('#workingPlate').decode().then(()=>true)"),"decoded "+name);
    const view=await evaluate(`(async()=>{
      const img=document.querySelector('#workingPlate'),save=document.querySelector('#workingFull');
      const bytes=Uint8Array.from(atob(img.currentSrc.split(',')[1]),c=>c.charCodeAt(0));
      const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
      return {size:[img.naturalWidth,img.naturalHeight],sha,pressed:document.querySelector('#workingViews [aria-pressed=true]').dataset.bayShot,
        proof:JSON.parse(document.querySelector('#trafficProof').textContent),permit:document.querySelector('#workingPermit').textContent,
        time:document.querySelector('#trafficTime').valueAsNumber,download:save.href===img.currentSrc?save.download:null,
        visible:!img.hidden&&!img.closest('#bayMedia').hidden&&!save.hidden};
    })()`);
    assert.deepEqual(view.size,[3840,2160]);assert.ok(view.visible);
    assert.equal(view.sha,hash(await readFile(path.join(photos,meta.file))));assert.equal(view.sha,meta.sha256);
    assert.equal(view.download,"LoadWise-"+name+"-"+meta.seq+".jpg");assert.equal(view.pressed,name);
    assert.equal(view.proof.native_reply,packet.reply);assert.equal(view.proof.physical_pose_sha256,meta.pose_sha256);
    assert.equal(view.proof.camera_sha256,view.sha);assert.equal(view.proof.sample,meta.seq);
    assert.equal(view.proof.run,observed.run_id);assert.equal(view.proof.simulation_s,row[0]);assert.equal(view.time,row[0]);
    assert.equal(view.proof.measured_envelope_clearance_m,row[11]);assert.ok(view.permit.includes("QNX permit "+meta.seq));
    return {time_s:view.time,seq:meta.seq,sha256:view.sha,physical_pose_sha256:meta.pose_sha256,permit:packet.reply};
  }
  async function openFall(anchor) {
    await click(anchor);
    await until(()=>evaluate("location.hash==='#self-right' && document.querySelector('#proof')?.textContent.includes("+JSON.stringify(fall.run_id)+") && document.querySelector('#recoveryFilm')?.open && document.querySelector('#selfRightPlayer')?.videoWidth===1920"),"measured self-righting film");
    result.self_right_film_sha256=await evaluate(`(async()=>{
      const bytes=await (await fetch(document.querySelector('#selfRightPlayer').currentSrc)).arrayBuffer();
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
    })()`);
    assert.equal(result.self_right_film_sha256,hash(await readFile(selfRightFile)));
    assert.ok(await evaluate("document.querySelector('#impactTab').getAttribute('aria-pressed')==='true' && document.querySelector('#hopTab').getAttribute('aria-pressed')==='false' && document.querySelector('#trial').value==='active-1ms'"));
    await evaluate("[...document.querySelectorAll('#filmEvents button')].find(b=>b.textContent==='Struts on floor').click()");
    await until(()=>evaluate("document.querySelector('#filmState').dataset.seq==='76'"),"actual ground contact at 3.04 s");
    return fall.run_id;
  }
  async function openHandoff(anchor,key) {
    const trial=model.handoffs.find(h=>h.key===key), clip=model.station_cameras[key];
    const optical=key==="raised"?"handoff-shelf":"handoff-conveyor";
    const media=JSON.parse(await readFile("results/endurance-review/"+optical+"/media.json","utf8"));
    await click(anchor);
    await until(()=>evaluate("document.querySelector('#stationCamera').open && !!document.querySelector('#stationMovie').getAttribute('src') && location.hash==='#shelftransfer'"),"destination film ready");
    // 'none' preload is deliberate. Seek in the real media only after simulating the operator pressing play.
    assert.ok(await evaluate("document.querySelector('#stationMovie').paused"));
    // The page plays the recorded film from its evidence folder: hash the file the browser was given.
    const movieFile=checkoutFile(await evaluate("document.querySelector('#stationMovie').src"));
    assert.equal(movieFile,"results/endurance-review/"+optical+"/"+media.movie.file);
    const pageClip=hash(await readFile(movieFile));
    assert.equal(pageClip,media.movie.sha256);
    await evaluate("document.querySelector('#stationMovie').play()");
    await until(()=>evaluate("document.querySelector('#stationMovie').currentTime>.05"),"decoded receiving footage");
    await evaluate("document.querySelector('#stationMovie').pause()");
    assert.equal(await evaluate("JSON.parse(document.querySelector('#proof').textContent).run_id"),trial.arrival);
    assert.equal(clip.run_id,trial.run_id);assert.equal(media.run_id,trial.run_id);
    await click("endStation");
    const observed=await evaluate("({source:JSON.parse(document.querySelector('#handoffProof').textContent),contact:document.querySelector('#handoffContact').textContent,confirmed:document.querySelector('#shelftransfer').dataset.received,feedback:document.querySelector('#handoffNext').textContent})");
    assert.equal(observed.source.run_id,trial.run_id);assert.equal(observed.source.arrival_run_id,trial.arrival);
    assert.equal(observed.contact,"Contact measured");assert.equal(observed.confirmed,"true");
    assert.match(observed.feedback,key==="raised"?/stored on the receiving shelf/i:/available for downstream pickup/i);
    return {station:trial.station,run_id:trial.run_id,arrival:trial.arrival,receipt:observed.source.receipt_sha256,
      movie_file:movieFile,movie_sha256:pageClip,terminal_seq:observed.source.source_seq,receiver_contact:true};
  }
  for(const [label,width,height] of [["desktop",1440,900],["mobile",390,844]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:url+"#traffic"});await ready();
    const entry={size:[width,height],views:{}};result.viewports[label]=entry;
    for(const name of ["hall","carriers"]) {
      entry.views[name]=await selectPhoto(name);
      if((label==="desktop"&&name==="hall")||(label==="mobile"&&name==="carriers")) {
        await evaluate("document.querySelector('#traffic').scrollIntoView({block:'start',behavior:'instant'})");
        assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"),"horizontal overflow");
        const file=label==="desktop"?"hall.jpg":"carriers-mobile.jpg";
        const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:87});
        const bytes=Buffer.from(shot.data,"base64");await writeFile(path.join(output,file),bytes);result.screenshots[file]=hash(bytes);
      }
    }
    await click("bayClip");
    await until(()=>evaluate("document.querySelector('#bayVideo').currentTime>0.1 && !document.querySelector('#bayVideo').hidden"),"original moving encounter");
    await click("bayClip");
    entry.movie_sample=await evaluate("JSON.parse(document.querySelector('#trafficProof').textContent).sample");
    assert.ok(model.bay_camera.sequence.some(frame=>frame.seq===entry.movie_sample),"movie source sample");
    await evaluate("const s=document.querySelector('#trafficTime');s.value=2;s.dispatchEvent(new Event('input'))");
    assert.ok(await evaluate("document.querySelector('#bayMedia').hidden && !('camera_sha256' in JSON.parse(document.querySelector('#trafficProof').textContent))"));
    const other= model.traffic.find(t=>t.key.includes("blocked"));
    await evaluate("document.querySelector('#trafficCase').value="+JSON.stringify(other.key)+";document.querySelector('#trafficCase').dispatchEvent(new Event('change'))");
    assert.ok(await evaluate("document.querySelector('#workingViews').hidden && document.querySelector('#bayMedia').hidden"));
    assert.equal(await evaluate("JSON.parse(document.querySelector('#trafficProof').textContent).run"),other.run_id);
    entry.receiving={shelf:await openHandoff("watchShelf","raised"),conveyor:await openHandoff("watchConveyor","conveyor")};
    assert.deepEqual(await openHandoff("trafficUnload","conveyor"),entry.receiving.conveyor);
    entry.primary_fall_run=await openFall("recoveryLink");
    await cdp("Page.navigate",{url:url+"#control-room"});await ready();
    await until(()=>evaluate("document.querySelector('#control-room').open"),"open control room");
    await click("roomTrafficLink");
    await until(()=>evaluate("!document.querySelector('#control-room').open&&location.hash==='#traffic'&&document.activeElement.dataset.bayShot==='hall'"),"focus passing-aisle camera");
    await click("roomEntry");entry.control_room_fall_run=await openFall("roomRecoveryLink");
  }
  assert.deepEqual(exceptions,[]);
});
await verify(result);
await writeFile(path.join(output,"receipt.json"),JSON.stringify(result,null,2)+"\n");
console.log("PASS two decoded 4K photographs, native motion and blocked encounter, plus both self-righting links on two viewports.");
