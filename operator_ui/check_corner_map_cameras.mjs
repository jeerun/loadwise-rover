// Sample the moving tiles on the normal dispatch map, before opening any lens.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {until,withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python,chrome,address,edition,output] = process.argv.slice(2);
const folder = (python === "--check" ? chrome : output) || "results/endurance-review/factory-square/corner-front-cameras";
const ids = ["forklift","forklift-2"];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const tile = id => `[data-camera-preview="${id}"]`;
const poseFields = ["vehicle","kind","xy_m","heading_rad","eye_m","forward","local_mount_m","pitch_rad","elapsed_s"];
const archive = JSON.parse(await readFile("results/endurance-v2/square-dispatch/report.json"));

function matchPose(a,b) {
  for (const field of poseFields) assert.deepEqual(a[field],b[field],field);
}
async function verify(report) {
  assert.equal(report.schema,"loadwise-corner-map-cameras/1");
  assert.deepEqual(report.viewport,[1440,900]);
  const seqs=[99,65];
  for(const [i,id] of ids.entries()){
    const route=archive.cases.find(c=>c.seq===seqs[i]);
    assert.deepEqual(report.orders[i],[i+1,id,route.destination,route.seq,route.decision,"RECORDED_QNX",archive.run_id]);
  }
  assert.equal(report.orders.length,2);
  assert.ok(report.graphics.renderer && report.graphics.version);
  for (const id of ids) {
    const t = report.tiles[id];
    assert.deepEqual(t.frame.xy_m,t.actor_xy);
    assert.ok(Math.abs(t.frame.elapsed_s - 12) < 1e-6);
    assert.ok(t.width >= t.display[0] && t.height >= t.display[1]);
    assert.deepEqual(t.frame.local_mount_m,[.28,0,.916]);
    if(report.edition==="candidate"){
      assert.equal(t.shadow_view,"preview-group");
      assert.ok(t.shadow_span_m>0);
    }
    matchPose(t.frame,report.expanded[id]);
    const rgb = Buffer.from(t.rgb,"base64");
    assert.equal(rgb.length,64*36*3);
    assert.ok(new Set(rgb).size>64);
    const c = report.cadence[id];
    assert.ok(c.count >= 3 && c.elapsed_sim_s > 0 && c.distance_m > 0);
  }
  for (const [name,digest] of Object.entries(report.photos)) {
    assert.equal(sha(await readFile(join(folder,report.edition,name))),digest);
  }
  assert.match(report.page_sha256,/^[a-f0-9]{64}$/);
  assert.match(report.edition_sha256,/^[a-f0-9]{64}$/);
  assert.deepEqual(report.errors,[]);
  if(report.edition==="candidate"){
    assert.match(report.equipment_sha256,/^[a-f0-9]{64}$/);
    assert.match(report.manifest_sha256,/^[a-f0-9]{64}$/);
    assert.ok(report.map_cadence.duration_ms>=4000 && report.map_cadence.draws>0 && report.map_cadence.raf_frames>0);
    const {held,later}=report.corner_stop;
    for(const sample of [held,later]){
      assert.equal(sample.target.phase,"held");
      assert.equal(sample.target.speed,0);
      assert.equal(sample.badge,"Stopped");
      assert.deepEqual(sample.target.xy,sample.frame.xy_m);
      assert.deepEqual(sample.target.xy,sample.map_xy);
      assert.equal(sample.frame.vehicle,ids[0]);
      assert.ok(Math.abs(sample.time_s-sample.frame.elapsed_s)<1e-6);
    }
    assert.deepEqual(held.target.xy,later.target.xy);
    assert.deepEqual(held.frame.eye_m,later.frame.eye_m);
    assert.deepEqual(held.frame.forward,later.frame.forward);
    assert.ok(Math.hypot(...later.other_xy.map((v,i)=>v-held.other_xy[i]))>.01);
  }
}
function compare(base,after) {
  assert.deepEqual(after.orders,base.orders);
  assert.equal(after.browser,base.browser);
  assert.deepEqual(after.graphics,base.graphics);
  const changes = {};
  for (const id of ids) {
    matchPose(base.tiles[id].frame,after.tiles[id].frame);
    assert.ok(after.tiles[id].width>base.tiles[id].width && after.tiles[id].display[0]>base.tiles[id].display[0],
      "Pair has larger corner images and a larger render surface");
    assert.ok(after.cadence[id].median_ms < base.cadence[id].median_ms*.8 &&
      after.cadence[id].count > base.cadence[id].count,"Paired views update more often in the matched sample");
    const a=Buffer.from(base.tiles[id].rgb,"base64"), b=Buffer.from(after.tiles[id].rgb,"base64");
    let changed=0, totalError=0;
    for(let i=0;i<a.length;i+=3) {
      const error=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);
      if (error) changed++;
      totalError+=error;
    }
    assert.ok(changed>0,"Expected changed tile photograph for "+id);
    changes[id]={compared_pixels:a.length/3,changed_pixels:changed,mean_absolute_rgb:totalError/a.length};
  }
  return changes;
}
const load = async name => JSON.parse(await readFile(join(folder,name,"browser.json")));

