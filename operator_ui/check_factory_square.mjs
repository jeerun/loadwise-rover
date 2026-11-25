// Compare the offline square dispatch UI against actual native route replies and the surveyed floor.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser,until} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),rel=p=>path.join(root,p);
const input="results/endurance-v2/square-dispatch",out=rel("results/endurance-review/factory-square/browser");
const html=rel("submission/Factory-Square.html"),sha=b=>createHash("sha256").update(b).digest("hex");
const hash=async f=>sha(await readFile(f)),json=async f=>JSON.parse(await readFile(f));
const [python,chrome]=process.argv.slice(2),checking=python==="--check";
if(!checking&&(!python||!chrome))throw Error("Usage: node operator_ui/check_factory_square.mjs <python> <chrome> or --check.");
const site=await json(rel("sim/factory_square.json")),inventory=(await json(rel("sim/square_equipment.json"))).equipment;
const report=await json(rel(input+"/report.json")),wire=JSON.parse(gunzipSync(await readFile(rel(input+"/wire.json.gz"))));
const ids=Object.fromEntries(report.cases.map(c=>[c.case,c])),receipts=Object.fromEntries(wire.map(r=>[r.case,r]));
const nodes=Object.fromEntries(site.nodes.map(n=>[n.id,n.xy_m])),raw=await readFile(html);
const embedded=JSON.parse(gunzipSync(Buffer.from(/<script id="records" type="text\/plain">([A-Za-z0-9+/=]+)<\/script>/.exec(raw.toString("utf8"))[1],"base64")));
assert.deepEqual(embedded.site,site);assert.deepEqual(embedded.shipping.squareFleet.inventory.equipment,inventory);
assert.equal(report.status,"PASS");assert.equal(wire.length,186);assert.equal(Object.keys(ids).length,wire.length);
assert.deepEqual(embedded.dispatch.cases,report.cases);assert.equal(sha(Buffer.from(embedded.dispatch.raw_wire_b64,"base64")),await hash(rel(input+"/wire.json.gz")));
assert.equal((await readFile(rel("submission/Mixed-Floor.html"),"utf8")).includes('id="dispatchLink" class="jump" href="Factory-Square.html"'),true);
for(const caseRow of report.cases){const p=receipts[caseRow.case].command.split(/\s+/);
  assert.equal(p[0],"LWSQ1");assert.equal(p[2],report.run_id);assert.equal(+p[3],caseRow.seq);assert.equal(p[4],caseRow.decision);assert.equal(p[5],caseRow.reason);
  assert.deepEqual(p.slice(9,-1).map(k=>nodes[k]),caseRow.xy_m);assert.equal(+p[8],caseRow.xy_m.length);}
const selected=["carrier-dispatch-shipping-open","carrier-dispatch-shipping-closed","carrier-isolated-shipping","carrier-blocked-conveyor","carrier-expired-survey",
  "forklift-width-limited","carrier-clear-at-same-width","scout-dispatch-service-open","carrier-storage-conveyor-open"];
const views={"desktop.jpg":[1440,900],"phone.jpg":[390,844],"plan.jpg":[1440,900],"hold.jpg":[1440,900],"equipment.jpg":[1440,900],
  "floor-camera.jpg":[1440,900],"phone-floor-camera.jpg":[390,844]};
const proof={schema:"loadwise-square-factory-browser/1",html_sha256:sha(raw),run_id:report.run_id,wire_sha256:await hash(rel(input+"/wire.json.gz")),
  site_sha256:await hash(rel("sim/factory_square.json")),inventory_sha256:await hash(rel("sim/square_equipment.json")),routes:{},views:{},equipment:{},departments:{}};
function checkRoute(v){
  const c=ids[v.case];assert.ok(c);assert.equal(c.decision,v.decision);assert.deepEqual(c.xy_m,v.xy_m);assert.deepEqual(c.closed_edges,v.closed_edges);
  assert.equal(v.length_text,c.decision==="HOLD"?"—":c.distance_m.toFixed(2)+" m");assert.equal(v.clearance_text,c.decision==="HOLD"?"—":c.min_clearance_m.toFixed(2)+" m");
  assert.equal(v.vehicle,c.vehicle);assert.equal(v.origin,c.origin_station);assert.equal(v.destination,c.destination);
}
function jpegSize(b){assert.equal(b.readUInt16BE(0),0xffd8);for(let i=2;i<b.length-8;){assert.equal(b[i++],255);const m=b[i++],l=b.readUInt16BE(i);
  if([0xc0,0xc1,0xc2].includes(m))return [b.readUInt16BE(i+5),b.readUInt16BE(i+3)];assert.ok(l>1);i+=l;}throw Error("JPEG dimensions missing");}
