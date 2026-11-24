// Audit the offline library in Chromium against the original physics files, independently of its movie arrays.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,out="results/studio",page="submission/Simulation-Library.html"] = process.argv.slice(2);
if(!chrome)throw Error("Pass host Python, a Chromium executable (or --check-saved) and an optional evidence directory.");
const file=path.resolve(page);
const html=await readFile(file,"utf8");
const catalog=JSON.parse(html.match(/id="recordings">([\s\S]*?)<\/script>/)[1]);
const stillBlock=html.match(/id="atlas-shots">([\s\S]*?)<\/script>/);
const atlasShots=stillBlock?JSON.parse(stillBlock[1]):[];
const cases=JSON.parse(execFileSync(python,["-c","import json;from operator_ui.export_sim_library import CASES;print(json.dumps(CASES))"],{encoding:"utf8"}));
const sha=data=>createHash("sha256").update(data).digest("hex");
const rackBytes=await readFile("operator_ui/static/rack-cassette.json.gz");
const rack=JSON.parse(gunzipSync(rackBytes));
const signatures=Object.values(rack.geometry).map(g=>sha(Buffer.concat([
  Buffer.from(Float32Array.from(g.position).buffer),Buffer.from(Uint32Array.from(g.index).buffer)
]))).sort();
assert.equal(cases.length,30);
assert.equal(catalog.length,cases.length);
const hero=new Map([
 ["0:follow","warehouse"],["1:overview","overview"],["1:detail","vehicle"],
 ["2:detail","rollover"],["8:detail","lift"],["15:follow","terrain"],
 ["23:detail","scout-fall"],["26:detail","scout-hands"],
]);

async function original(entry,meta){
  const [family,title,directory,anchor,analysis]=entry;
  assert.deepEqual([meta.family,meta.title,meta.directory,meta.anchor,meta.analysis],[family,title,directory,anchor,analysis+".html"]);
  assert.ok(!/[\u00c2\ufffd]/u.test(title),"broken character in "+title);
  const folder=path.resolve("results",directory);
  assert.ok(folder.startsWith(path.resolve("results")+path.sep));
  const input=Object.keys(meta.inputs).find(name=>["frames.ndjson.gz","poses.json.gz"].includes(name));
  assert.ok(input);
  const packed=await readFile(path.join(folder,input));
  assert.equal(sha(packed),meta.inputs[input],directory+" pose digest");
  assert.equal(sha(await readFile(path.join(folder,"world.sdf"))),meta.inputs["world.sdf"]);
  const raw=gunzipSync(packed).toString();
  const dataset=input==="poses.json.gz"?JSON.parse(raw):null;
  const frames=dataset?.frames??raw.trim().split("\n").map(JSON.parse);
  const links=dataset?.link_order??dataset?.links??frames[0].links;
  const at=links.indexOf(anchor);
  assert.ok(at>=0);
  assert.deepEqual(links,meta.links);
  return {frames,links,at,id:meta.inputs[input]};
}

function witness(s,raw){
  let lo=0,hi=raw.frames.length;
  while(lo<hi){const m=Math.floor((lo+hi)/2);if(raw.frames[m].time_s<s.time)lo=m+1;else hi=m;}
  const near=raw.frames.slice(Math.max(0,lo-1),lo+1).sort((a,b)=>Math.abs(a.time_s-s.time)-Math.abs(b.time_s-s.time))[0];
  assert.ok(near && Math.abs(near.time_s-s.time)<=2e-5,"missing physical sample "+s.title+" at "+s.time);
  const xyz=near.poses[raw.at].slice(0,3);
  assert.ok(Array.isArray(s.position)&&s.position.length===3&&s.position.every((v,i)=>Number.isFinite(v)&&Math.abs(v-xyz[i])<=2e-5),
            "displayed world position differs from source "+s.title+" "+JSON.stringify({shown:s.position,expected:xyz}));
  return {frame:s.frame,time_sim_s:near.time_s,position_m:xyz};
}

