// Continuous scheduler regression plus real mouse/touch operation of the five-unit desk.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {resolve,join} from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";
import vm from "node:vm";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [py,chrome,pageURL,output]=process.argv.slice(2);
const read=async p=>JSON.parse(await readFile(p)),sha=b=>createHash("sha256").update(b).digest("hex");
const base=resolve("results/endurance-review/factory-square/fleet"),out=output?resolve(output):base;
const page=resolve("submission/Factory-Square.html"),raw=resolve("results/endurance-v2/square-dispatch");
const cases=(await read(join(raw,"report.json"))).cases,site=await read("sim/factory_square.json");
const inventory=(await read("sim/square_equipment.json")).equipment;
const ids=["carrier","forklift","scout","forklift-2","carrier-2"];
const shift=[["carrier","shipping"],["forklift-2","dispatch"],["forklift","storage"],["scout","packing"],["carrier-2","shipping"]];
const retained=gunzipSync(await readFile("operator_ui/static/square_fleet_dispatch.4241f42d.js.gz"));
assert.equal(sha(retained),"14581bfba4bf39b1e7a7cb9f79d3917769180b297ac9915a9f10702e736d8541");
assert.ok((await readFile(page)).includes(retained),"The scheduler must come from the application under test");
const sandbox={};vm.createContext(sandbox);vm.runInContext(retained.toString("utf8"),sandbox);
const nativeRun=(await read(join(raw,"native.json"))).run_id;
const scheduler=sandbox.squareFleetSchedule(site,cases,inventory,nativeRun);
let clearance=Infinity,maxMoving=0;
function safety(s){
  assert.equal(s.vehicles.length,5);
  for(const [i,a] of s.vehicles.entries())for(const b of s.vehicles.slice(i+1)){
    const gap=Math.hypot(a.xy[0]-b.xy[0],a.xy[1]-b.xy[1])-a.radius_m-b.radius_m;
    assert.ok(gap>=-1e-8,"Overlapping reserved bodies: "+a.id+" / "+b.id);
    clearance=Math.min(clearance,gap);
  }
  maxMoving=Math.max(maxMoving,s.vehicles.filter(a=>a.state==="Moving").length);
}
function simulate(seconds){for(let i=0;i<Math.round(seconds/.05);i++){scheduler.update(.05);safety(scheduler.snapshot());}}
function sameJobCases(state){
  for(const h of state.history){const a=state.vehicles.find(v=>v.id===h.vehicle),row=cases.find(v=>v.seq===h.seq);
    assert.ok(row);assert.equal(h.run_id,nativeRun);assert.equal(row.vehicle,a.kind);assert.equal(row.origin_station,h.from);assert.equal(row.destination,h.to);assert.equal(row.decision,h.decision);}
}
for(const [id,to] of shift)assert.equal(scheduler.dispatch(id,to),true);
simulate(65);let status=scheduler.snapshot();sameJobCases(status);assert.equal(maxMoving,3);
assert.equal(status.vehicles.filter(a=>a.state==="Arrived").length,4);
assert.equal(status.vehicles.find(a=>a.id==="carrier-2").wait_for,"carrier");
assert.equal(new Set(status.vehicles.map(v=>v.xy.join(","))).size,5);
scheduler.reset();assert.ok(scheduler.dispatch("carrier","shipping"));assert.ok(scheduler.dispatch("carrier-2","shipping"));
simulate(20);assert.equal(scheduler.snapshot().vehicles.find(a=>a.id==="carrier-2").wait_for,"carrier");
assert.ok(scheduler.dispatch("carrier","dispatch"));simulate(100);status=scheduler.snapshot();
assert.equal(status.vehicles.find(a=>a.id==="carrier-2").station,"shipping");
scheduler.reset();assert.ok(scheduler.dispatch("forklift","service"));
const denied=scheduler.snapshot().vehicles.find(v=>v.id==="forklift");assert.equal(denied.state,"QNX hold");simulate(7);
assert.deepEqual(scheduler.snapshot().vehicles.find(v=>v.id==="forklift").xy,denied.xy);
const permit=scheduler.record("carrier","shipping",true);
assert.throws(()=>scheduler.dispatch("carrier","shipping",true,{...permit,mode:"LIVE_QNX",run_id:"fixture",xy_m:[[0,0],...permit.xy_m.slice(1)]}),/Unregistered/);
const safetyProof={max_moving:maxMoving,min_disc_margin_m:clearance,occupied_dock_wait:true,next_vacancy_released:true,native_hold_stationary:true};
const bindings={page_sha256:sha(await readFile(page)),wire_sha256:sha(await readFile(join(raw,"wire.json.gz"))),
  route_run_id:(await read(join(raw,"native.json"))).run_id};
