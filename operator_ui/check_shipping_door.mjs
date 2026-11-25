// Verify the enlarged A–F map and the actual three native Shipping F recordings.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser,until} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),cases=["nominal","jammed","obstruction"];
const [python,chrome]=process.argv.slice(2),check=python==="--check";
if(!check&&(!python||!chrome))throw Error("Provide project Python and Chrome executables, or --check for saved evidence.");
const html=path.join(root,"submission/Shipping-F.html"),survey=path.join(root,"sim/shipping_f.json");
const out=path.join(root,"results/endurance-review/shipping-door/browser");
const sha=b=>createHash("sha256").update(b).digest("hex"),digest=async f=>sha(await readFile(f));
const json=async f=>JSON.parse(await readFile(f)),gz=async f=>JSON.parse(gunzipSync(await readFile(f)));
const site=await json(survey);assert.equal(site.door.center_xy_m[0],site.upstream_bounds_xy_m[1]);
assert.equal(site.door.center_xy_m[0],site.bounds_xy_m[0]);assert.equal(site.site_bounds_xy_m[1],site.bounds_xy_m[1]);
const proof={schema:"loadwise-shipping-f-browser/1",html_sha256:await digest(html),survey_sha256:await digest(survey),trials:{},views:{}};
const shots={"desktop.jpg":[1440,900],"phone.jpg":[390,844],"whole-factory.jpg":[1440,900],"plan.jpg":[1440,900],"curtain.jpg":[1440,900]};
const sources={};
for(const key of cases){
  const p=path.join(root,"results/endurance-v2/shipping-door",key),poses=await gz(path.join(p,"poses.json.gz"));
  const wire=await gz(path.join(p,"wire.json.gz")),text=(await readFile(path.join(p,"trace.csv"),"utf8")).trim().split(/\r?\n/);
  const cols=text.shift().split(","),rows=text.map(raw=>Object.fromEntries(raw.split(",").map((v,i)=>[cols[i],v])));
  const native=await json(path.join(p,"native.json"));assert.equal(poses.run_id,native.run_id);assert.equal(native.mode,"QNX");
  assert.equal(native.guest_identity.system,"QNX");assert.equal(native.verified_elf_sha256,native.build.elf_sha256);
  assert.equal(rows.length,poses.frames.length);assert.equal(rows.length,wire.length);
  sources[key]={poses,wire,rows,native,poses_sha256:await digest(path.join(p,"poses.json.gz")),wire_sha256:await digest(path.join(p,"wire.json.gz"))};
}
const topics={nominal:["APPROACH","OPEN","LOCK","CROSS","ENTERED","CLEARED","SECURED","END"],
  jammed:["APPROACH","OPEN","JAM_HOLD","END"],obstruction:["APPROACH","CROSS","ENTERED","CLEARED","OBSTRUCTION","REOPEN","CURTAIN_HOLD","END"]};
