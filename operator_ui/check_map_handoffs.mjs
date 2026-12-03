// Replay the operator's path from two independent arrivals to their individual handoffs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, mkdtemp, readFile, rmdir, unlink, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {dirname, join, resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const app = "submission/Fleet-Orders.html";
const [python, chrome, target = app, directory] = process.argv.slice(2);
const capturePending = target === "--capture-pending";
if (capturePending && !directory) throw Error("Pass a fresh output directory after --capture-pending.");
const entry = capturePending ? app : target;
const out = capturePending ? null : directory;
const dir = "results/endurance-review/factory-square/usability/handoffs";
const routes = JSON.parse(await readFile("results/endurance-v2/square-dispatch/report.json"));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const appHash = sha(await readFile(app));
const receipt = {schema:"loadwise-map-handoffs/1", application_sha256:appHash, views:{}, photos:{}};
const photos = new Map();
let pendingDownload;

function verify(result) {
  assert.equal(result.schema, receipt.schema);
  assert.equal(result.application_sha256, appHash);
  assert.deepEqual(Object.keys(result.views).sort(), ["desktop","phone"]);
  for (const [name, v] of Object.entries(result.views)) {
    assert.equal(v.touch, name === "phone");
    assert.deepEqual(v.viewport, v.touch ? [390,844] : [1440,900]);
    assert.equal(v.horizontal_overflow, 0);
    assert.equal(v.reused, true, "There must be one handoff list, reusing its original controls");
    assert.deepEqual(v.issued.map(o=>[o.order,o.vehicle,o.to]), [[1,"forklift","shipping"],[2,"forklift-2","packing"]]);
    for (const o of [...v.issued, v.held.order]) {
      const grant = routes.cases.find(r=>r.seq===o.seq);
      assert.deepEqual([o.mode,o.run_id,o.from,o.to,o.decision], ["RECORDED_QNX",routes.run_id,grant.origin_station,grant.destination,"ADMIT"]);
      assert.equal(grant.vehicle, "forklift");
    }
    assert.deepEqual(v.issued.map(o=>o.placed_at), [null,null]);
    assert.ok(v.issued[1].requested_at < v.issued[1].arrived_at && v.issued[1].arrived_at < v.issued[0].arrived_at);
    assert.deepEqual(v.first_arrival.map(b=>b.order), [2]);
    assert.deepEqual(v.announced.sort((a,b)=>a.order-b.order).map(b=>[b.order,b.vehicle,b.phase,b.disabled,b.receiving]),
      [[1,"forklift","ready",false,"Shipping F"],[2,"forklift-2","ready",false,"Packing D"]]);
    for (const b of v.announced) assert.ok(b.label.includes(b.receiving) && b.label.includes("Order "+b.order));
    assert.match(v.collapsed_count,/2/);
    assert.equal(v.collapsed_visible,true);
    assert.match(v.accessible_summary,/2 ready/i);
    assert.equal(v.live_when_collapsed,true);
    assert.equal(v.context, v.touch ? "map" : "camera");
    const ids = v.touch ? [1,2] : [2,1];
    assert.deepEqual(v.placements.map(p=>p.order.order), ids);
    for (const [i,p] of v.placements.entries()) {
      assert.equal(p.disabled_during_placement,true);
      assert.ok(p.order.placed_at > p.order.placement_started_at && p.order.placement_started_at >= p.order.arrived_at);
      assert.deepEqual(p.remaining,i===0?[ids[1]]:[]);
      assert.deepEqual(p.started.sort(),ids.slice(0,i+1).sort());
      assert.deepEqual(p.inventory.sort(),ids.slice(0,i+1).sort());
    }
    assert.equal(v.queue_hidden_after, true);
    assert.equal(v.input.length,2);
    assert.deepEqual(v.input.map(i=>[i.order,i.context,i.trusted]),ids.map(order=>[order,v.context,true]));
    if (!v.touch) assert.equal(v.focus_after_keyboard, "motionSource");
    assert.deepEqual([v.held.order.order,v.held.order.vehicle,v.held.order.to,v.held.phase,v.held.disabled,
      v.held.order.placed_at,v.held.order.placement_started_at], [5,"forklift-2","shipping","occupied",true,null,null]);
    assert.equal(v.held.inventory_order,1,"The existing pallet owns this receiver");
    assert.match(v.held.label,/receiver occupied/i);
    assert.match(v.held.summary,/1 blocked/i);
    assert.deepEqual(v.clearance.map(o=>[o.order,o.vehicle,o.from,o.to,o.decision]),
      [[3,"forklift-2","packing","storage","ADMIT"],[4,"forklift","shipping","packing","ADMIT"]]);
    assert.ok(v.clearance.every(o=>o.arrived_at!=null && o.placed_at===null));
    assert.equal(v.reset, true);
  }
}

