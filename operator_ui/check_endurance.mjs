// Exercise the actual portable recording on file:// and on its loopback entry.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {fileURLToPath,pathToFileURL} from "node:url";
import path from "node:path";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,html="submission/index.html",out="results/endurance-review/browser"]=process.argv.slice(2);
if(!chrome)throw Error("Pass a host Python executable and a Chromium executable.");
const source=await readFile(html);
const match=source.toString().match(/id="recordData">([^<]+)<\/script>/);
assert.ok(match);
const data=JSON.parse(gunzipSync(Buffer.from(match[1],"base64")));
const sha=b=>createHash("sha256").update(b).digest("hex");
const artifact={page_sha256:sha(source),bytes:source.length,mode:"RECORDED REPLAY",viewports:{},screenshots:{},runs:data.runs.map(r=>r.run_id)};
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({origin,cdp,evaluate,click,info,exceptions})=>{
  artifact.browser=info.product;
  async function snap(name){
    const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
    const bytes=Buffer.from(shot.data,"base64");await writeFile(path.join(out,name+".jpg"),bytes);artifact.screenshots[name]=sha(bytes);
  }
  const change=async(id,value)=>evaluate("(()=>{const el=document.getElementById("+JSON.stringify(id)+");el.value="+JSON.stringify(value)+";el.dispatchEvent(new Event('change'));})()");
  for(const [name,width,height] of [["desktop",1440,900],["phone-viewport",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
    await until(()=>evaluate("document.body?.dataset.ready==='true'"),name+" decoded evidence",30000);
    assert.equal(await evaluate("playing"),false);
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"),"horizontal overflow");
    await until(()=>evaluate("document.getElementById('heroImage').naturalWidth>0"),"photo load");
    await snap(name+"-opening");
    assert.equal(await evaluate("document.querySelector('#inspectNose').hidden"),false);
    await click("inspectNose");await until(()=>evaluate("document.querySelector('#noseInspect').open"),"carrier front inspection");
    const front=await evaluate(`(async()=>{
      const shot=data.hero,photo=document.querySelector('#heroImage'),crop=document.querySelector('#noseCanvas');
      const [x,y,w,h]=shot.front_crop_px,reference=document.createElement('canvas');
      reference.width=photo.naturalWidth;reference.height=photo.naturalHeight;
      const ctx=reference.getContext('2d');ctx.drawImage(photo,0,0);
      const digest=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),n=>n.toString(16).padStart(2,'0')).join('');
      return {full:[photo.naturalWidth,photo.naturalHeight],size:[crop.width,crop.height],crop_px:shot.front_crop_px,
        pixels:await digest(crop.getContext('2d').getImageData(0,0,crop.width,crop.height).data),
        registered:await digest(ctx.getImageData(x,y,w,h).data),stamp:document.querySelector('#noseStamp').textContent};
    })()`);
    assert.deepEqual(front.full,[3840,2160]);assert.deepEqual(front.size,data.hero.front_crop_px.slice(2));
    assert.deepEqual(front.crop_px,data.hero.front_crop_px);assert.equal(front.pixels,front.registered);
    assert.ok(front.stamp.includes("QNX command "+data.hero.command_seq));
    await snap(name+"-front");
    await click("nosePixels");
    assert.equal(await evaluate("document.querySelector('#noseCanvas').getBoundingClientRect().width"),front.size[0]);
    await click("noseFull");
    assert.deepEqual(await evaluate("[document.querySelector('#noseCanvas').width,document.querySelector('#noseCanvas').height]"),front.full);
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    await until(()=>evaluate("!document.querySelector('#noseInspect').open"),"close front detail with Escape");
    await click("film");
    await until(()=>evaluate("document.getElementById('cornerFilm').readyState>=2 && filming"),"actual matched video");
    assert.equal(await evaluate("document.querySelector('#inspectNose').hidden"),true);
    await evaluate("document.getElementById('cornerFilm').pause();stop();document.getElementById('cornerFilm').currentTime=0.8");
    const film=await evaluate("({width:document.getElementById('cornerFilm').videoWidth,left:run.run_id,right:other().run_id,times:data.corner.frames})");
    assert.equal(film.width,1920);assert.equal(film.times,50);assert.notEqual(film.left,film.right);
    assert.equal(sha(await readFile(fileURLToPath(await evaluate("document.getElementById('cornerFilm').src")))),data.corner.sha256);
    await evaluate("document.getElementById('floor').scrollIntoView()");
    if(data.factory_studio){
      await until(()=>evaluate("document.getElementById('factoryPlate').dataset.ready==='true'"),"static factory camera");
      assert.equal(await evaluate("document.getElementById('floor').dataset.display"),"studio");
      await click("factoryOrbitMode");
      assert.equal(await evaluate("document.getElementById('floor').dataset.display"),"orbit");
    }
    await until(()=>evaluate("!!document.getElementById('floorMap').dataset.run"),"3D floor rendered");
    await evaluate("document.querySelector('[data-pin=cell-a]').click()");
    await until(()=>evaluate("document.getElementById('floorMap').dataset.run===run.run_id"),"map-selected receiving A");
    assert.equal(await evaluate("activeStation"),"cell-a");
    await change("deck","low");assert.equal(await evaluate("run.profile"),"low_centered");
    assert.equal(await evaluate("document.querySelector('#inspectNose').hidden"),true);
    assert.equal(await evaluate("document.getElementById('mount').disabled"),true);
    await change("deck","high");await change("mount","offset");
    assert.equal(await evaluate("run.profile"),"raised_offset");
    assert.ok(await evaluate("document.getElementById('bestTitle').textContent==='Payload-aware'"));
    const before=await evaluate("document.getElementById('floorMap').dataset.camera");
    await evaluate("document.getElementById('floorMap').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}))");
    assert.notEqual(await evaluate("document.getElementById('floorMap').dataset.camera"),before);
    await click("mapPlan");assert.equal(await evaluate("document.getElementById('mapPlan').getAttribute('aria-pressed')"),"true");
    await click("mapHome");await click("useBest");await snap(name+"-map");
    await click("scoutPin");assert.equal(await evaluate("mapJob"),"scout");
    await until(()=>evaluate("document.getElementById('floorMap').dataset.run===data.scout.mission"),"measured scout on map");
    assert.ok(await evaluate("data.scout.scout_width_m < data.scout.gap_m && data.scout.carrier_width_m > data.scout.gap_m"));
    await click("sendScout");await until(()=>evaluate("scoutStart!==null"),"dispatch measured scout");await click("sendScout");
    await snap(name+"-scout");await evaluate("document.querySelector('[data-station=cell-a]').click()");
    await evaluate("document.getElementById('decision').scrollIntoView()");
    await snap(name+"-decision");
    await evaluate("document.querySelector('[data-station=cell-b]').click();document.getElementById('main').scrollIntoView()");
    for(const profile of ["low_centered","raised_centered","raised_offset"]){
      await change("profile",profile);
      assert.equal(await evaluate("run.profile"),profile);
      assert.ok(await evaluate("document.querySelectorAll('#results tr').length>=3"));
    }
    await until(()=>evaluate("!!scene || !document.getElementById('viewNotice').hidden"),"measured renderer");
    assert.equal(await evaluate("document.getElementById('viewNotice').hidden"),true);
    await click("intervention");
    const selected=await evaluate("({key:run.key,t:time,proof:JSON.parse(document.getElementById('proof').textContent),idx:idx(run,time),pair:panes().map(x=>x.run.run_id)})");
    const r=data.runs.find(v=>v.run_id===selected.proof.run_id), raw=JSON.parse(await readFile(path.join(r.source,"native.json")));
    assert.equal(raw.run_id,selected.proof.run_id);assert.equal(selected.proof.model_sha256,data.model_sha256);
    assert.equal(selected.proof.applied_command,r.samples[selected.idx][data.fields.indexOf("command")]);
    assert.equal(selected.proof.trace_time_s,selected.t);assert.equal(new Set(selected.pair).size,2);
    const poses=JSON.parse(gunzipSync(await readFile(path.join(r.source,"poses.json.gz"))));
    const frame=poses.frames.find(f=>Math.abs(f.time_s-r.poses[selected.idx][0])<1e-8);
    assert.ok(frame&&frame.poses.every((p,j)=>p.every((v,k)=>Math.abs(v-r.poses[selected.idx][1][j][k])<6e-8)));
    await snap(name+"-comparison");
    await click("sourceShape");assert.equal(await evaluate("raw"),true);
    await click("sourceShape");await click("play");
    await until(()=>evaluate("playing"),"play");await click("play");assert.equal(await evaluate("playing"),false);
    await evaluate("document.getElementById('budget').value='0.1';document.getElementById('budget').dispatchEvent(new Event('input'))");
    assert.ok(!(await evaluate("document.getElementById('results').textContent")).includes("Within budget"));
    const exported=await evaluate(`(async()=>{let blob;const original=URL.createObjectURL;const a=HTMLAnchorElement.prototype.click;try{URL.createObjectURL=b=>{blob=b;return 'blob:inspection';};HTMLAnchorElement.prototype.click=()=>{};document.getElementById('save').click();return JSON.parse(await blob.text());}finally{URL.createObjectURL=original;HTMLAnchorElement.prototype.click=a;}})()`);
    assert.equal(exported.destination.route_id,"cell-b");assert.equal(exported.eligible_policies.length,0);
    assert.equal(await evaluate("document.getElementById('useBest').disabled"),true);
    assert.equal(exported.model_sha256,data.model_sha256);assert.equal(exported.budget_s,.1);assert.ok(exported.trials.length>=3);
    await evaluate("document.getElementById('traffic').scrollIntoView()");
    await until(()=>evaluate("document.getElementById('trafficProof').textContent.includes('traffic-')"),"two-car native receipt");
    assert.ok((await evaluate("document.getElementById('trafficComparison').textContent")).includes("1.76 s"));
    await snap(name+"-traffic");await click("bayClip");
    await until(()=>evaluate("document.getElementById('bayVideo').currentTime>0.1"),"two-car camera decoded");
    await change("trafficCase","blocked-bay");assert.equal(await evaluate("document.getElementById('bayMedia').hidden"),true);
    assert.ok((await evaluate("document.getElementById('trafficStatus').textContent")).includes("Neither delivery"));
    await evaluate("window.factoryHandoffSelect('conveyor',true)");
    await click("endStation");assert.equal(await evaluate("document.getElementById('receiverTicket').disabled"),false);
    const ticket=await evaluate(`(async()=>{let blob;const url=URL.createObjectURL,fn=HTMLAnchorElement.prototype.click;try{URL.createObjectURL=b=>{blob=b;return 'blob:event';};HTMLAnchorElement.prototype.click=()=>{};document.getElementById('receiverTicket').click();return JSON.parse(await blob.text());}finally{URL.createObjectURL=url;HTMLAnchorElement.prototype.click=fn;}})()`);
    assert.equal(ticket.kind,"ready_for_downstream_pickup");assert.equal(ticket.station_id,"cell-b");
    const handoff=data.handoffs.find(h=>h.run_id===ticket.station_run_id),at=handoff.samples.findIndex(s=>s[1]==="COMPLETE");
    assert.equal(ticket.native_command_sequence,handoff.samples[at][8]);assert.equal(ticket.time_sim_s,handoff.samples[at][0]);assert.ok(Math.abs(ticket.time_sim_s-handoff.complete_s)<1e-9);
    assert.deepEqual(ticket.case_position_world_m,handoff.poses[at][1][handoff.links.indexOf("case")].slice(0,3));
    await evaluate("document.getElementById('stationCamera').open=true");
    await until(()=>evaluate("!!document.getElementById('stationMovie').getAttribute('src')"),"station film");
    // The station film plays from its evidence folder; the browser must be given the recorded bytes.
    const station=JSON.parse(await readFile("results/endurance-review/handoff-conveyor/media.json","utf8")).movie;
    assert.equal(sha(await readFile(fileURLToPath(await evaluate("document.getElementById('stationMovie').src")))),station.sha256);
    await evaluate("document.getElementById('stationMovie').play()");
    await until(()=>evaluate("document.getElementById('stationMovie').currentTime>0.08"),"real receiving film decoded");
    await evaluate("document.getElementById('stationMovie').pause();window.factoryHandoffSelect('occupied',true)");
    assert.equal(await evaluate("document.getElementById('stationCamera').hidden&&document.getElementById('receiverTicket').disabled"),true);
    await click("faultReplay");const fault=await evaluate("JSON.parse(document.getElementById('proof').textContent)");
    assert.equal(fault.authority,"Host");assert.equal(fault.applied_target_mps,0);
    artifact.viewports[name]={width,height,turn_run:selected.proof.run_id,turn_command:selected.proof.applied_command,fault_run:fault.run_id,decision_trials:exported.trials.length,
      front_inspection:{photo_sha256:data.hero.sha256,source_run:data.hero.run_id,command:data.hero.command_seq,source_rect_px:front.crop_px,full_size_px:front.full,native_crop_rgba_sha256:front.pixels}};
    await snap(name+"-loss");
  }
  await cdp("Page.navigate",{url:origin+"/endurance"});await until(()=>evaluate("document.body?.dataset.ready==='true'"),"loopback route");await click("intervention");
  await until(()=>evaluate("!!scene || !document.getElementById('viewNotice').hidden"),"loopback renderer");assert.ok(await evaluate("!!scene"));
  await click("film");await until(()=>evaluate("document.getElementById('cornerFilm').readyState>=2"),"loopback video and CSP");
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(artifact,null,2)+"\n");
console.log("PASS offline and loopback inspection, joined source poses, three profiles, budget export, host loss, desktop + phone viewport.");
