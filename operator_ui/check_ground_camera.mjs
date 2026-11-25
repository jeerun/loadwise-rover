// Exercise the photographed and moving camera inside the actual shipped operator page.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const args=process.argv.slice(2),check=args[0]==="--check"||args[0]==="--check-public";
const page=resolve("submission/Ground-Freight.html"),root=resolve("results/endurance-review/factory-square");
const folder=join(root,"ground-optics"),cameraBytes=await readFile(join(folder,"camera.json"));
const camera=JSON.parse(cameraBytes),report=JSON.parse(await readFile("results/endurance-v2/ground-freight/report.json"));
const frames=report.cases.occupied.frames,sha=b=>createHash("sha256").update(b).digest("hex");
const film=camera.movie.frames,brake=film.find(f=>f.occupied&&f.v_m_s>0&&f.command_m_s===0);
const stopped=film.find(f=>f.tick>brake.tick&&f.occupied&&f.v_m_s===0);
const restart=film.find(f=>f.tick>stopped.tick&&!f.occupied&&f.command_m_s>0);
const guideEvents=[brake,stopped,restart,film.find(f=>f.tick>restart.tick&&f.release_permit)];
const url=args[2]||pathToFileURL(page).href,remote=args[0]==="--check-public"||url.startsWith("https:");
const out=resolve(args[3]||join(root,remote?"online/ground-camera":"ground-camera"));
const pageHash=sha(await readFile(page)),source=remote?url:"submission/Ground-Freight.html";
const receipt={schema:"loadwise-ground-camera-browser/1",run_id:report.run_id,camera_sha256:sha(cameraBytes),page_sha256:pageHash,source,views:{},images:{}};
function verifySample(q){
  assert.equal(q.view,"capture");assert.equal(q.case_id,"occupied");assert.equal(q.run_id,report.run_id);
  assert.equal(q.optics.source_tick,q.frame_index);assert.deepEqual(q.frame,frames[q.frame_index]);
  assert.equal(q.optics.camera_sha256,receipt.camera_sha256);
}
async function verify(rec){
  for(const k of ["schema","run_id","camera_sha256","page_sha256"])assert.equal(rec[k],receipt[k]);
  if(remote){assert.match(rec.source,/^https:/);assert.equal(rec.application_html_sha256,pageHash);
    assert.match(rec.served_page_sha256,/^[0-9a-f]{64}$/);
    for(const asset of [...Object.values(camera.views),camera.movie])assert.equal(rec.media_sha256[asset.file],asset.sha256);}
  for(const name of ["desktop","phone"]){
    const v=rec.views[name];assert.ok(v.fits&&v.trusted&&v.other_case_uses_its_own_scene);
    assert.equal(v.guide.length,guideEvents.length);
    for(const [i,q] of v.guide.entries()){
      verifySample(q);assert.equal(q.frame_index,guideEvents[i].tick);assert.ok(q.note.length>10&&q.inputTrusted);
      assert.equal(q.optics.kind,"guide");assert.deepEqual(q.decoded,[1920,1080]);assert.ok(q.movieUnloaded);
      const wire=q.reply.split(" ");assert.equal(+wire[3],q.frame.seq);assert.equal(wire[4],q.frame.reason);
      assert.equal(+wire[5],Math.round(q.frame.command_m_s*1000));assert.equal(wire[7],q.frame.release_permit?"1":"0");
    }
    assert.deepEqual(v.movie_dimensions,camera.movie.dimensions);assert.equal(v.plan_tick,v.seek.frame_index);
    assert.equal(v.camera_return_tick,v.plan_tick);
    assert.ok(Math.abs(v.duration-camera.movie.frames.length/camera.movie.fps)<.08);
    assert.ok(v.playback_end.frame_index>v.playback_start.frame_index);
    for(const [k,q] of Object.entries(v.photos)){
      verifySample(q);assert.equal(q.frame_index,camera.views[k].tick);assert.deepEqual(q.dimensions,camera.views[k].dimensions);
      assert.ok(q.visible&&q.file.endsWith("/"+camera.views[k].file));
    }
    for(const q of [v.playback_start,v.playback_end,v.seek]){
      verifySample(q);assert.equal(q.optics.kind,"movie");assert.equal(q.frame_index,camera.movie.frames[q.optics.video_frame].tick);
    }
    const pic=name+".jpg";assert.equal(sha(await readFile(join(out,pic))),rec.images[pic]);
    if(name==="desktop")assert.equal(sha(await readFile(join(out,"braking.jpg"))),rec.images["braking.jpg"]);
  }
}
if(check){await verify(JSON.parse(await readFile(join(out,"browser.json"))));console.log("PASS floor camera, native samples and decoded film");process.exit(0);}
assert.ok(args[0]&&args[1],"PYTHON CHROME [URL] [OUT]");
await mkdir(out,{recursive:true});
await withBrowser(args[0],args[1],async({cdp,evaluate,exceptions,info})=>{
  receipt.browser=info.product;
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
    await cdp("Page.navigate",{url});
    await until(()=>evaluate("!!window.groundFreightInspection && groundFreightInspection().view==='capture' && document.getElementById('cameraStill').naturalWidth>0"),"first real camera");
    await evaluate("window.opticalClicks=[];document.addEventListener('click',e=>{if(e.isTrusted)opticalClicks.push(e.target.id||e.target.dataset.camera);},true)");
    const snapshot=()=>evaluate("groundFreightInspection()");
    async function tap(selector){
      const p=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.scrollIntoView({block:"center",behavior:"instant"});const b=e.getBoundingClientRect(),x=b.left+b.width*.5,y=b.top+b.height*.5;if(!e.contains(document.elementFromPoint(x,y)))return null;return {x,y};})()`);
      assert.ok(p,"Unreachable "+selector);
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[p]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...p});
    }
    const v={photos:{},width,height,guide:[]};
    assert.equal(await evaluate("document.getElementById('guide').textContent"),"See why it brakes");
    for(const event of guideEvents){
      await tap("#guide");await until(async()=>(await snapshot()).frame_index===event.tick&&
        await evaluate("(()=>{const p=document.getElementById('cameraStill');return !document.getElementById('guideNote').hidden && !p.hidden && p.complete && p.naturalWidth===1920 && p.currentSrc.startsWith('data:image/webp;');})()"),"instantaneous guided frame");
      v.guide.push({...await snapshot(),...await evaluate("(()=>{const p=document.getElementById('cameraStill'),m=document.getElementById('cameraMovie');return {note:document.getElementById('guideNote').textContent,reply:document.getElementById('command').textContent,inputTrusted:opticalClicks.includes('guide'),decoded:[p.naturalWidth,p.naturalHeight],movieUnloaded:!m.currentSrc&&!performance.getEntriesByType('resource').some(e=>e.name.endsWith('/passage.mp4'))};})()")});
      if(!mobile&&event===brake){
        await evaluate("document.getElementById('cameraStill').scrollIntoView({block:'center',behavior:'instant'})");
        const jpg=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:93,fromSurface:true})).data,"base64");
        await writeFile(join(out,"braking.jpg"),jpg);receipt.images["braking.jpg"]=sha(jpg);
      }
    }
    await tap("#angles summary");
    for(const k of ["pickup","hold","delivery","approach"]){
      await tap('[data-camera="'+k+'"]');
      await until(()=>evaluate(`(()=>{const e=document.getElementById("cameraStill");return e.complete&&e.naturalWidth>0&&e.currentSrc.endsWith("/${k}.jpg")&&!e.hidden;})()`),"original "+k);
      const photo=await snapshot();Object.assign(photo,await evaluate("(()=>{const e=document.getElementById('cameraStill');return {file:e.currentSrc.split('/').slice(-2).join('/'),dimensions:[e.naturalWidth,e.naturalHeight],visible:e.getBoundingClientRect().height>100&&!e.hidden};})()"));
      v.photos[k]=photo;
    }
    await tap("#angles summary");
    await evaluate("document.getElementById('cameraStill').scrollIntoView({block:'center',behavior:'instant'})");
    const shot=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:93,fromSurface:true})).data,"base64");
    await writeFile(join(out,name+".jpg"),shot);receipt.images[name+".jpg"]=sha(shot);
    await tap("#play");
    await until(()=>evaluate("groundFreightInspection().optics?.kind==='movie'&&!document.getElementById('cameraMovie').paused&&!document.getElementById('cameraMovie').hidden"),"decoded movie playback");
    v.playback_start=await snapshot();
    await until(async()=>(await snapshot()).frame_index>=v.playback_start.frame_index+5,"motion over native samples");
    await tap("#play");v.playback_end=await snapshot();
    const j=Math.floor(camera.movie.frames.length/2),time=camera.movie.frames[j].time_s;
    await evaluate(`(()=>{const el=document.getElementById("scrub");el.value=${time};el.dispatchEvent(new Event("input",{bubbles:true}));})()`);
    await until(async()=>(await snapshot()).optics.video_frame===j&&!(await evaluate("document.getElementById('cameraMovie').seeking")),"frame-accurate seek");
    v.seek=await snapshot();
    await tap("#plan");v.plan_tick=(await snapshot()).frame_index;
    await tap("#capture");await until(async()=>{const q=await snapshot();return q.view==="capture"&&q.optics.kind==="movie"&&q.frame_index===v.plan_tick&&
      await evaluate("!document.getElementById('cameraMovie').seeking && !document.getElementById('cameraMovie').hidden");},"same recorded instant on return");
    v.camera_return_tick=(await snapshot()).frame_index;
    Object.assign(v,await evaluate("(()=>{const m=document.getElementById('cameraMovie');return {movie_dimensions:[m.videoWidth,m.videoHeight],duration:m.duration,fits:document.documentElement.scrollWidth<=innerWidth+1,trusted:['pickup','hold','delivery','approach','play'].every(id=>opticalClicks.includes(id))};})()"));
    await evaluate("(()=>{const el=document.getElementById('trial');el.value='clear';el.dispatchEvent(new Event('change',{bubbles:true}));})()");
    v.other_case_uses_its_own_scene=await evaluate("groundFreightInspection().view!=='capture' && groundFreightInspection().case_id==='clear' && document.getElementById('cameraMovie').hidden && document.getElementById('capture').disabled");
    receipt.views[name]=v;
    if(remote&&!mobile){
      Object.assign(receipt,await evaluate("("+publicSquareIdentity.toString()+")()"));
      const files=[...Object.values(camera.views),camera.movie].map(m=>m.file);
      receipt.media_sha256=await evaluate(`(async()=>{const result={};for(const name of ${JSON.stringify(files)}){
        const response=await fetch(new URL("../results/endurance-review/factory-square/ground-optics/"+name,document.baseURI),{credentials:"omit"});
        if(!response.ok)throw Error("Missing public camera asset "+name);
        result[name]=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await response.arrayBuffer())),v=>v.toString(16).padStart(2,"0")).join("");
      }return result;})()`);
    }
  }
  assert.deepEqual(exceptions,[]);
});
await verify(receipt);await writeFile(join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS signed RTX originals, visible film frames, timeline and responsive operator controls");