if (python === "--check") {
  const saved = JSON.parse(await readFile(join(dir,"browser.json")));
  verify(saved);
  assert.deepEqual(Object.keys(saved.photos).sort(), ["desktop-camera.jpg","phone-map.jpg"]);
  for (const [file, digest] of Object.entries(saved.photos)) assert.equal(sha(await readFile(join(dir,file))), digest);
  console.log("PASS saved map handoffs, independent orders, occupied receiver and viewport captures.");
  process.exit(0);
}
if (!python || !chrome) throw Error("usage: node operator_ui/check_map_handoffs.mjs PYTHON CHROME [page or URL] [capture directory]");
const url = /^(https?|file):/.test(entry) ? new URL(entry) : pathToFileURL(resolve(entry));
if (url.protocol === "file:") {
  assert.equal(sha(await readFile(fileURLToPath(url))),appHash,"Local test entry differs from the canonical map");
} else {
  assert.notEqual(resolve(out || "."),resolve(dir),"Only the exact canonical local page can sign the saved browser receipt");
  const response = await fetch(url,{cache:"no-store"});
  assert.ok(response.ok,"Hosted map unavailable");
  assert.ok((await response.text()).includes('data-offline-sha256="'+appHash+'"'),"Hosted loader does not identify the current application");
}
const queue = "#fleetMapHandoffs";
const list = "#deliveryHandoffs";
const monitor = "#motionMonitor";
await withBrowser(python, chrome, async ({cdp,evaluate,info,exceptions}) => {
  receipt.browser = info.product;
  const js = (fn,...args) => evaluate("(" + fn + ")(" + args.map(v=>JSON.stringify(v)).join(",") + ")");
  const visible = sel => js(s=>Boolean(document.querySelector(s)?.checkVisibility()),sel);
  const ready = () => js(() => [...document.querySelectorAll("#deliveryHandoffs li")].map(li=>{
    const b=li.querySelector("button");
    return {order:Number(b.dataset.handoffOrder), vehicle:b.dataset.handoffVehicle, phase:li.dataset.phase,
      label:b.getAttribute("aria-label"), receiving:li.querySelector("strong").textContent, disabled:b.disabled};
  }));
  const count = n => until(async()=>{const rows=await ready();return rows.length===n && rows.every(b=>b.phase==="ready") && rows;},n+" ready for manual placement");
  const past = () => js(() => squareFleetInspection().history.map(o=>({order:o.order,vehicle:o.vehicle,
    from:o.from,to:o.to,decision:o.decision,mode:o.mode,seq:o.seq,run_id:o.run_id,requested_at:o.requested_at,
    arrived_at:o.arrived_at??null,placement_started_at:o.placement_started_at??null,placed_at:o.placed_at??null})));
  async function press(sel, touch, keyboard=false) {
    const point = await until(()=>js(s=>{
      const e=document.querySelector(s);
      if(!e || e.disabled || e.closest("[inert]") || !e.checkVisibility())return false;
      e.scrollIntoView({block:"nearest",inline:"nearest",behavior:"instant"});
      const rect=e.getBoundingClientRect(), x=rect.left+rect.width/2, y=rect.top+rect.height/2;
      return e.contains(document.elementFromPoint(x,y)) && {x,y};
    },sel),"reachable control "+sel,8000);
    if(keyboard) {
      await js(()=>document.querySelector("#motionMonitor > summary").focus({preventScroll:true}));
      for (let i=0;i<6 && !await js(s=>document.activeElement===document.querySelector(s),sel);i++) {
        for(const type of ["rawKeyDown","keyUp"]) await cdp("Input.dispatchKeyEvent",{type,key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
      }
      assert.ok(await js(s=>document.activeElement===document.querySelector(s),sel));
      const enter={key:"Enter",code:"Enter",windowsVirtualKeyCode:13};
      await cdp("Input.dispatchKeyEvent",{type:"keyDown",text:"\r",...enter});
      await cdp("Input.dispatchKeyEvent",{type:"keyUp",...enter});
    } else if (touch) {
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    } else {
      for(const type of ["mousePressed","mouseReleased"]) await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
    }
  }
  async function choose(id,value) {
    await js((id,v)=>{
      const e=document.getElementById(id);
      if(![...e.options].some(o=>o.value===v&&!o.disabled))throw Error("Missing option "+v);
      e.value=v; e.dispatchEvent(new Event("change",{bubbles:true}));
    },id,value);
  }
  for(const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]) {
    const v=receipt.views[name]={viewport:[width,height],touch,placements:[]};
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Page.navigate",{url:url.href});
    await until(()=>evaluate("!!window.squareFleetInspection && !deliverySend.disabled && !!document.getElementById('fleetMapHandoffs') && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"factory desk and handoff controls");
    await js(()=>{
      window.testOriginalHandoffs=document.getElementById("deliveryHandoffs");
      window.testOriginalStatus=document.getElementById("deliveryHandoffStatus");
      window.testHandoffInputs=[];
      document.addEventListener("click",e=>{
        const b=e.target.closest("#fleetMapHandoffs button[data-handoff-order]");
        if (b) window.testHandoffInputs.push({order:+b.dataset.handoffOrder,trusted:e.isTrusted,context:document.getElementById("fleetCameras").dataset.view});
      },true);
    });
    assert.equal(await visible(queue),false);
    await press("#deliverySend",touch);
    await choose("deliveryTo","packing");
    await press("#deliverySend",touch);
    await choose("fleetRate","4");
    await press("#mapSizeToggle",touch);
    v.first_arrival=await count(1);
    v.announced=await count(2);
    v.issued=await past();
    console.log(name+" both forklifts at their receivers");
    await until(()=>visible(queue+" "+list+" button"),"place buttons inside the expanded map");
    if(!touch) {
      await press("#fleetCameraBrowse",false);
      await until(()=>js(()=>document.getElementById("fleetCameras").dataset.view==="camera" &&
        !!document.querySelector("#fleetCameraMonitor #fleetMapHandoffs #deliveryHandoffs")),"open queue in camera");
    }
    v.context=await js(()=>document.getElementById("fleetCameras").dataset.view);
    v.reused=await js(()=>document.querySelector("#fleetMapHandoffs #deliveryHandoffs")===window.testOriginalHandoffs &&
      document.querySelectorAll("#deliveryHandoffs").length===1 && !window.testOriginalHandoffs.closest("[inert]"));
    await press(monitor+" > summary",touch);
    await until(()=>visible(monitor+" .motionHandoffCount"),"attention count on collapsed monitor");
    v.collapsed_count=await js(()=>document.querySelector("#motionMonitor .motionHandoffCount").textContent);
    v.collapsed_visible=await visible(monitor+" .motionHandoffCount");
    v.accessible_summary=await js(()=>document.querySelector("#motionMonitor > summary").getAttribute("aria-label"));
    v.live_when_collapsed=await js(()=>{
      const s=document.getElementById("deliveryHandoffStatus");
      return s===window.testOriginalStatus && s.parentElement.id==="drawing" &&
        s.getAttribute("role")==="status" && s.getAttribute("aria-live")==="polite" &&
        !s.closest("[hidden], [inert], details:not([open]), [aria-hidden=true]") && s.checkVisibility({visibilityProperty:true});
    });
    await press(monitor+" > summary",touch);
    if(!await visible(queue+" button[data-handoff-order]")) await press(queue+" > summary",touch);
    const sel=id=>queue+" button[data-handoff-order='"+id+"']";
    if(out) {
      const bytes = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91})).data,"base64");
      const file=touch?"phone-map.jpg":"desktop-camera.jpg";
      photos.set(file,bytes); receipt.photos[file]=sha(bytes);
    }
    v.horizontal_overflow=await js(()=>Math.max(0,document.documentElement.scrollWidth-innerWidth));
    for(const id of (touch?[1,2]:[2,1])) {
      await js(sel=>{
        const button=document.querySelector(sel);
        window.testSawDisabled=false;
        const observer=new MutationObserver(()=>{
          if(button.disabled) { window.testSawDisabled=true; observer.disconnect(); }
        });
        observer.observe(button,{attributes:true,attributeFilter:["disabled"]});
      },sel(id));
      await press(sel(id),touch,!touch);
      const p = {disabled_during_placement:await until(()=>evaluate("window.testSawDisabled"),"disable placing order",8000)
        .catch(async error=>{throw Error(error.message+" "+JSON.stringify({rows:await ready(),orders:await past(),input:await evaluate("window.testHandoffInputs")}));})};
      p.order=await until(async()=>{const o=(await past()).find(o=>o.order===id);return o?.placed_at!=null && o;},"placement complete");
      await until(async()=>!(await ready()).some(b=>b.order===id),"placed row retires");
      p.remaining=(await ready()).map(b=>b.order);
      p.started=(await past()).filter(o=>o.placement_started_at!=null).map(o=>o.order);
      p.inventory=await js(()=>squareFleetInspection().station_inventory.map(i=>i.order));
      v.placements.push(p);
      console.log(name+" placed order "+id);
    }
    v.queue_hidden_after=!await visible(queue);
    if(!touch) v.focus_after_keyboard=await js(()=>document.activeElement.checkVisibility() &&
      !document.activeElement.closest("[hidden],[inert]") && document.activeElement.id);
    v.input=await js(()=>window.testHandoffInputs);
    await press(touch?"#mapSizeToggle":"#fleetCameraRestore",touch);
    assert.ok(await js(()=>document.getElementById("deliveryDesk").contains(window.testOriginalStatus)));
    // Clear both parked actors without collecting either pallet. The next
    // delivery can then reach the occupied receiving surface at Shipping F.
    if(!await visible("#fleetAssign")) await press("#deliveryAdvanced > summary",touch);
    v.clearance=[];
    for (const [order,vehicle,to] of [[3,"forklift-2","storage"],[4,"forklift","packing"]]) {
      await choose("fleetVehicle",vehicle);
      await choose("fleetCargo","travel");
      await choose("fleetDestination",to);
      await press("#fleetAssign",touch);
      v.clearance.push(await until(async()=> (await past()).find(o=>o.order===order && o.arrived_at!=null),"empty arrival at "+to));
    }
    await choose("fleetVehicle","forklift-2");
    await choose("fleetCargo","loaded-pallet");
    await choose("fleetDestination","shipping");
    await press("#fleetAssign",touch);
    await press("#mapSizeToggle",touch);
    const held=await until(async()=>{const b=(await ready()).find(i=>i.order===5 && i.phase==="occupied");return b?.disabled && b;},"occupied receiver guard");
    const o=(await past()).find(o=>o.order===5);
    v.held={order:o,phase:held.phase,disabled:held.disabled,label:held.label,
      summary:await js(()=>document.querySelector("#fleetMapHandoffs > summary").textContent),inventory_order:
      await js(()=>squareFleetInspection().station_inventory.find(i=>i.station==="shipping").order)};
    assert.ok(await visible(sel(5)),"The occupied receiver reason must stay visible inside the control surface");
    await press("#mapSizeToggle",touch);
    if (capturePending && !touch) {
      const stockBefore = await js(()=>squareFleetInspection().station_inventory);
      assert.ok(stockBefore.some(item=>item.order===2 && item.station==="packing"));
      await choose("fleetVehicle","forklift");
      await choose("fleetCargo","loaded-pallet");
      await choose("fleetDestination","storage");
      await press("#fleetAssign",false);
      await press("#mapSizeToggle",false);
      const rows = await until(async()=>{
        const pending = await ready();
        return pending.some(b=>b.order===6 && b.phase==="ready" && !b.disabled) && pending;
      },"second forklift ready at Storage A while Shipping F is occupied");
      assert.ok(rows.some(b=>b.order===5 && b.phase==="occupied" && b.disabled));
      const summary = await js(()=>document.querySelector("#fleetMapHandoffs > summary").textContent);
      const stock = await js(()=>squareFleetInspection().station_inventory);
      const observedOrders = await past();
      assert.ok(observedOrders[5].requested_at >= observedOrders[4].arrived_at);
      assert.equal(stock.length,1);
      assert.equal(stock[0].order,1);
      await press("#mapSizeToggle",false);
      if (!await visible("#saveShiftLog")) await press("#deliveryAdvanced > summary",false);
      const downloads = await mkdtemp(join(tmpdir(),"loadwise-pending-handoffs-"));
      const filename = "loadwise-shift-log.json";
      const downloadPath = join(downloads, filename);
      try {
        await cdp("Browser.setDownloadBehavior",{behavior:"allow", downloadPath:downloads});
        await press("#saveShiftLog",false);
        const bytes = await until(async()=>{
          try { return await readFile(downloadPath); }
          catch (error) { if (error.code==="ENOENT") return false; throw error; }
        },"Save shift log download");
        const log=JSON.parse(bytes);
        assert.equal(log.schema,"loadwise-shift-log/1");
        assert.deepEqual(log.station_inventory,stock);
        assert.deepEqual(log.orders.map(o=>o.phase),["placed","placed","arrived","arrived","arrived","arrived"]);
        for (const [index,row] of log.orders.entries()) {
          const observed=observedOrders[index];
          assert.deepEqual([row.order,row.vehicle,row.from,row.to,row.timeline.arrived_s,row.timeline.placed_s,
            row.qnx.sequence,row.qnx.run_id,row.qnx.decision],
            [observed.order,observed.vehicle,observed.from,observed.to,observed.arrived_at,
             observed.placed_at,observed.seq,observed.run_id,observed.decision]);
        }
        pendingDownload={bytes,proof:{schema:"loadwise-pending-handoffs/1",application_sha256:appHash,
          browser:info.product,viewport:v.viewport,scope:"Browser simulation at 4x with archived native QNX route admissions.",
          filename,shift_log_sha256:sha(bytes),held_before_dispatch:v.held,inventory_before_dispatch:stockBefore,
          handoffs_at_capture:rows,queue_summary:summary,observed_orders:observedOrders,inventory_at_capture:stock}};
      } finally {
        await cdp("Browser.setDownloadBehavior",{behavior:"default"});
        await unlink(downloadPath).catch(error=>{ if (error.code !== "ENOENT") throw error; });
        await rmdir(downloads);
      }
    }
    if(!await visible("#fleetReset")) await press("#deliveryAdvanced > summary",touch);
    await press("#fleetReset",touch);
    await until(()=>js(()=>squareFleetInspection().history.length===0 && document.getElementById("fleetMapHandoffs").hidden),"clear attention on shift reset");
    v.reset=true;
    console.log("PASS "+name+" trusted map handoffs, two arrivals, occupied receiver, reset");
  }
  assert.deepEqual(exceptions,[]);
});
verify(receipt);
if (capturePending) {
  assert.ok(pendingDownload);
  assert.equal(sha(await readFile(fileURLToPath(url))),appHash,"Map changed while collecting its shift log");
  await mkdir(dirname(resolve(directory)),{recursive:true});
  await mkdir(directory);
  await writeFile(join(directory,"shift-log.json"),pendingDownload.bytes);
  await writeFile(join(directory,"receipt.json"),JSON.stringify(pendingDownload.proof,null,2)+"\n");
  console.log("Saved original pending-handoff download and independent queue observations to "+directory);
}
if(out) {
  if (url.protocol === "file:") assert.equal(sha(await readFile(fileURLToPath(url))),appHash,"Tested map changed during capture");
  await mkdir(out,{recursive:true});
  for(const [file,bytes] of photos) await writeFile(join(out,file),bytes);
  await writeFile(join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
}
console.log("PASS handoff queue and independent placement outcomes.");
