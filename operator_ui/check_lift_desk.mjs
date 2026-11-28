import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,readFile,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {fileURLToPath} from "node:url";

// Exercise the real controls, CSV observations, captured films and browser download offline.
export async function checkLiftDesk({cdp,evaluate,wait,tap,top,shot,name,records,checkFilms=true}) {
  const snapshot={platform:{},forklift:{},station:{},export_verified:false};
  const click=selector=>tap(top(selector),selector);
  const text=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).textContent`);
  const seek=time=>evaluate(`(()=>{const input=document.querySelector(".lift-timeline input");input.value=${time};input.dispatchEvent(new Event("input"));return +input.value;})()`);
  const presented=async selector=>{
    if (!await evaluate(`Boolean(document.querySelector(${JSON.stringify(selector)})?.getAttribute("src"))`)) return;
    await wait(()=>evaluate(`(()=>{const v=document.querySelector(${JSON.stringify(selector)});return v.readyState>=2 && !v.seeking && v.parentElement.getAttribute("aria-busy")!=="true";})()`),"decoded seek in "+selector);
    await evaluate('new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))');
  };
  const checkFilm=async(selector, clipKey, run)=>{
    if(!checkFilms && !await evaluate(`Boolean(document.querySelector(${JSON.stringify(selector)})?.getAttribute("src"))`))return null;
    await wait(()=>evaluate(`(()=>{const v=document.querySelector(${JSON.stringify(selector)});return v && v.readyState>=2 && !v.seeking && v.videoWidth===1920 && v.videoHeight===1080;})()`),name+" decoded "+clipKey);
    const manifest=JSON.parse(await readFile("results/lift-height-review/media.json","utf8"));
    const shot=manifest.clips[clipKey];
    assert.equal(shot.source_run,run);
    // An offline page plays the film from its evidence folder. A file URL cannot be fetched, so hash the
    // decoded file itself and require it to be the recorded film the manifest names.
    const source=await evaluate(`document.querySelector(${JSON.stringify(selector)}).currentSrc`);
    const recorded=path.resolve("results/lift-height-review/"+shot.video);
    let shown;
    if(source.startsWith("file:")){
      assert.equal(path.resolve(fileURLToPath(source)),recorded,clipKey+" plays its recorded film");
      shown=createHash("sha256").update(await readFile(fileURLToPath(source))).digest("hex");
    }else{
      shown=await evaluate(`(async()=>{const v=document.querySelector(${JSON.stringify(selector)});const buffer=await (await fetch(v.currentSrc)).arrayBuffer();return [...new Uint8Array(await crypto.subtle.digest("SHA-256",buffer))].map(n=>n.toString(16).padStart(2,"0")).join("");})()`);
    }
    assert.equal(shown,shot.video_sha256);
    assert.equal(shown,createHash("sha256").update(await readFile(recorded)).digest("hex"));
    return shown;
  };
  const compareCSV=async(folder,at,fields)=>{
    const rows=(await readFile(folder+"/trace.csv","utf8")).trim().split(/\r?\n/).map(s=>s.split(","));
    const header=rows.shift();const i=header.indexOf("time_s");
    const selected=rows.find(row=>Math.abs(+row[i]-at)<1e-6);
    assert.ok(selected,folder+" sample "+at);
    return fields.map(f=>selected[header.indexOf(f)]);
  };
  await click(".wh-lift");
  await wait(()=>evaluate('document.querySelector(".lift-desk").open && location.hash==="#cargo/platform"'),name+" onboard platform entry");
  assert.equal(await evaluate('document.querySelector("[data-mode=platform]").getAttribute("aria-pressed")'),"true");
  for(const key of ["high","low"]){
    await click('[data-platform-run="'+key+'"]');
    const folder="results/platform-lift/qnx-"+key, mission=JSON.parse(await readFile(folder+"/mission.json","utf8"));
    const at=mission.turn.time_s, t=await seek(at);
    const row=await compareCSV(folder,t,["stroke_m","deck_z_m","cargo_z_m"]);
    const mm=row.map(v=>Math.round(+v*1000));
    assert.equal(await text(".lift-stroke strong"),String(mm[0]));
    assert.equal(await text('[data-platform="deck"]'),mm[1]+" mm");
    assert.equal(await text('[data-platform="cargo"]'),mm[2]+" mm");
    assert.equal(await evaluate('document.querySelector(".lift-platform").dataset.run'),mission.run);
    assert.ok((await text('[data-result="'+key+'"]')).includes(mission.turn.approved_mps.toFixed(2)+" m/s"));
    const film=await checkFilm(".lift-platform-camera video:not([hidden])",key==="high"?"platform":"platform-low",mission.run);
    snapshot.platform[key]={run_id:mission.run,video_sha256:film,turn_target_mps:mission.turn.approved_mps,dock_s:mission.events.dock};
    if(key==="high"){
      await evaluate('document.querySelector(".lift-desk").scrollTop=0;true');
      await shot(name+"-platform-lift");
      if(records.platform.trials.high.media?.detail) {
        const details=records.platform.trials.high.media.detail;
        await click(".lift-linkage");
        await wait(()=>evaluate('document.querySelector(".lift-platform-still").naturalWidth===1920 && !document.querySelector(".lift-platform-still").hidden'),name+" true linkage inspection frame");
        assert.equal(await evaluate('Number(document.querySelector(".lift-platform").dataset.sampleTime)'),details.time_s);
        const jpeg=await evaluate('document.querySelector(".lift-platform-still").src');
        assert.ok(jpeg===details.src);
        assert.ok(Buffer.from(jpeg.split(",")[1],"base64").equals(await readFile("results/lift-height-review/platform-linkage.jpg")));
        await shot(name+"-platform-linkage");await click(".lift-linkage");
      }
      const lower=mission.events.lower;
      await seek(lower+.4); const before=+(await text(".lift-stroke strong"));
      await seek(mission.events.end); assert.ok(+(await text(".lift-stroke strong")) < before-200,"real vertical return on deck");
    }
  }
  const downloadDir=await mkdtemp(path.join(tmpdir(),"loadwise-lift-export-"));
  const download=path.join(downloadDir,"loadwise-lift-platform.json");
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloadDir});
  try{
    await click(".lift-details summary"); await click(".lift-save");
    const exported=await wait(async()=>{try{return JSON.parse(await readFile(download,"utf8"));}catch{return null;}},name+" telemetry downloaded");
    assert.equal(exported.schema,"loadwise-lift-telemetry/1");assert.equal(exported.mode,"platform");
    for(const key of ["low","high"]){
      // JSON encodes negative floating zero as zero in browser downloads.
      assert.equal(JSON.stringify(exported.trials[key].samples),JSON.stringify(records.platform.trials[key].samples));
      assert.ok(!("media" in exported.trials[key]));
    }
    snapshot.export_verified=true;
    await click(".lift-details summary");
  }finally{
    await cdp("Browser.setDownloadBehavior",{behavior:"default"});
    await unlink(download).catch(()=>{});await rmdir(downloadDir).catch(()=>{});
  }
  await click('[data-mode="missions"]');await click('[data-height="both"]');await seek(5.2);
  for(const key of ["low","high"]){
    const folder="results/forklift/qnx-"+key, m=JSON.parse(await readFile(folder+"/mission.json","utf8"));
    const [travel,clearance]=await compareCSV(folder,5.2,["fork_q_m","pallet_bottom_m"]);
    const card='.lift-card[data-trial="'+key+'"]';
    assert.equal(await text(card+' [data-reading="carriage"]'),Math.round(+travel*1000)+" mm");
    assert.equal(await text(card+' [data-reading="clearance"]'),Math.round(+clearance*1000)+" mm");
    snapshot.forklift[key]={run_id:m.run_id,video_sha256:await checkFilm(card+" video",key,m.run_id)};
  }
  await click(".lift-play");
  await wait(()=>evaluate('document.querySelector(".lift-desk").dataset.playing==="true" && +document.querySelector(".lift-timeline input").value>5.35'),name+" synchronized playback");
  await click(".lift-play");
  await seek(7.96);
  await Promise.all(["low","high"].map(key=>presented('.lift-card[data-trial="'+key+'"] video')));
  await evaluate('document.querySelector(".lift-desk").scrollTop=0;true');
  await shot(name+"-forklift-comparison");
  await click('[data-height="low"]');
  assert.equal(await evaluate('document.querySelector(".lift-card[data-trial=high]").hidden'),true);
  await click('[data-mode="cycle"]');
  const m=JSON.parse(await readFile("results/lift-cycle/2ms/mission.json","utf8"));
  for(const at of [2.8,6.8,10.8,13.8]){
    await seek(at);
    const [travel,clearance]=await compareCSV("results/lift-cycle/2ms",at,["fork_q_m","pallet_bottom_m"]);
    assert.equal(await text('.lift-cycle [data-reading="carriage"]'),Math.round(+travel*1000)+" mm");
    assert.equal(await text('.lift-cycle [data-reading="clearance"]'),Math.round(+clearance*1000)+" mm");
  }
  snapshot.station={run_id:m.run_id,video_sha256:await checkFilm(".lift-cycle-media video","fork-cycle",m.run_id)};
  const dims=await evaluate('(()=>{const d=document.querySelector(".lift-desk");return [d.scrollWidth,d.clientWidth,d.getBoundingClientRect().width,innerWidth];})()');
  assert.ok(dims[0]<=dims[1]+1 && dims[2]<=dims[3],"lift desk fits "+name);
  await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
  await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
  await wait(()=>evaluate('!document.querySelector(".lift-desk").open&&location.hash==="#cargo/warehouse"'),name+" close returns to warehouse");
  return snapshot;
}