async function verify(r,dir){
  for(const k of Object.keys(bindings))assert.equal(r[k],bindings[k],k);
  assert.equal(r.schema,"loadwise-square-fleet-browser/1");assert.deepEqual(r.scheduler,safetyProof);
  if(r.source.startsWith("https:")){
    assert.equal(r.application_html_sha256,bindings.page_sha256);assert.match(r.served_page_sha256,/^[0-9a-f]{64}$/);
    assert.ok(r.edge_script_bytes>=0&&r.edge_script_bytes<2600);assert.equal(r.public_authority,"RECORDED_QNX");
  }
  for(const [name,width] of [["desktop",1440],["phone",390]]){
    const v=r.views[name];assert.equal(v.width,width);assert.ok(v.inputs_trusted);assert.ok(v.projection_preserved);
    assert.equal(v.map_order.vehicle,"carrier-2");assert.equal(v.map_order.to,"storage");
    assert.ok(v.map_order.manifest?.cargo_label&&v.map_order.manifest?.target_label);assert.equal(v.map_order.manifest.shelf_level,"raised");
    assert.ok(v.session.vehicles.filter(a=>a.state==="Moving").length>=2&&v.session.vehicles.some(a=>a.state==="Waiting"));
    assert.equal(v.session.history.length,5);sameJobCases(v.session);
    assert.deepEqual(Object.keys(v.session.rendered_bodies).sort(),ids.toSorted());
    for(const a of v.session.vehicles){const b=v.session.rendered_bodies[a.id];assert.ok(b.mesh_parts>5&&b.visible);assert.deepEqual(b.xy,a.xy);}
    assert.ok(v.viewport_fits);assert.equal(v.reset_all,true);
  }
  for(const n of ["desktop.jpg","desktop-plan.jpg","phone.jpg"]){const jpg=await readFile(join(dir,n));assert.equal(jpg.readUInt16BE(),0xffd8);assert.equal(sha(jpg),r.images[n]);}
}
if(py==="--model"){console.log("PASS",safetyProof);process.exit(0);}
if(py==="--check"||py==="--check-public"){
  const dir=py==="--check-public"?resolve(base,"../online/fleet"):base;
  const record=await read(join(dir,"browser.json"));
  if(py==="--check-public")assert.ok(record.source.startsWith("https://")&&record.source.endsWith("/submission/Factory-Square.html#fleet"));
  await verify(record,dir);console.log("PASS recorded route tickets, five independent assignments, reservation clearance, occupied dock, map clicks, desktop and touch.");process.exit(0);
}
assert.ok(py&&chrome,"Provide PYTHON CHROME [pageURL] [outputDir], --check, or --model");
await mkdir(out,{recursive:true});
const target=pageURL?new URL(pageURL):pathToFileURL(page);target.hash="fleet";
if(pageURL){
  if(target.protocol==="file:")bindings.page_sha256=sha(await readFile(fileURLToPath(target)));
}
const report={schema:"loadwise-square-fleet-browser/1",...bindings,scheduler:safetyProof,source:pageURL&&target.protocol!=="file:"?target.href:"submission/Factory-Square.html#fleet",views:{},images:{}};
await withBrowser(py,chrome,async({cdp,evaluate,exceptions,info})=>{
  report.browser=info.product;
  for(const [label,w,h,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Page.navigate",{url:"about:blank"});await until(()=>evaluate("!window.squareFleetInspection"),"closed previous viewport");
    await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    await cdp("Page.navigate",{url:target.href});await until(()=>evaluate("document.body?.dataset.ready==='yes'&&window.squareFleetInspection?.().active"),"fleet initialized");
    if(target.protocol==="https:"&&label==="desktop"){
      Object.assign(report,await evaluate("("+publicSquareIdentity.toString()+")()"));
      assert.equal(report.application_html_sha256,bindings.page_sha256,"Signed public application mismatch");
      assert.equal(await evaluate("typeof window.squarePresenterRoute"),"undefined");
      report.public_authority=await evaluate("squareInspection().authority");
    }
    const snap=()=>evaluate("window.squareFleetInspection()");
    const initial=await snap();assert.equal(initial.mode,"orbit",label+" did not acquire WebGL (rendered bodies "+Object.keys(initial.rendered_bodies).length+")");
    const tap=async sel=>{
      const xy=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e||e.hidden||e.disabled)return null;
        e.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});const b=e.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;
        if(!e.contains(document.elementFromPoint(x,y)))return null;return {x,y};})()`);
      assert.ok(xy,"Pointer target inaccessible: "+sel);
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else{await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,...xy});await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",clickCount:1,...xy});}
    };
    const keyboardLast=async sel=>{
      const target=JSON.stringify(sel);await evaluate(`document.querySelector(${target}).focus()`);
      for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});
    };
    await tap('[data-fleet-actor="carrier-2"]');await until(async()=>(await snap()).selected==="carrier-2","actual Endurance 02 pin");
    await tap('[data-fleet-station="storage"]');await until(async()=>(await snap()).destination==="storage","actual storage station pin");
    await until(()=>evaluate("!!document.querySelector('#fleetCargo')&&!!document.querySelector('#fleetShelfTier')"),"cargo order editor");
    await keyboardLast("#fleetShelfTier");await tap("#fleetAssign");
    await until(async()=>(await snap()).history.length===1,"assigned shelf order");
    const first=(await snap()).history[0];assert.equal(first.vehicle,"carrier-2");assert.equal(first.to,"storage");assert.equal(first.manifest.shelf_level,"raised");
    await tap("#fleetShift");
    await until(async()=>{const q=await snap();return q.history.length===5&&q.vehicles.filter(v=>v.state==="Moving").length>=2&&q.vehicles.some(v=>v.state==="Waiting");},"concurrent freight movement");
    await tap("#fleetPause");await until(async()=>(await snap()).paused,"paused coherent camera");
    const session=await snap();assert.equal(session.mode,"orbit",label+" lost orbit view while dispatching");sameJobCases(session);
    const shot=async name=>{
      const box=await evaluate(`(()=>{window.scrollTo(0,0);const r=document.querySelector('.workspace').getBoundingClientRect();
        return {x:0,y:Math.max(0,r.top+scrollY-7),width:innerWidth,height:Math.ceil(r.height+15),scale:1};})()`);
      const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:89,captureBeyondViewport:true,fromSurface:true,clip:box})).data,"base64");
      await writeFile(join(out,name),b);report.images[name]=sha(b);
    };
    await shot(label+".jpg");await tap('[data-mode="plan"]');await until(async()=>(await snap()).mode==="plan","plan selection");
    const plan=await snap();assert.deepEqual(plan.vehicles,session.vehicles);
    if(!mobile)await shot("desktop-plan.jpg");
    const viewport=await evaluate("document.documentElement.scrollWidth<=innerWidth+1");
    await tap("#fleetReset");const reset=await snap();
    report.views[label]={width:w,height:h,inputs_trusted:true,map_order:first,session,projection_preserved:true,
      reset_all:reset.history.length===0&&reset.vehicles.every(v=>v.state==="Ready"),viewport_fits:viewport};
  }
  assert.deepEqual(exceptions,[]);
});
await verify(report,out);await writeFile(join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
console.log("PASS five-unit fleet, physical map inputs, cargo tier, QNX routes, local reservations and three signed views.",bindings.page_sha256);