async function acquire() {
  assert.ok(["baseline","candidate"].includes(edition));
  const root = new URL(address);
  assert.ok(root.href==="https://jeerun.github.io/loadwise-rover/" ||
    root.protocol==="http:" && ["localhost","127.0.0.1","[::1]"].includes(root.hostname));
  const out=join(folder,edition);
  await mkdir(out,{recursive:true});
  const report={schema:"loadwise-corner-map-cameras/1",edition,source:root.href,viewport:[1440,900],tiles:{},expanded:{},photos:{}};
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions,onEvent})=>{
    report.browser=info.product;
    const errors=[];
    onEvent("Runtime.consoleAPICalled",e=>{
      const message=e.args.map(a=>a.value||a.description||"").join(" ");
      if(e.type==="error" && /shader|webgl|glsl/i.test(message))errors.push(message);
    });
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",root).href});
    await until(()=>evaluate("!!window.squareFleetInspection && !deliverySend.disabled && fleetCameras.dataset.ready==='true' && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"normal dispatch ready");
    if(edition==="candidate")await until(()=>evaluate("document.documentElement.dataset.factoryEquipment==='ready'"),"factory equipment installed");
    report.graphics=await evaluate(`(()=>{
      const gl=document.getElementById("world").getContext("webgl2"),ext=gl.getExtension("WEBGL_debug_renderer_info");
      return {renderer:gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL||gl.RENDERER),version:gl.getParameter(gl.VERSION)};
    })()`);
    Object.assign(report,await evaluate(`(async()=>{
      const hash=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
      const manifestBytes=await (await fetch("../manifest.json")).arrayBuffer(),manifest=JSON.parse(new TextDecoder().decode(manifestBytes));
      const page="submission/Fleet-Orders.html", bytes=await (await fetch("Fleet-Orders.html")).arrayBuffer();
      const digest=await hash(bytes);
      if(digest!==manifest.files[page].sha256)throw Error("Page differs from its manifest");
      return {page_sha256:digest,manifest_sha256:await hash(manifestBytes),edition_sha256:manifest.forklift_driving_application_sha256,
        equipment_sha256:manifest.files["submission/factory-equipment.js"]?.sha256};
    })()`));
    async function press(selector) {
      const pos=await until(()=>evaluate(`(()=>{
        const b=document.querySelector(${JSON.stringify(selector)});if(!b||b.disabled)return false;
        b.scrollIntoView({block:"nearest",behavior:"instant"});const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
        return b.contains(document.elementFromPoint(x,y)) && {x,y};
      })()`),"clickable "+selector,20000);
      for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pos,button:"left",clickCount:1});
    }
    const choose=(id,value)=>evaluate(`(()=>{const el=document.getElementById(${JSON.stringify(id)});el.value=${JSON.stringify(value)};
      el.dispatchEvent(new Event("change",{bubbles:true}));return el.value;})()`);
    await choose("fleetRate","1");
    await choose("deliveryLoad","loaded-pallet");
    for(const [i,to] of ["shipping","packing"].entries()){
      await choose("deliveryTo",to);
      await press("#deliverySend");
      await until(()=>evaluate("squareFleetInspection().history.length==="+(i+1)),"delivery admitted");
    }
    await press("#mapSizeToggle");
    await evaluate("opticsClock.target+=12000");
    await until(()=>evaluate("opticsClock.stamp===opticsClock.target"),"12-second position");
    const sample=(selector,id)=>until(()=>evaluate(`(()=>{
      const c=document.querySelector(${JSON.stringify(selector)}),f=JSON.parse(c?.dataset.cameraSample||"null");
      return c?.checkVisibility() && c.dataset.cameraStatus==="ready" && f?.vehicle===${JSON.stringify(id)} && Math.abs(f.elapsed_s-12)<1e-6 && f;
    })()`),"matched "+selector,30000);
    for(const id of ids) await sample(tile(id)+" canvas",id);
    const shot=async(name,clip)=>{
      const result=await cdp("Page.captureScreenshot",{format:"png",...(clip?{clip}:{})});
      const bytes=Buffer.from(result.data,"base64");
      await writeFile(join(out,name),bytes);
      report.photos[name]=sha(bytes);
    };
    await shot("map.png");
    for(const id of ids){
      const selector=tile(id);
      const row=await evaluate(`(()=>{
        const button=document.querySelector(${JSON.stringify(selector)}),c=button.querySelector("canvas"),box=button.getBoundingClientRect();
        const surface=document.createElement("canvas");surface.width=64;surface.height=36;const ctx=surface.getContext("2d");
        ctx.drawImage(c,0,0,64,36);const rgba=ctx.getImageData(0,0,64,36).data,rgb=[];
        for(let i=0;i<rgba.length;i+=4)rgb.push(rgba[i],rgba[i+1],rgba[i+2]);
        const frame=JSON.parse(c.dataset.cameraSample),rect=c.getBoundingClientRect();
        return {frame,width:c.width,height:c.height,display:[Math.round(rect.width),Math.round(rect.height)],
          shadow_view:c.dataset.shadowView,shadow_span_m:Number(c.dataset.shadowSpanM)||null,
          actor_xy:squareFleetInspection().vehicles.find(v=>v.id===frame.vehicle).xy,
          clip:{x:box.x+scrollX,y:box.y+scrollY,width:box.width,height:box.height,scale:1},rgb:btoa(String.fromCharCode(...rgb))};
      })()`);
      report.tiles[id]=row;
      await shot(id+".png",row.clip);
    }
    report.orders=await evaluate("squareFleetInspection().history.map(h=>[h.order,h.vehicle,h.to,h.seq,h.decision,h.mode,h.run_id])");
    for(const [i,id] of ids.entries()){
      await press(i===0?tile(id):`[data-camera-switch="${id}"]`);
      report.expanded[id]=await sample("#fleetCameraPicture",id);
    }
    await press("#fleetCameraBack");
    for(const id of ids)await sample(tile(id)+" canvas",id);
    Object.assign(report,await evaluate(`(async()=>{
      const rows=Object.fromEntries(${JSON.stringify(ids)}.map(id=>[id,[]]));opticsClock.real=true;
      const originalMap=window.observeFleetMapCanvas, mapTimes=[], rafTimes=[];
      window.observeFleetMapCanvas=(...args)=>{mapTimes.push(performance.now());return originalMap(...args);};
      const start=performance.now();await new Promise(done=>{function observe(now){
        rafTimes.push(now);
        for(const [id,list] of Object.entries(rows)){
          const c=document.querySelector('[data-camera-preview="'+id+'"] canvas'),f=JSON.parse(c?.dataset.cameraSample||"null");
          if(f && list.at(-1)?.frame!==f.frame)list.push({frame:f.frame,ms:now-start,xy:f.xy_m,t:f.elapsed_s});
        }
        if(now-start>=4000)done();else requestAnimationFrame(observe);
      }requestAnimationFrame(observe);});
      window.observeFleetMapCanvas=originalMap;
      const duration=performance.now()-start;
      const map_cadence={draws:mapTimes.length,raf_frames:rafTimes.length,duration_ms:duration,draws_per_s:mapTimes.length*1000/duration};
      const cadence=Object.fromEntries(Object.entries(rows).map(([id,list])=>{
        const gaps=list.slice(1).map((p,i)=>p.ms-list[i].ms).sort((a,b)=>a-b),q=p=>gaps[Math.floor((gaps.length-1)*p)];
        return [id,{count:list.length,median_ms:q(.5),p95_ms:q(.95),elapsed_sim_s:list.at(-1).t-list[0].t,
          distance_m:Math.hypot(...list.at(-1).xy.map((v,i)=>v-list[0].xy[i]))}];
      }));
      return {cadence,map_cadence};
    })()`));
    if(edition==="candidate"){
      await evaluate("opticsClock.real=false;opticsClock.target=opticsClock.stamp");
      await choose("fleetVehicle",ids[0]);
      await press("#fleetMapTruckStop");
      async function stopped(deltaMs) {
        await evaluate("opticsClock.target+="+deltaMs);
        await until(()=>evaluate("opticsClock.stamp===opticsClock.target"),"advance through braking");
        return until(()=>evaluate(`(()=>{
          const s=squareFleetInspection(),t=s.vehicles.find(a=>a.id==="forklift"),o=s.vehicles.find(a=>a.id==="forklift-2");
          const b=document.querySelector('[data-camera-preview="forklift"]'), badge=b?.querySelector(".cameraTileState");
          const f=JSON.parse(b?.querySelector("canvas")?.dataset.cameraSample||"null"),p=fleetVehicleCameraScene().rigs.get(t.id).position;
          if(!f||badge.hidden||Math.abs(f.elapsed_s-s.time_s)>1e-6)return false;
          return {time_s:s.time_s,badge:badge.textContent,frame:f,map_xy:[p.x,p.y],other_xy:o.xy,
            target:{phase:t.operator_stop?.phase,speed:t.turn_motion.speed_m_s,xy:t.xy}};
        })()`),"held tile and map rig on the same instant",15000);
      }
      report.corner_stop={held:await stopped(2000),later:await stopped(1100)};
    }
    report.errors=[...exceptions,...errors];
  });
  await verify(report);
  if(edition==="candidate")report.comparison=compare(await load("baseline"),report);
  await writeFile(join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",edition,JSON.stringify(report.cadence),JSON.stringify(report.comparison||{}));
}
if(python==="--check"){
  const base=await load("baseline"),candidate=await load("candidate");
  await verify(base);await verify(candidate);
  assert.deepEqual(compare(base,candidate),candidate.comparison);
  console.log("PASS matched moving tiles, expanded lenses and map captures");
} else await acquire();
