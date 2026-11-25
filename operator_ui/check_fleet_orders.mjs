// Join actual browser work orders with the registered load experiments and QNX routes.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,target,dest]=process.argv.slice(2);
const page=resolve(target||"submission/Factory-Square.html");
const folder=resolve(dest||"results/endurance-review/factory-square/fleet-orders");
const raw=async p=>JSON.parse(await readFile(p,"utf8")),sha=b=>createHash("sha256").update(b).digest("hex");
const pageHash=sha(await readFile(page));
const routes=await raw("results/endurance-v2/square-dispatch/report.json");
const cargoPaths=["results/endurance-v2/shelf/raised/trial.json","results/endurance-v2/mixed-floor/report.json","results/shoulder-transfer/native/nominal/motion/receipt.json"];
const source=await Promise.all(cargoPaths.map(async p=>({data:await raw(p),hash:sha(await readFile(p))})));
async function verify(report){
  assert.equal(report.schema,"loadwise-fleet-orders-browser/1");assert.equal(report.page_sha256,pageHash);
  assert.deepEqual(report.errors,[]);
  assert.equal(report.refused.heavy,false);assert.equal(report.refused.duplicate,false);assert.equal(report.refused.fork_shelf,false);
  const expected=[
    ["carrier","parts-case","storage","raised",source[0].data.shelf_top_m,source[0].data.instantiated.free_case_kg],
    ["forklift","loaded-pallet","dispatch",null,null,source[1].data.mass_kg.pallet],
    ["scout","service-part","packing",null,null,source[2].data.plant.specimen_mass_kg]];
  assert.equal(report.history.length,expected.length);
  for(const [i,h] of report.history.entries()){
    const m=h.manifest,row=routes.cases.find(c=>c.seq===h.seq);
    assert.deepEqual([h.vehicle,m.cargo_id,m.station_id,m.shelf_level,m.height_m,m.mass_kg],expected[i]);
    assert.equal(row.decision,h.decision);assert.equal(row.origin_station,h.from);assert.equal(row.destination,h.to);
    assert.equal(row.vehicle,m.vehicle_kind);assert.equal(h.decision,"ADMIT");assert.equal(m.completion_event,"station_arrival");
    assert.equal(m.source_sha256,source[i].hash);assert.equal(m.source_run_id,source[i].data.run_id);
    assert.equal(m.reference,["RACK-679","PALLET-07","SERVICE-12"][i]);assert.equal(h.arrived_at,undefined);
  }
  assert.equal(report.source_link,"index.html#shelftransfer");
  assert.deepEqual(report.phone.viewport,[390,844]);assert.ok(report.phone.overflow<=1);
  assert.equal(report.phone.shortcut,"CV1 → A · Edit order");assert.equal(report.phone.focus,"fleetCargo");
  assert.ok(report.phone.map_px>=250);assert.match(report.manifest_text,/Upper shelf · 679 mm/);
  assert.match(report.manifest_text,/Loaded pallet/);assert.match(report.manifest_text,/Service part/);
  assert.deepEqual(report.download.orders,report.history);assert.equal(report.download.completion_event,"station_arrival");
  for(const name of ["desktop","phone-map","phone","orders"]){assert.equal(sha(await readFile(join(folder,name+".jpg"))),report.images[name]);}
}
if(python==="--check"){
  await verify(await raw(join(folder,"browser.json")));console.log("PASS fleet order masses, selected shelf, map jobs, QNX sequences, exported manifest and browser images.");process.exit(0);
}
if(!chrome)throw Error("Supply Python and a Chromium executable, or --check.");
await mkdir(folder,{recursive:true});const report={schema:"loadwise-fleet-orders-browser/1",page_sha256:pageHash,images:{},refused:{}};
await withBrowser(python,chrome,async({cdp,evaluate,click,info,exceptions})=>{
  report.browser=info.product;
  const screen=async name=>{const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91})).data,"base64");
    report.images[name]=sha(b);await writeFile(join(folder,name+".jpg"),b);};
  const size=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  const choose=(id,value)=>evaluate("(()=>{const n=document.getElementById("+JSON.stringify(id)+");n.value="+JSON.stringify(value)+";n.dispatchEvent(new Event('change',{bubbles:true}))})()");
  let touch=false;
  async function pointClick(selector){
    const query=JSON.stringify(selector);
    const point=await evaluate(`(async()=>{const n=document.querySelector(${query});n.scrollIntoView({block:"nearest",inline:"nearest"});
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
      const b=n.getBoundingClientRect(),x=(b.left+b.right)/2,y=(b.top+b.bottom)/2;
      const cover=document.elementFromPoint(x,y);
      if(!n.contains(cover))throw Error("Covered map control "+${query}+" by "+cover?.tagName+"#"+cover?.id+"."+cover?.className+" at "+[x,y]);return {x,y}})()`);
    if(touch){
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    }else{
      for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
    }
  }
  const mapClick=(kind,id)=>pointClick("[data-fleet-"+kind+"="+id+"]");
  const ref=text=>evaluate("(()=>{const n=document.getElementById('fleetLoadReference');n.closest('details').open=true;n.value="+JSON.stringify(text)+";n.dispatchEvent(new Event('input',{bubbles:true}));n.closest('details').open=false})()");
  const canSend=()=>evaluate("!document.getElementById('fleetAssign').disabled");
  const history=()=>evaluate("squareFleetInspection().history");
  const send=async n=>{assert.equal(await canSend(),true);await click("fleetAssign");await until(async()=>(await history()).length===n,"work order accepted");};
  await size(1440,900,false);await cdp("Page.navigate",{url:pathToFileURL(page).href+"#fleet"});
  await until(()=>evaluate("window.squareFleetInspection?.().active&&!!document.getElementById('fleetCargo')"),"fleet controls");
  await click("fleetPause");
  await mapClick("actor","carrier");await mapClick("station","storage");await choose("fleetCargo","loaded-pallet");
  report.refused.heavy=await canSend();
  await choose("fleetCargo","parts-case");await choose("fleetShelfTier","raised");await ref("RACK-679");
  report.source_link=await evaluate("document.querySelector('#fleetLoadEvidence a').getAttribute('href')");
  await evaluate("document.getElementById('fleetCargo').scrollIntoView({block:'center'})");
  await screen("desktop");await send(1);
  await mapClick("actor","forklift");await mapClick("station","storage");await choose("fleetShelfTier","raised");
  report.refused.fork_shelf=await canSend();await mapClick("station","dispatch");await ref("RACK-679");
  report.refused.duplicate=await canSend();await ref("PALLET-07");await send(2);
  await mapClick("actor","scout");await mapClick("station","packing");await ref("SERVICE-12");await send(3);
  report.history=await history();
  await evaluate("document.getElementById('fleetOrderBook').open=true;document.getElementById('fleetHistory').scrollIntoView({block:'center'})");
  report.manifest_text=await evaluate("document.getElementById('fleetHistory').innerText");await screen("orders");
  report.download=await evaluate(`(async()=>{let got;const old=URL.createObjectURL,action=HTMLAnchorElement.prototype.click;
    try{URL.createObjectURL=b=>{got=b;return old.call(URL,b)};HTMLAnchorElement.prototype.click=function(){};
      document.getElementById('fleetSaveOrders').click();return JSON.parse(await got.text());}
    finally{URL.createObjectURL=old;HTMLAnchorElement.prototype.click=action;}})()`);
  await size(390,844,true);await cdp("Emulation.setTouchEmulationEnabled",{enabled:true});touch=true;await click("fleetReset");
  await mapClick("actor","carrier");await mapClick("station","storage");await choose("fleetCargo","parts-case");await choose("fleetShelfTier","raised");
  await evaluate("document.getElementById('fleetOrderBook').open=false;document.getElementById('map').scrollIntoView({block:'start'})");
  await screen("phone-map");await pointClick("#fleetEditMapOrder");
  await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
  report.phone=await evaluate("({viewport:[innerWidth,innerHeight],overflow:document.documentElement.scrollWidth-innerWidth,map_px:document.getElementById('map').offsetHeight,shortcut:document.getElementById('fleetEditMapOrder').textContent,focus:document.activeElement.id})");
  await screen("phone");report.errors=exceptions;
});
await verify(report);await writeFile(join(folder,"browser.json"),JSON.stringify(report,null,2)+"\n");
console.log("PASS three distinct load orders at the same clock, native shelf measurements, incompatible loads rejected and export reproduced.");