function packet(key,v){
  const d=sources[key],i=d.poses.frames.findIndex(f=>f.tick===v.tick),f=d.poses.frames[i],row=d.rows[i],reply=d.wire[i].command.split(/\s+/);
  assert.equal(v.run_id,d.poses.run_id);assert.equal(v.time_s,f.time_s);assert.equal(v.seq,+reply[3]);assert.equal(v.phase,reply[7]);assert.equal(v.phase,row.phase);
  assert.equal(v.approved_mps,+reply[4]);assert.equal(v.bottom_m,+row.leaf_bottom_m);assert.equal(v.top_m,+row.vehicle_top_m);
  assert.equal(v.beam_occupied,Boolean(+row.beam_occupied));assert.equal(v.external,Boolean(+row.external_beam));
  assert.equal(v.latch_engaged,Boolean(+row.latch_engaged));assert.equal(v.poses_sha256,d.poses_sha256);assert.equal(v.wire_sha256,d.wire_sha256);
  assert.equal(v.scope,"QNX");assert.equal(v.pose_sha256,sha(JSON.stringify(f.poses)));assert.equal(Object.values(f.poses).flat().length,14);
  if(v.phase==="JAM_HOLD"){assert.equal(v.approved_mps,0);assert.ok(v.bottom_m<v.top_m);assert.equal(v.beam_occupied,false);}
  return row;
}
function jpegSize(b){
  assert.equal(b.readUInt16BE(0),0xffd8);for(let i=2;i<b.length-8;){
    assert.equal(b[i++],255);const code=b[i++],len=b.readUInt16BE(i);if([0xc0,0xc1,0xc2].includes(code))return [b.readUInt16BE(i+5),b.readUInt16BE(i+3)];
    assert.ok(len>=2);i+=len;}throw Error("Unrecognized JPEG");
}
async function checkSaved(){
  const r=await json(path.join(out,"browser.json"));assert.equal(r.schema,proof.schema);assert.equal(r.html_sha256,proof.html_sha256);assert.equal(r.survey_sha256,proof.survey_sha256);
  assert.deepEqual(Object.keys(r.views).sort(),Object.keys(shots).sort());
  for(const [name,sz] of Object.entries(shots)){const b=await readFile(path.join(out,name)),v=r.views[name];assert.deepEqual(jpegSize(b),sz);assert.equal(sha(b),v.sha256);packet(v.condition,v);}
  assert.equal(r.views["phone.jpg"].phase,"JAM_HOLD");assert.equal(r.views["curtain.jpg"].phase,"REOPEN");assert.equal(r.views["whole-factory.jpg"].place,"site");
  for(const k of cases){assert.deepEqual(Object.keys(r.trials[k]).sort(),topics[k].slice().sort());
    for(const [event,v] of Object.entries(r.trials[k])){const row=packet(k,v);if(event==="ENTERED")assert.equal(v.beam_occupied,true);
      if(event==="OBSTRUCTION")assert.equal(v.external,true);if(event==="CLEARED")assert.ok(+row.vehicle_rear_m>site.door.center_xy_m[0]);}
    assert.equal(r.trials[k].END.tick,sources[k].poses.frames.at(-1).tick);}
  assert.ok(r.renderer);console.log("PASS Shipping F offline map, three QNX journals, 14-link poses, keyboard control and registered browser screenshots");
}
if(!check){
  await mkdir(out,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions,click})=>{
    proof.browser=info.product;await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    const size=(width,height)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    const press=selector=>evaluate("document.querySelector("+JSON.stringify(selector)+").click()");
    const state=()=>evaluate("shippingDoorInspection()");
    await size(1440,900);await cdp("Page.navigate",{url:pathToFileURL(html).href});
    await until(()=>evaluate('document.body?.dataset.ready==="yes"||document.getElementById("phase")?.textContent==="Recording unavailable"'),"loading the shipping desk");
    assert.equal(await evaluate("document.getElementById('explain').textContent")!==null,true);
    if(!await evaluate("typeof shippingDoorInspection==='function'"))throw Error(await evaluate("document.getElementById('explain').textContent"));
    await until(()=>evaluate("shippingDoorInspection().texturesReady && shippingDoorInspection().sceneDraw"),"original optical scene");
    proof.renderer=await evaluate("(()=>{const g=document.getElementById('floor3d').getContext('webgl2'),ext=g.getExtension('WEBGL_debug_renderer_info');return g.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:g.RENDERER);})()");
    async function observe(){
      const v=await state(),d=sources[v.condition],i=d.poses.frames.findIndex(f=>f.tick===v.tick),f=d.poses.frames[i],row=d.rows[i];
      assert.deepEqual(v.binds,f.poses);assert.equal(await evaluate('document.getElementById("edge").value'),(+row.leaf_bottom_m).toFixed(3));
      assert.equal(await evaluate('document.getElementById("approved").value'),(+row.drive_target_mps).toFixed(3));assert.equal(v.scope,"QNX");
      const rec={run_id:v.run_id,tick:v.tick,time_s:v.time_s,phase:v.phase,seq:v.seq,condition:v.condition,scope:v.scope,mode:v.mode,place:v.place,
        camera:v.camera,camera_quaternion:v.cameraQuaternion,approved_mps:+d.wire[i].command.split(/\s+/)[4],top_m:+row.vehicle_top_m,bottom_m:+row.leaf_bottom_m,
        latch_engaged:Boolean(+row.latch_engaged),external:Boolean(+row.external_beam),beam_occupied:Boolean(+row.beam_occupied),
        pose_sha256:sha(JSON.stringify(v.binds)),poses_sha256:d.poses_sha256,wire_sha256:d.wire_sha256};
      packet(v.condition,rec);return rec;
    }
    async function capture(name){
      await evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))");
      const v=await observe(),buf=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92,fromSurface:true})).data,"base64");
      await writeFile(path.join(out,name),buf);proof.views[name]={...v,sha256:sha(buf)};
    }
    await capture("desktop.jpg");
    await press("[data-place=site]");await capture("whole-factory.jpg");await press("[data-view=plan]");await capture("plan.jpg");
    await press("[data-place=approach]");assert.equal((await state()).place,"approach");await press("[data-view=orbit]");await press("[data-place=gate]");
    const original=(await state()).camera;await evaluate("document.getElementById('floor3d').focus()");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowLeft",code:"ArrowLeft",windowsVirtualKeyCode:37});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowLeft",code:"ArrowLeft",windowsVirtualKeyCode:37});
    assert.notDeepEqual((await state()).camera,original);await click("resetCamera");assert.deepEqual((await state()).camera,original);
    for(const k of cases){await press("[data-case="+k+"]");proof.trials[k]={};
      for(const ev of topics[k]){await press("[data-event="+ev+"]");proof.trials[k][ev]=await observe();if(ev==="REOPEN")await capture("curtain.jpg");}}
    await press("[data-event=APPROACH]");await click("play");await until(()=>evaluate("shippingDoorInspection().tick>2"),"playback advances measured samples");await click("play");
    assert.equal((await state()).playing,false);
    await size(390,844);await press("[data-case=jammed]");await until(()=>evaluate("innerWidth===390"),"phone width");
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"));await capture("phone.jpg");
    assert.ok(await evaluate("document.querySelectorAll('.directory a').length>=5"));
    assert.deepEqual(exceptions,[]);await writeFile(path.join(out,"browser.json"),JSON.stringify(proof,null,2)+"\n");
  });
}
await checkSaved();
