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
const transport=target?(["localhost","127.0.0.1","[::1]"].includes(url.hostname)?"staged":"online"):"offline";
const out=path.resolve("results/endurance-review/factory-square/freight-orders/west-transfer",transport);
const hash=b=>createHash("sha256").update(b).digest("hex");
const receipt={map_sha256:hash(await readFile(app)),workcell_sha256:hash(await readFile(bundle)),
  machines_sha256:hash(await readFile("submission/factory-rollers.js")),transport,views:{}};
// A served run names the site path it opened (for example /loadwise-rover/ on GitHub Pages), never a local path.
if(target)receipt.served_path=url.pathname;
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
      const identity=await evaluate("fetch(location.href).then(r=>r.text()).then(text=>new DOMParser().parseFromString(text,'text/html').documentElement.dataset.offlineSha256)");
      assert.equal(identity,receipt.map_sha256,"Signed application reconstructed by the served map");
      const response=await evaluate("fetch('factory-freight.js').then(r=>r.arrayBuffer()).then(b=>crypto.subtle.digest('SHA-256',b)).then(h=>Array.from(new Uint8Array(h),v=>v.toString(16).padStart(2,'0')).join(''))");
      assert.equal(response,receipt.workcell_sha256);
      const machines=await evaluate("fetch('factory-rollers.js').then(r=>r.arrayBuffer()).then(b=>crypto.subtle.digest('SHA-256',b)).then(h=>Array.from(new Uint8Array(h),v=>v.toString(16).padStart(2,'0')).join(''))");
      assert.equal(machines,receipt.machines_sha256);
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
    async function advanceTo(condition){
      for(let batch=0;batch<80;batch++){
        const found=await evaluate(`(()=>{for(let i=0;i<12;i++){const s=factoryWorkcells.inspection().freight_orders;
          if(${condition})return true;shippingRackMap.step(1);factoryWorkcells.advance(1);}return false;})()`);
        if(found)return;
      }
      throw Error("Did not reach "+condition+"; ended in "+(await inspect()).phase+" / "+await evaluate("document.querySelector('[data-notice]').textContent"));
    }
    async function photograph(file){
      await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
      await writeFile(path.join(out,file),img);return hash(img);
    }
    await click("[data-fill]");
    assert.deepEqual(await evaluate("[...document.querySelectorAll('[data-bays] select')].map(x=>x.value)"),["F-N1-L1-B5","F-N1-L1-B3","F-N1-L1-B1"]);
    assert.equal(await evaluate("document.querySelector('[data-bay=P3] option[value=F-N1-L1-B4]')===null && document.querySelector('[data-oversize]').textContent.includes('Conveyor sprockets')"),true);
    assert.equal(await set("P3","F-N1-L1-B5"),"F-N1-L1-B5");
    assert.equal(await set("P2","F-N1-L1-B3"),"F-N1-L1-B3");
    assert.equal(await set("P1","F-N1-L1-B1"),"F-N1-L1-B1");
    assert.equal(await evaluate("document.querySelector('[data-bay=P2] option[value=F-N1-L1-B5]').disabled"),true);
    await evaluate("const hold=document.querySelector('[data-hold]');hold.value='F-N1-L1-B1';hold.dispatchEvent(new Event('change',{bubbles:true}))");
    await click("[data-go]");
    let state=await inspect();assert.equal(state.phase,"retrieving",await evaluate("document.querySelector('[data-notice]').textContent"));
    assert.ok(await evaluate("shippingRackMap.rack.cancel(shippingRackMap.rack.snapshot().active.id).ok"));
    await evaluate("factoryWorkcells.advance(.5)");
    assert.equal((await inspect()).phase,"held");
    await click("[data-go]");assert.equal((await inspect()).phase,"retrieving");
    await advanceTo("s.phase==='to_west' && s.feeder.station_m>10");
    state=await inspect();
    assert.deepEqual(state.plan.map(p=>p.mass_kg),[24.3,25.1,23]);
    assert.ok(Math.abs(state.plan.reduce((sum,p)=>sum+p.mass_kg,0)-72.4)<1e-8);
    assert.equal(state.feeder.carrying_id,"F-N1-L1-B5");
    const poses=[state.feeder];await evaluate("factoryWorkcells.advance(2)");
    poses.push((await inspect()).feeder);
    assert.ok(poses[1].station_m>poses[0].station_m);
    assert.ok(Math.hypot(poses[1].x_m-poses[0].x_m,poses[1].y_m-poses[0].y_m)>.4);
    await click("[data-floor]");
    const pin='button.freightCargoPin[data-cargo="F-N1-L1-B5"]';
    await until(()=>evaluate(`!document.querySelector('${pin}')?.hidden`),"tracked parcel on factory map");
    assert.match(await evaluate("document.querySelector('.freightTrace').innerText"),/F-N1-L1-B5[\s\S]*PT1[\s\S]*\d+ s/);
    const mapPhoto=await photograph(name+"-map.jpg");
    await click('button[data-mode="plan"]');
    await until(()=>evaluate("!document.querySelector('#diagram').hidden"),"2D warehouse plan");
    await click(pin);
    assert.equal((await inspect()).selected_unit_id,"F-N1-L1-B5");
    assert.ok(await evaluate("factoryWorkcellDesk.open"));
    await advanceTo("s.west.active_slot_id==='P2' && s.west.phase==='index_deck' && s.west.phase_elapsed_s>1");
    assert.equal((await inspect()).west.secured_count,1);
    await evaluate("document.querySelector('.rail-cut').scrollIntoView({block:'center',behavior:'instant'})");
    const cutPhoto=await photograph(name+"-west.jpg");
    await advanceTo("s.phase==='restraint_hold'");
    const held=await inspect(),sameOrder=held.order;
    assert.equal(held.feeder.carrying_id,null);
    assert.equal(held.active_unit_id,"F-N1-L1-B1");
    assert.equal(held.custody.find(c=>c.unit_id===held.active_unit_id).owner,"F freight pallet");
    await click("[data-start-line]");
    await evaluate("for(let i=0;i<30;i++)factoryWorkcells.advance(1)");
    const other=await evaluate("factoryWorkcells.inspection().conveyor");
    state=await inspect();assert.equal(other.completed,1);assert.ok(other.receiver);
    assert.equal(state.phase,"restraint_hold");assert.equal(state.order,sameOrder);
    assert.equal(state.feeder.station_m,held.feeder.station_m);
    await evaluate("document.querySelector('[data-interlock]').scrollIntoView({block:'center',behavior:'instant'})");
    const heldPhoto=await photograph(name+"-hold.jpg");
    await click("[data-confirm-restraint]");
    await advanceTo("s.phase==='ready'");
    state=await inspect();assert.equal(state.phase,"ready");assert.equal(state.west.secured_count,3);
    assert.equal(state.order,sameOrder);
    assert.equal(state.rack_pallets_collected,3);
    assert.equal(new Set(state.west.pallets.map(p=>p.unit_id)).size,3);
    assert.equal(await evaluate("shippingRackMap.rack.snapshot().slots.filter(s=>['F-N1-L1-B5','F-N1-L1-B3','F-N1-L1-B1'].includes(s.id)).every(s=>!s.cargo_id && !s.reserved_by)"),true);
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
    assert.equal(state.road_reservation,"parked");assert.equal(state.feeder.carrying_id,null);
    assert.equal(await evaluate("document.querySelector('[data-bay=P1] option[value=F-N1-L1-B1]')===null"),true);
    assert.equal(await evaluate("factoryWorkcellDesk.scrollWidth<=factoryWorkcellDesk.clientWidth+1"),true);
    receipt.views[name]={width,height,touch_emulation:mobile,photos:{map:mapPhoto,west:cutPhoto,held:heldPhoto},
      loaded_feeder_poses:poses,held_unit:held.active_unit_id,held_order:sameOrder,production_b_receiver:other.receiver,order:state.delivered};
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS three addressed cartons, finite PT1 travel, map selection, independent B delivery, same-order restart and RT1 return on desktop and touch layout");
