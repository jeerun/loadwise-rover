import assert from "node:assert/strict";
import path from "node:path";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";

const [python,browser,target]=process.argv.slice(2);
const app="submission/Fleet-Orders.html", bundle="submission/factory-freight.js";
const url=new URL(target||pathToFileURL(path.resolve(app)));
url.searchParams.set("workcell","receiving");
const out=path.resolve("results/endurance-review/factory-square/freight-orders",target?"online":"offline");
const hash=b=>createHash("sha256").update(b).digest("hex");
const receipt={map_sha256:hash(await readFile(app)),workcell_sha256:hash(await readFile(bundle)),views:{}};
await mkdir(out,{recursive:true});
await withBrowser(python,browser,async({cdp,evaluate,exceptions,onEvent,info})=>{
  receipt.browser=info.product;
  onEvent("Runtime.exceptionThrown",e=>console.error(e.exceptionDetails.exception?.description || e.exceptionDetails.text));
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"try{sessionStorage.setItem('loadwise.ident.seen','1')}catch{}"});
    await cdp("Page.navigate",{url:url.href});
    await until(()=>evaluate("!!window.factoryWorkcells && !!document.querySelector('[data-bay=P1]')"),"mixed freight controls",55000);
    if(target){
      const response=await evaluate("fetch('factory-freight.js').then(r=>r.arrayBuffer()).then(b=>crypto.subtle.digest('SHA-256',b)).then(h=>Array.from(new Uint8Array(h),v=>v.toString(16).padStart(2,'0')).join(''))");
      assert.equal(response,receipt.workcell_sha256);
    }
    const set=(bay,id)=>evaluate(`(()=>{const f=document.querySelector('[data-bay=${bay}]');f.value=${JSON.stringify(id)};
      f.dispatchEvent(new Event('change',{bubbles:true}));return f.value})()`);
    const click=async selector=>{
      const point=await evaluate(`(async()=>{const e=document.querySelector(${JSON.stringify(selector)});e.scrollIntoView({block:'center',behavior:'instant'});
        await new Promise(requestAnimationFrame);const r=e.getBoundingClientRect();const x=r.x+r.width/2,y=r.y+r.height/2;
        return !e.disabled && e.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
      assert.ok(point,"Visible action "+selector);
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else{await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,...point});await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",clickCount:1,...point});}
    };
    const inspect=()=>evaluate("factoryWorkcells.inspection().freight_orders");
    await click("[data-fill]");
    assert.deepEqual(await evaluate("[...document.querySelectorAll('[data-bays] select')].map(x=>x.value)"),["F-N1-L1-B5","F-N1-L1-B3","F-N1-L1-B1"]);
    assert.equal(await evaluate("document.querySelector('[data-bay=P3] option[value=F-N1-L1-B4]')===null && document.querySelector('[data-oversize]').textContent.includes('Conveyor sprockets')"),true);
    assert.equal(await set("P3","F-N1-L1-B5"),"F-N1-L1-B5");
    assert.equal(await set("P2","F-N1-L1-B3"),"F-N1-L1-B3");
    assert.equal(await set("P1","F-N1-L1-B1"),"F-N1-L1-B1");
    assert.equal(await evaluate("document.querySelector('[data-bay=P2] option[value=F-N1-L1-B5]').disabled"),true);
    await click("[data-go]");
    let state=await inspect();assert.equal(state.phase,"retrieving",await evaluate("document.querySelector('[data-notice]').textContent"));
    assert.ok(await evaluate("shippingRackMap.rack.cancel(shippingRackMap.rack.snapshot().active.id).ok"));
    await evaluate("factoryWorkcells.advance(.5)");
    assert.equal((await inspect()).phase,"held");
    await click("[data-go]");assert.equal((await inspect()).phase,"retrieving");
    await evaluate(`(()=>{for(let i=0;i<3;i++){const job=shippingRackMap.rack.snapshot().active;if(!job)break;
      shippingRackMap.step(job.remaining_s+.001);factoryWorkcells.advance(.11);}})()`);
    state=await inspect();assert.equal(state.phase,"loading");
    assert.deepEqual(state.plan.map(p=>p.mass_kg),[24.3,25.1,23]);assert.ok(Math.abs(state.west.planned_mass_kg-72.4)<1e-8);
    assert.equal(await evaluate("shippingRackMap.rack.snapshot().slots.filter(s=>['F-N1-L1-B5','F-N1-L1-B3','F-N1-L1-B1'].includes(s.id)).every(s=>!s.cargo_id && !s.reserved_by)"),true);
    await evaluate("for(let i=0;i<150;i++){const s=factoryWorkcells.inspection().freight_orders.west;if(s.active_slot_id==='P2'&&s.phase==='index_deck'&&s.phase_elapsed_s>1)break;factoryWorkcells.advance(1)};document.querySelector('.rail-cut').scrollIntoView({block:'center',behavior:'instant'})");
    assert.equal((await inspect()).west.secured_count,1);
    await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
    const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:88})).data,"base64");
    await writeFile(path.join(out,name+".jpg"),bytes);
    await evaluate("factoryWorkcells.advance(240)");
    state=await inspect();assert.equal(state.phase,"ready");assert.equal(state.west.secured_count,3);
    assert.ok(state.deck.slots.every(p=>p.size_m && Math.abs(p.size_m[2]-.49)<1e-6));
    assert.deepEqual(state.history.filter(h=>h.event.startsWith("secured")).map(h=>h.slot_id),["P3","P2","P1"]);
    await click("[data-go]");await evaluate("factoryWorkcells.advance(4)");
    state=await inspect();assert.equal(state.phase,"outbound");assert.ok(state.deck.speed_m_s>0);
    const drawn=await evaluate("squareRailInspection()");
    assert.equal(drawn.run_id,null);assert.equal(drawn.mode,"browser freight");assert.ok(Math.abs(drawn.mesh.car_x_m-state.deck.x_m)<.5);
    await click("[data-floor]");assert.equal(await evaluate("factoryWorkcellDesk.open"),false);
    await click("#workcellActivity button");assert.equal(await evaluate("factoryWorkcellDesk.open && !document.querySelector('[data-workcell-panel=receiving]').hidden"),true);
    await evaluate("factoryWorkcells.advance(120)");await click("[data-go]");
    state=await inspect();assert.equal(state.delivered.length,3);assert.equal(state.phase,"empty");
    await click("[data-go]");await evaluate("factoryWorkcells.advance(120)");
    state=await inspect();assert.equal(state.phase,"draft");assert.equal(state.deck.at_berth,"west");
    assert.equal(await evaluate("document.querySelector('[data-bay=P1] option[value=F-N1-L1-B1]')===null"),true);
    assert.equal(await evaluate("factoryWorkcellDesk.scrollWidth<=factoryWorkcellDesk.clientWidth+1"),true);
    receipt.views[name]={width,height,touch_emulation:mobile,screenshot_sha256:hash(bytes),order:state.delivered};
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS mixed Shipping F stock to RT1, three captures, travel, discharge, empty return; desktop and phone viewport");