function fitted(rows,w,h){assert.equal(rows.length,4);assert.deepEqual(rows.map(p=>p.xy),[[22.8,-5.55],[58.8,-5.55],[58.8,30.45],[22.8,30.45]]);
  for(const p of rows){assert.ok(p.screen[0]>=-.5&&p.screen[0]<=w+.5);assert.ok(p.screen[1]>=-.5&&p.screen[1]<=h+.5);}}
function span(v){return [0,1].map(i=>Math.max(...v.corners.map(p=>p.screen[i]))-Math.min(...v.corners.map(p=>p.screen[i])));}
async function saved(){
  const r=await json(path.join(out,"browser.json"));
  for(const k of ["schema","html_sha256","run_id","wire_sha256","site_sha256","inventory_sha256"])assert.equal(r[k],proof[k]);
  for(const k of selected)checkRoute(r.routes[k]);assert.equal(Object.keys(r.routes).length,selected.length);
  for(const d of site.departments)assert.deepEqual(r.departments[d.id],{name:d.name,href:d.href});
  assert.deepEqual(Object.keys(r.equipment).sort(),inventory.map(i=>i.id).sort());
  for(const item of inventory)assert.deepEqual(r.equipment[item.id],{department:item.department,name:item.name,state:item.state,href:item.href});
  assert.equal(r.renderer.length>0,true);assert.equal(r.download_sha256,proof.wire_sha256);
  for(const [n,dim] of Object.entries(views)){const f=await readFile(path.join(out,n));assert.equal(r.views[n].sha256,sha(f));assert.deepEqual(jpegSize(f),dim);
    checkRoute(r.views[n].route);if(["desktop.jpg","phone.jpg","plan.jpg"].includes(n))fitted(r.views[n].corners,...r.views[n].canvas);}
  assert.equal(r.views["phone.jpg"].mode,"orbit");assert.equal(r.views["plan.jpg"].mode,"plan");assert.equal(r.views["hold.jpg"].route.decision,"HOLD");
  for(const n of ["desktop.jpg","phone.jpg"]){const v=r.views[n],p=span(v);assert.deepEqual(v.site_span_px,p);
    assert.ok(p[0]/v.canvas[0]>.84);assert.ok(p[1]/v.canvas[1]>.75);}
  for(const n of ["floor-camera.jpg","phone-floor-camera.jpg"]){const v=r.views[n];assert.equal(v.lens,"floor");assert.equal(v.equipment,"carrier_f");
    assert.ok(v.camera[2]>.5&&v.camera[2]<1.9);assert.ok(Math.hypot(v.camera[0]-42.6,v.camera[1]-1.5)<5);}
  assert.equal(r.views["equipment.jpg"].halo[2],.02);assert.deepEqual(r.views["equipment.jpg"].halo.slice(0,2),inventory.find(e=>e.id==="forklift_d").xy_m);
  console.log("PASS square factory · 186 native QNX route decisions, 8 equipment placements, 6 departments · desktop and 390px emulated viewport");
}
if(!checking){
  await mkdir(out,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions,click})=>{
    proof.browser=info.product;await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    const size=(width,height)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await size(1440,900);await cdp("Page.navigate",{url:pathToFileURL(html).href});
    await until(()=>evaluate("document.body?.dataset.ready==='yes'||document.getElementById('outcome')?.textContent==='Layout unavailable'"),"square survey");
    if(!await evaluate("typeof squareInspection==='function'"))throw Error(await evaluate("reason.textContent"));
    await until(()=>evaluate("squareInspection().draw && squareInspection().texturesReady"),"material loading");
    proof.renderer=await evaluate("(()=>{const g=world.getContext('webgl2'),ext=g.getExtension('WEBGL_debug_renderer_info');return g.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:g.RENDERER);})()");
    const state=()=>evaluate("squareInspection()"),press=s=>evaluate("document.querySelector("+JSON.stringify(s)+").click()");
    const select=(key,val)=>evaluate("(()=>{const s=document.getElementById("+JSON.stringify(key)+");s.value="+JSON.stringify(val)+";if(!s.value)throw Error('Unavailable option '+s.id);s.dispatchEvent(new Event('change'));})()");
    const sample=async()=>{const v=await state(),fields=await evaluate("Object.fromEntries(['vehicle','origin','destination'].map(k=>[k,document.getElementById(k).value]))");
      const r={case:v.case,decision:v.decision,xy_m:v.xy_m,closed_edges:v.closed_edges,...fields,length_text:await evaluate("distance.textContent"),clearance_text:await evaluate("clearance.textContent")};
      checkRoute(r);return r;};
    const route=async k=>{const c=ids[k];await select("vehicle",c.vehicle);await select("origin",c.origin_station);await select("destination",c.destination);await select("condition",k);
      const v=await sample();assert.equal(v.case,k);return v;};
    async function shot(n){await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      const v=await state(),dim=await evaluate("[map.clientWidth,map.clientHeight]");
      const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:94,fromSurface:true})).data,"base64");
      await writeFile(path.join(out,n),img);const shot=proof.views[n]={sha256:sha(img),mode:v.mode,department:v.department,equipment:v.equipment,lens:v.lens,halo:v.halo,
        corners:v.world_corners,canvas:dim,route:await sample(),camera:v.camera};shot.site_span_px=span(shot);}
    const initial=await state();assert.deepEqual(initial.bounds,site.bounds_xy_m);assert.equal(initial.case,selected[0]);assert.equal(initial.mode,"orbit");
    assert.deepEqual(initial.asset_ids.sort(),inventory.map(i=>i.id).sort());assert.ok(Object.keys(initial.register.portals).length===site.portals.length);
    await shot("desktop.jpg");
    assert.equal(await evaluate("liveDesk.hidden"),true);assert.equal(initial.authority,"RECORDED_QNX");
    assert.equal(await evaluate("document.querySelector('header nav a').getAttribute('href')"),"Factory-Photographs.html");
    await click("floorCamera");await shot("floor-camera.jpg");await click("whole");assert.equal((await state()).lens,"survey");
    for(const d of site.departments){await click("whole");await press('#pins [data-department="'+d.id+'"]');const v=await state();assert.equal(v.department,d.id);
      proof.departments[d.id]={name:await evaluate("cellTitle.textContent"),href:await evaluate("workcellLink.getAttribute('href')")};}
    for(const item of inventory){await click("whole");await select("equipment",item.id);const v=await state();assert.equal(v.equipment,item.id);
      assert.equal(v.department,item.department);assert.ok((await evaluate("cellCode.textContent")).startsWith(item.state));
      proof.equipment[item.id]={department:v.department,name:await evaluate("cellTitle.textContent"),state:item.state,href:await evaluate("workcellLink.getAttribute('href')")};
      if(item.kind==="forklift")await shot("equipment.jpg");}
    await click("whole");await evaluate("world.focus()");const original=(await state()).camera;
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});assert.notDeepEqual((await state()).camera,original);
    for(const k of selected){proof.routes[k]=await route(k);
      if(k===selected[1]){await press("[data-mode=plan]");await shot("plan.jpg");await press("[data-mode=orbit]");}
      if(k==="forklift-width-limited")await shot("hold.jpg");}
    await route(selected[0]);await size(390,844);await until(()=>evaluate("innerWidth===390"),"390px emulation");await click("whole");
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"));await shot("phone.jpg");
    await click("floorCamera");await shot("phone-floor-camera.jpg");await click("whole");
    await press("#departmentSelector [data-department=C]");assert.equal((await state()).department,"C");await click("whole");
    const payload=await evaluate("fetch(wireDownload.href).then(r=>r.arrayBuffer()).then(b=>crypto.subtle.digest('SHA-256',b)).then(b=>Array.from(new Uint8Array(b),n=>n.toString(16).padStart(2,'0')).join(''))");
    assert.equal(payload,proof.wire_sha256);proof.download_sha256=payload;
    assert.deepEqual(exceptions,[]);await writeFile(path.join(out,"browser.json"),JSON.stringify(proof,null,2)+"\n");
  });
}
await saved();
