// Exercise the published camera desk on a localhost stage; Chromium decodes both real movies.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,rootURL,output] = process.argv.slice(2);
const folder = (python === "--check" ? chrome : output) || "results/endurance-review/twin-mobile-pick/rtx-front-desk";
const media = "results/endurance-review/twin-mobile-pick/rtx-front";
const sha = raw => createHash("sha256").update(raw).digest("hex");
const cameraBytes = await readFile(join(media,"camera.json")), receipt = JSON.parse(cameraBytes);
const check = (actual,id,i) => {
  const record = receipt.frames[i];
  assert.equal(actual.lane,id);
  assert.equal(actual.i,i);
  assert.equal(actual.seq,record.seq);
  assert.equal(actual.clock,record.time_s.toFixed(2)+" s");
  assert.equal(actual.reply,record.native_reply);
  assert.equal(actual.phase,record[id].phase.toLowerCase().replaceAll("_"," "));
  assert.equal(actual.speed,record[id].measured_mps.toFixed(2)+" m/s");
  assert.deepEqual(actual.width_height,[1920,1080]);
  for (const [j,bay] of ["a","b"].entries()) {
    const [x,y]=record[bay].xy_m, [px,py]=actual.map_trucks[j];
    assert.ok(Math.hypot(px-133-56*x,py-130+56*y)<.001,"Both map markers follow the same shutter");
  }
  const expected = Buffer.from(receipt.views[id].grids[i],"hex");
  assert.equal(actual.rgb.length,expected.length);
  const diff = actual.rgb.reduce((s,v,k)=>s+Math.abs(v-expected[k]),0)/expected.length;
  assert.ok(diff<9,"Decoded front camera differs from the recorded shutter: "+diff);
};
const saved = join(folder,"browser.json");
async function verify(r) {
  assert.equal(r.schema,"loadwise-twin-front-desk/1");
  assert.equal(r.native_run,receipt.run_id);
  assert.equal(r.camera_sha256,sha(cameraBytes));
  assert.deepEqual(r.films,Object.fromEntries(Object.entries(receipt.views).map(([id,v])=>[id,v.sha256])));
  assert.deepEqual(r.cold_media,[]);
  assert.equal(r.opened_separately,true);
  assert.equal(r.dispatch_preserved,true);
  assert.equal(r.pause_held,true);
  assert.equal(r.other_film_on_open,false);
  assert.ok(r.mobile_layout && r.mobile_native_controls);
  check(r.desktop.a,"a",r.evidence_shutter);
  check(r.desktop.b,"b",r.evidence_shutter);
  check(r.mobile,"b",r.evidence_shutter);
  assert.deepEqual(r.errors,[]);
  for (const [name,hash] of Object.entries(r.screen_sha256)) assert.equal(sha(await readFile(join(folder,name))),hash);
}
if (python === "--check") {
  await verify(JSON.parse(await readFile(saved)));
} else {
  const base=new URL(rootURL), desk="submission/Twin-Front-Replay.html";
  assert.ok(["127.0.0.1","localhost","[::1]"].includes(base.hostname) && base.pathname.endsWith("/"));
  const manifest=await(await fetch(new URL("manifest.json",base))).json();
  for(const v of Object.values(receipt.views)) assert.equal(manifest.files[media+"/"+v.file].sha256,v.sha256);
  const r={schema:"loadwise-twin-front-desk/1",native_run:receipt.run_id,camera_sha256:sha(cameraBytes),
    films:Object.fromEntries(Object.entries(receipt.views).map(([id,v])=>[id,v.sha256])),
    evidence_shutter:128,desktop:{},screen_sha256:{}};
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    r.browser=info.product;
    const visit=p=>cdp("Page.navigate",{url:new URL(p,base).href});
    const wait=(expr,label)=>until(()=>evaluate(expr).catch(()=>false),label);
    const screen=async name=>{
      // Let the native paused controls finish their post-seek buffering animation.
      await wait("picture.readyState>=3 && !picture.seeking && picture.paused","paused screenshot ready");
      await new Promise(resolve=>setTimeout(resolve,1300));
      const picture=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:88})).data,"base64");
      await writeFile(join(folder,name),picture);r.screen_sha256[name]=sha(picture);
    };
    const inspect=()=>evaluate(`(()=>{
      const v=document.querySelector("video"),c=document.createElement("canvas");c.width=v.videoWidth;c.height=v.videoHeight;
      const ctx=c.getContext("2d");ctx.drawImage(v,0,0);
      const source=ctx.getImageData(0,0,c.width,c.height).data, rgb=new Array(16*9*3).fill(0);
      // Match the original capture's 16x9 area averages. GPU canvas minification
      // may select individual texels and cannot stand in for a 120x120 pixel average.
      const n=c.width/16,m=c.height/9;
      for(let y=0;y<c.height;y++) for(let x=0;x<c.width;x++){
        const j=3*(Math.floor(y/m)*16+Math.floor(x/n)),k=4*(y*c.width+x);
        for(let h=0;h<3;h++)rgb[j+h]+=source[k+h];
      }
      for(let j=0;j<rgb.length;j++)rgb[j]=Math.round(rgb[j]/(m*n));
      return {lane:document.querySelector("[aria-pressed=true]").id.slice(-1),i:Number(plan.dataset.shutter),
        seq:Number(plan.dataset.seq),reply:packet.textContent,phase:phase.textContent,speed:speed.textContent,
        map_trucks:Array.from(plan.querySelectorAll("g"),g=>{const t=g.transform.baseVal.getItem(0).matrix;return [t.e,t.f];}),
        clock:clock.textContent,width_height:[v.videoWidth,v.videoHeight],rgb};
    })()`);
    const still=async()=>{
      await evaluate("picture.pause();picture.currentTime="+(r.evidence_shutter+.12)/receipt.fps+"; true");
      await wait("picture.paused && !picture.seeking && picture.readyState>=2 && Number(plan.dataset.shutter)==="+r.evidence_shutter,"mapped target shutter");
    };
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,mobile:false,deviceScaleFactor:1});
    await visit("submission/Fleet-Orders.html?drive=curves");
    await wait("window.squareFleetInspection && !deliverySend.disabled && document.getElementById('mapTwinFrontReplay')","dispatch desk");
    await evaluate("deliverySend.click()");
    await wait("squareFleetInspection().history.length===1","first dispatch");
    const order=await evaluate("JSON.stringify(squareFleetInspection().history[0])");
    r.cold_media=await evaluate("performance.getEntriesByType('resource').map(x=>x.name).filter(x=>x.includes('/rtx-front/'))");
    await evaluate("deliveryEvidence.open=true;mapTwinFrontReplay.focus()");
    for(const type of ["keyDown","keyUp"]) await cdp("Input.dispatchKeyEvent",{type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
    const child=await until(async()=>(await cdp("Target.getTargets")).targetInfos.find(t=>t.url.includes("Twin-Front-Replay")),"separate replay tab");
    r.opened_separately=child.type==="page";
    await cdp("Target.closeTarget",{targetId:child.targetId});
    r.dispatch_preserved=order===await evaluate("JSON.stringify(squareFleetInspection().history[0])");
    await visit(desk);
    await wait("load.hidden && picture.readyState>=2","camera A decoded");
    r.other_film_on_open=await evaluate("performance.getEntriesByType('resource').some(x=>x.name.endsWith('front-b.mp4'))");
    await still();r.desktop.a=await inspect();check(r.desktop.a,"a",r.evidence_shutter);
    await screen("desktop-a.jpg");
    await evaluate("document.getElementById('cab-b').click()");
    await wait("load.hidden && !picture.seeking && picture.dataset.recording?.endsWith('front-b.mp4') && picture.readyState>=2","camera B at matched time");
    r.desktop.b=await inspect();check(r.desktop.b,"b",r.evidence_shutter);
    r.pause_held=await evaluate("new Promise(ok=>setTimeout(()=>ok(picture.paused && plan.dataset.shutter==="+JSON.stringify(String(r.evidence_shutter))+"),330))");
    await evaluate("picture.play()");await wait("Number(plan.dataset.shutter)>135","film and map advance");
    await evaluate("document.getElementById('cab-a').click()");
    await wait("!picture.paused && !picture.seeking && load.hidden && picture.dataset.recording?.endsWith('front-a.mp4') && Number(plan.dataset.shutter)>141","running lens switch");
    await evaluate("picture.pause()");
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,mobile:true,deviceScaleFactor:1});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:2});
    await visit(desk+"?visit=touch#forklift-2");
    await wait("load.hidden && picture.dataset.recording?.endsWith('front-b.mp4') && picture.readyState>=2","mobile camera B");
    await still();r.mobile=await inspect();check(r.mobile,"b",r.evidence_shutter);
    r.mobile_layout=await evaluate("document.documentElement.scrollWidth<=innerWidth && plan.getBoundingClientRect().width>100");
    r.mobile_native_controls=await evaluate("picture.controls && picture.playsInline");
    await screen("mobile-b.jpg");
    r.errors=[...exceptions];
  });
  await verify(r);
  await writeFile(saved,JSON.stringify(r,null,2)+"\n");
}
console.log("PASS recorded cab lenses, decoded images, QNX shutters, map clock and separate dispatch tab");