if(chrome==="--check-saved"){
  const saved=JSON.parse(await readFile(path.join(out,"browser.json")));
  assert.equal(saved.page_sha256,sha(Buffer.from(html)));
  assert.equal(saved.mode,"RECORDED REPLAY");
  assert.equal(saved.schema,"loadwise-simulation-library-browser/1");
  assert.equal(saved.camera_checks,cases.length*3);
  assert.equal(saved.rack_mesh.asset_sha256,sha(rackBytes));
  assert.deepEqual(saved.rack_mesh.displayed,{low:[],adaptive:signatures,nominal:signatures,source:[]});
  assert.equal(saved.trials.length,cases.length);
  const savedHero={};
  for(const [i,entry] of cases.entries()){
    const t=saved.trials[i],meta=catalog[i],raw=await original(entry,meta);
    assert.deepEqual([t.index,t.family,t.title,t.source,t.anchor,t.archive_sha256,t.links,t.frames],
                     [i,entry[0],entry[1],entry[2],entry[3],raw.id,raw.links.length,meta.count]);
    const actual=gunzipSync(Buffer.from(meta.motion,"base64"));
    const stride=4+28*t.links;
    assert.equal(actual.length,stride*meta.count);
    assert.deepEqual(t.samples.map(s=>s.frame),[0,t.frames-1,Math.floor(t.frames*.46)]);
    for(const s of t.samples){
      const at=s.frame*stride;
      assert.ok(Math.abs(actual.readFloatLE(at)-s.time_sim_s)<=2e-5);
      const xyz=[0,1,2].map(axis=>actual.readFloatLE(at+4+28*raw.at+axis*4));
      const expected=witness({title:t.title,time:s.time_sim_s,position:xyz,frame:s.frame},raw);
      assert.deepEqual(expected,s);
    }
    const ids=new Set();
    for(const camera of ["detail","follow","overview"]){
      const info=t.cameras[camera];assert.ok(info.draw_calls>0&&info.triangles>0&&/^[0-9a-f]{64}$/.test(info.viewport_jpeg_sha256));
      ids.add(info.viewport_jpeg_sha256);
      const name=hero.get(i+":"+camera);
      if(name)savedHero[name+".jpg"]=[i,camera];
    }
    assert.equal(ids.size,3);
  }
  assert.deepEqual(Object.keys(saved.images).sort(),Object.keys(savedHero).sort());
  for(const [name,[i,camera]] of Object.entries(savedHero)){
    assert.equal(saved.images[name].trial,i);assert.equal(saved.images[name].camera,camera);
    assert.equal(sha(await readFile(path.join(out,name))),saved.images[name].sha256);
  }
  const desktopFall=saved.images["scout-fall.jpg"];
  assert.equal(saved.mobile_fall.frame,desktopFall.frame);
  assert.equal(saved.mobile_fall.source,cases[23][2]);
  assert.ok(Math.abs(saved.mobile_fall.time_sim_s-17.44)<2e-5);
  for(const [name,checksum] of [["mobile.jpg",saved.mobile_sha256],["scout-fall-mobile.jpg",saved.mobile_fall.sha256],["contact-sheet.jpg",saved.contact_sheet_sha256]]){
    assert.equal(sha(await readFile(path.join(out,name))),checksum);
  }
  if(atlasShots.length){
    assert.equal(saved.rtx_stills?.length,cases.length);
    for(const [i,s] of atlasShots.entries()){
      const rec=saved.rtx_stills[i];
      assert.deepEqual([rec.index,rec.frame,rec.width,rec.height],[i,s.frame,1920,1080]);
      assert.equal(rec.sha256,sha(Buffer.from(s.image.split(",")[1],"base64")));
      assert.equal(rec.sha256,sha(await readFile(path.resolve("results/vehicle-atlas",s.file))));
    }
    assert.equal(sha(await readFile(path.join(out,"scout-station-rtx-mobile.jpg"))),saved.mobile_rtx_sha256);
  }
  console.log("Saved studio page, media, physical samples and camera receipt match.");
}else{
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,info,exceptions})=>{
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(file).href});
  await until(()=>evaluate("Boolean(window.studio?.state?.()?.count)"),"studio initialized");
  const graphics=await evaluate(`(()=>{const c=document.getElementById("viewport");
    const g=c.getContext("webgl2")||c.getContext("webgl");if(!g)return null;
    const e=g.getExtension("WEBGL_debug_renderer_info");
    return {api:g.getParameter(g.VERSION),renderer:e?g.getParameter(e.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER)};
  })()`);
  assert.ok(graphics?.api,"No live WebGL context");
  const state=()=>evaluate("studio.state()");
  const paint=()=>evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))");
  const tiles=[],records=[],images={},rtx=[],rackDisplayed={};
  async function displayedRack(){
    // Read the evaluated mesh instances belonging to the physical base. The lighting and floor are independent.
    const present=await evaluate(`(async()=>{
      const scene=studio.capture(), meshes=new Set(scene.instances.filter(p=>p.link==="base").map(p=>p.geometry));
      return Promise.all([...meshes].map(async k=>{
        const g=scene.geometry[k],points=new Float32Array(g.position),indices=new Uint32Array(g.index||[]);
        const bytes=new Uint8Array(points.byteLength+indices.byteLength);
        bytes.set(new Uint8Array(points.buffer));bytes.set(new Uint8Array(indices.buffer),points.byteLength);
        const hash=await crypto.subtle.digest("SHA-256",bytes);
        return [...new Uint8Array(hash)].map(n=>n.toString(16).padStart(2,"0")).join("");
      }));
    })()`);
    return present.filter(id=>signatures.includes(id)).sort();
  }
  const capture=async(scale,full=false)=>{
    const box=await evaluate("(()=>{const b=document.querySelector('#viewport').getBoundingClientRect();return {x:b.x,y:b.y,width:b.width,height:b.height}})()");
    assert.ok(box.width>100&&box.height>100);
    const opt=full?{}:{clip:{...box,scale}};
    return Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:full?91:76,...opt})).data,"base64");
  };
  for(const [i,entry] of cases.entries()){
    const meta=catalog[i],raw=await original(entry,meta);
    await evaluate(`studio.select(${i})`);
    const first=await until(async()=>{const s=await state();return s.index===i&&s.count===meta.count?s:null;},"trial "+i);
    assert.equal(first.family,entry[0]);assert.equal(first.title,entry[1]);assert.equal(first.links,raw.links.length);
    if(i<3){
      const key=["low","adaptive","nominal"][i];rackDisplayed[key]=await displayedRack();
      assert.deepEqual(rackDisplayed[key],i?signatures:[],entry[1]+" rendered rack");
      if(i===1){
        await click("engineering");rackDisplayed.source=await displayedRack();
        assert.deepEqual(rackDisplayed.source,[],"source shapes keep physical geometry");
        await click("engineering");
      }
    }
    const samples=[];
    const setFrame=async(index)=>{
      await evaluate(`studio.seek(${index})`);
      return until(async()=>{const s=await state();return s.frame===index?s:null;},entry[1]+" seek");
    };
    samples.push(witness(await setFrame(0),raw),witness(await setFrame(meta.count-1),raw));
    const middle=Math.floor(meta.count*.46);
    samples.push(witness(await setFrame(middle),raw));
    // A terminal rollover and the 6 s lift are published narrative samples. Preserve the separate midpoint test.
    const shotTime=i===2?meta.last:i===23?17.44:i===26?6:null;
    let index=middle;
    if(shotTime!==null){
      const bytes=gunzipSync(Buffer.from(meta.motion,"base64"));
      const stride=4+meta.links.length*28;
      assert.equal(bytes.length,stride*meta.count);
      for(let j=0;j<meta.count;j++){
        if(Math.abs(bytes.readFloatLE(j*stride)-shotTime)<Math.abs(bytes.readFloatLE(index*stride)-shotTime))index=j;
      }
      witness(await setFrame(index),raw);
    }
    const cameras={};
    for(const camera of ["detail","follow","overview"]){
      await click("camera-"+camera);
      await until(async()=>(await state()).camera===camera,entry[1]+" "+camera);
      await paint();
      const s=await state();
      assert.equal(s.frame,index);
      assert.ok(s.triangles>0&&s.drawCalls>0,"No rendered meshes");
      const thumb=await capture(.23);
      assert.ok(thumb.length>1000,"Empty-looking viewport capture");
      cameras[camera]={viewport_jpeg_sha256:sha(thumb),triangles:s.triangles,draw_calls:s.drawCalls};
      if(camera==="follow")tiles.push({title:entry[1],family:entry[0],image:thumb.toString("base64")});
      const name=hero.get(i+":"+camera);
      if(name){
        const picture=await capture(1,true);
        const filename=name+".jpg";
        await writeFile(path.join(out,filename),picture);
        images[filename]={trial:i,frame:index,camera,sha256:sha(picture)};
      }
    }
    assert.equal(new Set(Object.values(cameras).map(c=>c.viewport_jpeg_sha256)).size,3,"Identical camera viewpoints");
    if(atlasShots.length){
      const shot=atlasShots[i];await click("rtx-still");
      const s=await state();assert.equal(s.frame,shot.frame);assert.equal(s.camera,shot.camera);
      witness(s,raw);
      const photo=await evaluate(`(async()=>{const p=document.getElementById("atlas-photo");await p.decode();
        const button=document.getElementById("rtx-still"),a=p.parentElement.querySelector('a');
        return {width:p.naturalWidth,height:p.naturalHeight,href:a.href===p.src,filename:a.download,
          open:!p.parentElement.hidden&&button.getAttribute("aria-pressed")==="true"};})()`);
      assert.deepEqual(photo,{width:1920,height:1080,href:true,filename:"LoadWise-"+shot.file,open:true});
      const digest=sha(Buffer.from(shot.image.split(",")[1],"base64"));
      assert.equal(digest,sha(await readFile(path.resolve("results/vehicle-atlas",shot.file))));
      rtx.push({index:i,frame:s.frame,width:photo.width,height:photo.height,sha256:digest});
      await click("rtx-still");assert.equal(await evaluate("document.getElementById('atlas-photo').parentElement.hidden"),true);
    }
    records.push({index:i,family:entry[0],title:entry[1],source:entry[2],archive_sha256:raw.id,
                  anchor:entry[3],links:first.links,frames:meta.count,samples,cameras});
  }
  await evaluate("studio.select(0)");await evaluate("studio.seek(0)");
  const toggle=async()=>{const before=(await state()).engineering;await click("engineering");await until(async()=>(await state()).engineering!==before,"toggle source geometry");};
  await toggle();await toggle();
  await click("play");await until(async()=>(await state()).frame>0,"physical replay is advancing");await click("play");
  const paused=(await state()).frame;await paint();assert.equal((await state()).frame,paused,"pause held frame");
  await evaluate("(()=>{const s=document.getElementById('family');s.selectedIndex=s.options.length-1;s.dispatchEvent(new Event('change'))})()");
  await until(async()=>(await state()).family===cases.at(-1)[0],"family selector");
  await evaluate("(()=>{const s=document.getElementById('trial');s.selectedIndex=s.options.length-1;s.dispatchEvent(new Event('change'))})()");
  await until(async()=>(await state()).index===cases.length-1,"trial selector");
  await evaluate("(()=>{const s=document.getElementById('frame');s.value=String(Number(s.max));s.dispatchEvent(new Event('input'))})()");
  await until(async()=>{const s=await state();return s.frame===s.count-1;},"slider end");
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await paint();
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"),"mobile page overflow");
  const mobile=await capture(1,true);await writeFile(path.join(out,"mobile.jpg"),mobile);
  await evaluate("studio.select(23)");
  const sameFrame=images["scout-fall.jpg"].frame;
  await evaluate(`studio.seek(${sameFrame});studio.camera("detail")`);await paint();
  const fallState=await state();
  const observed=witness(fallState,await original(cases[23],catalog[23]));
  assert.ok(Math.abs(observed.time_sim_s-17.44)<2e-5);
  const mobileFall=await capture(1,true);await writeFile(path.join(out,"scout-fall-mobile.jpg"),mobileFall);
  const mobileFallReceipt={frame:observed.frame,time_sim_s:observed.time_sim_s,source:cases[23][2],sha256:sha(mobileFall)};
  let mobileRTX=null;
  if(atlasShots.length){
    await evaluate("studio.select(26)");await click("rtx-still");
    await evaluate("document.getElementById('atlas-photo').decode()");await paint();
    assert.equal((await state()).frame,atlasShots[26].frame);
    const picture=await capture(1,true);await writeFile(path.join(out,"scout-station-rtx-mobile.jpg"),picture);
    mobileRTX=sha(picture);await click("rtx-still");
  }
  assert.equal(await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length"),0);
  assert.deepEqual(exceptions,[]);

  // Compose the actual viewport captures and inspect their pixel range without a native graphics dependency.
  await cdp("Page.navigate",{url:"about:blank"});
  await until(()=>evaluate("location.href==='about:blank'"),"contact sheet");
  const sheet=await evaluate(`(async()=>{
    const tiles=${JSON.stringify(tiles)},cols=5,tw=282,th=178;
    const canvas=document.createElement("canvas");canvas.width=cols*tw;canvas.height=Math.ceil(tiles.length/cols)*th;
    const ctx=canvas.getContext("2d");ctx.fillStyle="#141c22";ctx.fillRect(0,0,canvas.width,canvas.height);
    const checks=[];
    for(const [i,t] of tiles.entries()){
      const img=new Image();img.src="data:image/jpeg;base64,"+t.image;await img.decode();
      const x=i%cols*tw,y=Math.floor(i/cols)*th,h=134;
      const left=x+6,top=y+4,w=tw-12;
      const sourceWidth=Math.min(img.width,img.height*w/h);
      ctx.drawImage(img,(img.width-sourceWidth)/2,0,sourceWidth,img.height,left,top,w,h);
      const pixels=ctx.getImageData(left,top,w,h).data;let lo=255,hi=0;
      for(let j=0;j<pixels.length;j+=24){const v=(pixels[j]+pixels[j+1]+pixels[j+2])/3;lo=Math.min(lo,v);hi=Math.max(hi,v);}
      checks.push(Math.round(hi-lo));ctx.fillStyle="#a9b7bb";ctx.font="11px Arial";ctx.fillText(t.family,left,y+152);
      ctx.fillStyle="#fff";ctx.font="bold 13px Arial";ctx.fillText(t.title,left,y+169,w);
    }
    return {base64:canvas.toDataURL("image/jpeg",.90).split(",")[1],ranges:checks};
  })()`);
  assert.ok(sheet.ranges.every(range=>range>35),"Flat viewport image in contact sheet");
  const bytes=Buffer.from(sheet.base64,"base64");await writeFile(path.join(out,"contact-sheet.jpg"),bytes);
  const receipt={schema:"loadwise-simulation-library-browser/1",mode:"RECORDED REPLAY",browser:info.product,graphics,
    page_sha256:sha(Buffer.from(html)),desktop:[1440,900],mobile:[390,844],mobile_sha256:sha(mobile),
    mobile_fall:mobileFallReceipt,rack_mesh:{asset_sha256:sha(rackBytes),displayed:rackDisplayed},
    rtx_stills:rtx,mobile_rtx_sha256:mobileRTX,
    pixel_range_by_follow_view:sheet.ranges,contact_sheet_sha256:sha(bytes),camera_checks:records.length*3,
    images,trials:records,controls:["family","trial","timeline","play","pause","source geometry","three cameras"]};
  await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
  console.log("Verified",records.length,"recordings,",receipt.camera_checks,"camera images and",records.length*3,"physical samples.");
});
}
