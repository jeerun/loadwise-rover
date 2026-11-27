// Exercise the production placement controls and the same shuttle shown on the fleet map.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {withBrowser, until} from "./chromium.mjs";

const [python,chrome,target] = process.argv.slice(2);
const repo=fileURLToPath(new URL("../",import.meta.url));
const app=path.join(repo,"submission/Fleet-Orders.html");
const url=target || pathToFileURL(app).href;
const online=/^https:\/\//.test(url);
const out=path.join(repo,"results/endurance-review/factory-square/placement-controls",online?"online":"offline");
const sha=b=>createHash("sha256").update(b).digest("hex");
const appHash=sha(await readFile(app));
const receipt={scope:"Browser placement shift; rail commands and host-plant pose from archived native trials.",
  map_sha256:appHash,views:{}};
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,onEvent,info})=>{
  receipt.browser=info.product;
  onEvent("Runtime.exceptionThrown",p=>console.error(p.exceptionDetails.exception?.description || p.exceptionDetails.text));
  async function tap(selector,touch){
    const q=JSON.stringify(selector);
    const p=await evaluate(`(()=>{const e=document.querySelector(${q});if(!e||e.disabled)return null;
      e.scrollIntoView({block:"nearest",inline:"nearest"});const r=e.getBoundingClientRect();
      const x=r.left+r.width/2,y=r.top+r.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
    assert.ok(p,"Visible actionable control "+selector);
    if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[p]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
    else {await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,...p});
      await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",clickCount:1,...p});}
  }
  async function screenshot(stem) {
    const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91})).data,"base64");
    await writeFile(path.join(out,stem+".jpg"),bytes);return sha(bytes);
  }
  for(const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"try{sessionStorage.setItem('loadwise.ident.seen','1')}catch{}"});
    await cdp("Page.navigate",{url});await until(()=>evaluate("!!window.factoryWorkcells && document.body.dataset.fleet==='true'"),"operator map");
    if(online)assert.equal(await evaluate("fetch('../manifest.json').then(r=>r.json()).then(m=>m.fleet_orders_application_sha256)"),appHash);
    await tap("#factoryControlButton",touch);
    assert.equal(await evaluate("document.querySelectorAll('#workcellZones>div').length"),6);
    assert.equal(await evaluate("document.querySelector('#factoryWorkcellDesk').scrollWidth>document.querySelector('#factoryWorkcellDesk').clientWidth+1"),false);
    const floor=await screenshot(name+"-placement");
    const departments={};
    const loads=["parts-case","parts-case","scout-visit","loaded-pallet","loaded-pallet","loaded-pallet"];
    const targets=["storage-low","conveyor","service","packing","dispatch","shipping"];
    for(const [idx,zone] of [..."ABCDEF"].entries()){
      const row="#workcellZones>div:nth-child("+(idx+1)+")";
      await tap(row+" button:first-of-type",touch);
      assert.equal(await evaluate("fleetSection.value"),zone);await tap("#factoryControlButton",touch);
      if(zone!=="C"){
        await tap(row+" button:nth-of-type(2)",touch);
        assert.deepEqual(await evaluate("[deliveryLoad.value,deliveryTo.value]"),[loads[idx],targets[idx]]);
        await tap("#factoryControlButton",touch);
      }
      await tap(row+" button:last-of-type",touch);
      if(["A","D","E"].includes(zone)){
        assert.equal(await evaluate("factoryShelfDesk.open && shelfZone.value"),zone);await tap("#shelfClose",touch);
      }else if(zone==="C"){
        assert.deepEqual(await evaluate("[deliveryLoad.value,deliveryTo.value]"),[loads[idx],targets[idx]]);
      }else{
        const panel=zone==="B"?"conveyor":"receiving";
        assert.equal(await evaluate("document.querySelector('[data-workcell-panel=\""+panel+"\"]').hidden"),false);
        if(zone==="F")await until(()=>evaluate("Boolean(document.querySelector('#freightOrderMount [data-go]'))"),"F freight cell");
        await tap("#workcellClose",touch);
      }
      departments[zone]={target:targets[idx],load:loads[idx],
        operation:{A:"stock ledger",B:"case conveyor",C:"Scout route",D:"stock ledger",E:"stock ledger",F:"freight pickup"}[zone]};
      await tap("#factoryControlButton",touch);
    }
    await tap("#workcellTable",touch);
    assert.equal(await evaluate("rackSlotDesk.open && rackSlotStands.querySelectorAll('button').length"),2);
    await tap("#rackSlotClose",touch);await tap("#factoryControlButton",touch);
    await tap('.workcellNav [data-workcell="rail"]',touch);
    for (const id of ["P1","P2","P3"]) {
      await tap("#rt"+id,touch);await tap('#rtAction[data-action="load"]',touch);
      await tap('#rtAction[data-action="secure"]',touch);
    }
    assert.deepEqual(await evaluate("squareRailInspection().mesh.loaded_positions"),["P1","P2","P3"]);
    const manifest=await evaluate("factoryWorkcells.inspection().rail");
    assert.equal(new Set(manifest.slots.map(s=>s.unit_id)).size,3);
    assert.ok(manifest.slots.every(s=>s.loaded && s.secured && s.mass_kg===120));
    assert.ok(manifest.stowage.ready);assert.deepEqual(manifest.stowage.errors,[]);
    assert.equal(manifest.stowage.gross_kg,880);
    await evaluate("rtFit.closest('details').open=true;rtFit.scrollIntoView({block:'nearest'})");
    const stowage=await screenshot(name+"-stowage");
    await evaluate("rtDestination.value='north';rtDestination.dispatchEvent(new Event('change'));fleetRate.value='12';fleetRate.dispatchEvent(new Event('change'))");
    await tap('#rtAction[data-action="dispatch"]',touch);await tap("#workcellClose",touch);
    await until(()=>evaluate("factoryWorkcells.inspection().rail.time_s>1"),"advancing shuttle");
    const joined=await evaluate(`(()=>{const s=factoryWorkcells.inspection().rail,m=squareRailInspection();
      return {run:s.run_id,seq:s.seq,map_seq:m.seq,case:s.case_id,pose:[s.x_m,s.y_m,s.yaw_rad],
        drawn:[m.mesh.car_x_m,m.mesh.car_y_m,m.mesh.car_yaw_rad],loaded:m.mesh.loaded_positions};})()`);
    assert.equal(joined.seq,joined.map_seq);assert.deepEqual(joined.pose,joined.drawn);
    await until(()=>evaluate("factoryWorkcells.inspection().rail.phase==='arrived'"),"north berth",120000);
    const arrival=await evaluate("factoryWorkcells.inspection().rail");
    assert.ok(arrival.release_permit && arrival.speed_m_s===0 && arrival.at_berth==="north");
    await tap("#factoryControlButton",touch);await tap('.workcellNav [data-workcell="rail"]',touch);
    await tap('#rtAction[data-action="unload"]',touch);
    assert.equal(await evaluate("squareRailInspection().mesh.loaded_positions.length"),2);
    receipt.views[name]={width,height,touch_emulated:touch,departments,joined,manifest:{slots:manifest.slots,checks:manifest.stowage},arrival:{seq:arrival.seq,time_s:arrival.time_s,
      command_m_s:arrival.command_m_s,at_berth:arrival.at_berth,release_permit:arrival.release_permit},
      screenshots:{[name+"-placement.jpg"]:floor,[name+"-stowage.jpg"]:stowage}};
    assert.deepEqual(exceptions,[]);
  }
});
await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS placement controls, 2 stands, 3 captive positions, map pose and recorded north release on desktop and touch emulation");
