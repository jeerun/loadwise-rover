// Exercise operator actions on the shipped fleet edition. Pin each route to the native reply.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const sectionsOnly=process.argv.includes("--sections-only");
const [python,chrome,pageURL,output]=process.argv.slice(2).filter(arg=>arg!=="--sections-only");
const checked=python==="--check"||python==="--check-public";
const remote=python==="--check-public"||Boolean(pageURL?.startsWith("https://"));
const page=resolve("submission/Fleet-Dispatch.html");
const target=pageURL||pathToFileURL(page).href;
const raw=resolve("results/endurance-v2/square-dispatch");
const root=resolve("results/endurance-review/factory-square");
const out=output?resolve(output):sectionsOnly?resolve("build/fleet-section-check"):join(root,remote?"online/fleet-operations":"fleet-operations");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const json=async file=>JSON.parse(await readFile(file));
const cases=(await json(join(raw,"report.json"))).cases;
const departments=(await json("sim/factory_square.json")).departments;
const racks=(await json("sim/shipping_f.json")).fixtures.filter(f=>f.kind==="rack");
const measuredLiftHeight=(await json("results/endurance-v2/floor-lift/report.json")).runs.nominal.terminal_tray_top_m;
const proof={schema:"loadwise-fleet-operations-browser/1",page_sha256:sha(await readFile(!remote&&pageURL?fileURLToPath(pageURL):page)),
  route_run_id:(await json(join(raw,"native.json"))).run_id,wire_sha256:sha(await readFile(join(raw,"wire.json.gz"))),
  source:remote?target:"submission/Fleet-Dispatch.html",views:{},images:{}};
const idList=["carrier","carrier-2","forklift","forklift-2","scout"];
const close=(a,b)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<1e-6,`${a} differs from ${b}`);
function routes(jobs){
  for(const j of jobs){
    const row=cases.find(r=>r.seq===j.seq);
    assert.ok(row);assert.equal(j.run_id,proof.route_run_id);
    assert.equal(j.mode,"RECORDED_QNX");assert.equal(j.from,row.origin_station);assert.equal(j.to,row.destination);
    assert.equal(j.decision,row.decision);assert.equal(j.manifest.vehicle_kind,row.vehicle);
  }
}
function estimates(s){
  assert.deepEqual(s.vehicles.map(v=>v.id).sort(),idList);
  const moving=s.vehicles.filter(v=>v.state==="Moving"),waiting=s.vehicles.filter(v=>v.state==="Waiting"&&v.end_s===null);
  assert.ok(moving.length>=2&&waiting.length>0);
  for(const v of s.vehicles){
    if(v.end_s!==null){
      close(v.eta_remaining_s,v.end_s-s.time_s);
      assert.match(s.labels[v.id],new RegExp("ETA "+Math.ceil(v.eta_remaining_s)+" s"));
    }else if(v.state==="Waiting"){
      assert.equal(v.eta_remaining_s,null);assert.ok(v.wait_for);
      assert.ok(s.labels[v.id].includes("Waiting for"));assert.doesNotMatch(s.labels[v.id],/ETA [0-9]/);
    }
  }
  routes(s.history);assert.equal(s.history.length,5);
}
function verify(v){
  estimates(v.dispatch);
  assert.equal(v.paused_time,v.dispatch.time_s);assert.equal(v.travel_after_pause_frozen,true);
  assert.equal(v.projection_preserved,true);assert.equal(v.fits,true);
  assert.equal(v.trusted,true);assert.equal(v.duplicate_arrivals,false);
  assert.equal(v.follow_up.vehicle,v.arrival.vehicle);assert.equal(v.follow_up.from,v.arrival.to);
  assert.equal(v.follow_up.to,v.arrival.from);assert.ok(v.follow_up.order>v.arrival.order);
  routes([v.follow_up]);
  const initial=v.dispatch.vehicles.find(a=>a.id===v.arrival.vehicle);
  close(initial.end_s,v.arrival.arrived_at);
  assert.deepEqual(v.concurrent_lifts.map(a=>a.id).sort(),["forklift","forklift-2"]);
  for(const unit of v.concurrent_lifts){
    const h=unit.handling;
    assert.equal(h.mass_kg,33);assert.ok(h.progress>0&&h.progress<1);
    assert.ok(h.start_s<v.lift_clock&&h.end_s>v.lift_clock&&h.height_m>0&&h.target_height_m>0);
  }
  assert.deepEqual(v.placed.map(j=>j.vehicle).sort(),["forklift","forklift-2"]);
  for(const j of v.placed){
    assert.ok(j.loaded_at<j.arrived_at&&j.arrived_at<=j.placement_started_at&&j.placement_started_at<j.placed_at);
    const received=v.station_inventory.find(c=>c.station===j.to&&c.order===j.order);
    assert.equal(received?.mass_kg,33);
  }
  assert.equal(v.forks_unloaded,true);
  assert.equal(v.first_screen_actions,true);
  assert.equal(v.coverage_link_in_view,true);
  assert.equal(v.menu_escape,true);
  assert.equal(v.selected_map_status,true);
  assert.equal(v.next_from_map,true);
  assert.equal(v.place_from_map,true);
  verifyZoom(v.section_zoom);
  verifyStock(v.stock_pick);
}
function verifyZoom(zoom){
  assert.ok(zoom.orders_preserved&&zoom.selection_preserved&&zoom.section_survived_projection_change);
  for(const mode of ["orbit","plan"]){
    const shot=zoom[mode];
    assert.ok(shot.factory_width_px>0);
    close(shot.restored_width_px,shot.factory_width_px);
    for(const id of ["A","E"]){
      const room=shot[id];
      assert.deepEqual(room.anchor_xy_m,departments.find(d=>d.id===id).anchor_xy_m);
      assert.ok(room.extent_width_px>shot.factory_width_px*1.4,mode+" "+id+" did not zoom in");
      for(const [i,pixel] of room.center_px.entries()){
        assert.ok(Math.abs(pixel/room.map_px[i]-.5)<.15,mode+" "+id+" is off centre");
      }
    }
  }
}
function verifyStock(stock){
  const positions=new Set(),ids=new Set();
  for(const item of stock.cartons){
    const rack=racks.find(r=>r.id===item.rack_id);assert.ok(rack,item.rack_id);
    assert.ok([1,2,3].includes(item.level)&&item.bay>=1&&item.bay<=5);
    const width=.68,depth=.79,height=.49+((item.bay-1)%2)*.10;
    const shelfBeam=[.24,1.41,2.61][item.level-1];
    // These are the shelved cartons in the original Shipping F optics, in factory metres.
    const center=[rack.center_xy_m[0]+(item.bay-3)*.81,rack.center_xy_m[1]-.14,shelfBeam+.101+height/2];
    center.forEach((expected,i)=>close(item.center_xyz_m[i],expected));
    [width,depth,height].forEach((expected,i)=>close(item.size_m[i],expected));
    close(item.bottom_m,shelfBeam+.101);
    ids.add(item.id);positions.add([item.rack,item.level,item.bay].join("/"));
  }
  assert.equal(ids.size,30);assert.equal(positions.size,30);assert.equal(stock.cartons.length,30);
  const mesh=stock.cartons.find(i=>i.id===stock.mesh_id),plan=stock.cartons.find(i=>i.id===stock.plan_id);
  const keyboard=stock.cartons.find(i=>i.id===stock.keyboard_id);
  assert.ok(mesh&&plan&&keyboard);assert.notEqual(plan.id,keyboard.id);
  assert.notEqual(plan.center_xyz_m[2],keyboard.center_xyz_m[2]);
  assert.ok(stock.no_native_action&&stock.duplicate_prevented);
  assert.ok(stock.detail_zoom_ratio>2,"Inspect carton must magnify its actual map geometry");
  assert.equal(stock.request.carton_id,keyboard.id);assert.equal(stock.request.route_seq,null);
  assert.equal(stock.request.order,null);assert.equal(stock.request.status,"Queued");
  assert.equal(stock.request.pickup_confirmed,false);
  assert.ok(keyboard.bottom_m>measuredLiftHeight);assert.equal(keyboard.above_reference,true);
  assert.ok(stock.cartons.every(i=>i.native_pickup===false));
  assert.match(stock.scope,/0[.]95/);
  assert.match(stock.scope,/native pickup unavailable/i);
  routes([stock.approach]);
  assert.equal(stock.approach.to,"shipping");assert.equal(stock.approach.manifest.cargo_id,"travel");
  const attached=stock.approach.manifest.stock_pick;assert.equal(attached.carton_id,keyboard.id);
  assert.equal(attached.request_id,stock.request.id);assert.equal(attached.scope,"approach only");
}
async function verifyFile(r){
  for(const k of ["schema","page_sha256","route_run_id","wire_sha256"])assert.equal(r[k],proof[k]);
  if(remote){assert.match(r.source,/^https:\/\/.+\/submission\/Fleet-Dispatch\.html$/);assert.equal(r.application_html_sha256,proof.page_sha256);assert.match(r.served_page_sha256,/^[a-f0-9]{64}$/);}
  for(const [name,width] of [["desktop",1440],["phone",390]]){assert.equal(r.views[name].width,width);verify(r.views[name]);}
  assert.deepEqual(r.narrow,{width:320,buttons_in_view:true,map_action_in_view:true,
    section_control_in_view:true,section_reset_in_view:true,overflow:false});
  for(const file of ["dispatch-desktop.jpg","lifting-desktop.jpg","arrived-phone.jpg","section-a-desktop.jpg","section-e-phone.jpg","carton-f-desktop.jpg"]){
    const b=await readFile(join(out,file));assert.equal(b.readUInt16BE(),0xffd8);assert.equal(sha(b),r.images[file]);
  }
}
if(checked){await verifyFile(await json(join(out,"browser.json")));console.log("PASS fleet route decisions, countdowns, arrivals, follow-up orders and paired lifts");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT] or --check / --check-public");await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({evaluate,cdp,exceptions,info})=>{
  proof.browser=info.product;
  for(const [label,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    await cdp("Page.navigate",{url:target});
    await until(()=>evaluate("window.squareFleetInspection?.().active"),"default fleet map");
    if(remote){
      // Sign the main document this visitor actually opened. A second request can hit a different edge cache.
      const {frameTree:{frame}}=await cdp("Page.getResourceTree");
      const {content,base64Encoded}=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
      const identity=await publicSquareIdentity(Buffer.from(content,base64Encoded?"base64":"utf8"));
      assert.equal(identity.application_html_sha256,proof.page_sha256,"Public navigation must serve the current fleet edition");
      if(!mobile)Object.assign(proof,identity);
    }
    await evaluate("window.opsInputs=[];document.addEventListener('click',e=>{if(e.isTrusted){let t=e.target.closest('button');if(t)opsInputs.push(t.id||t.dataset.nextOrder||t.dataset.placeOrder||'button');}},true)");
    const snap=()=>evaluate("({...squareFleetInspection(),labels:Object.fromEntries([...document.querySelectorAll('#fleetRoster [data-fleet-vehicle]')].map(e=>[e.dataset.fleetVehicle,e.querySelector('[data-fleet-eta]').textContent]))})");
    async function pressAt(xy){
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
    }
    async function tap(selector){
      const xy=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});if(!el||el.disabled||el.hidden)return null;el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});const b=el.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;return el.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
      assert.ok(xy,"Covered or disabled control "+selector);
      await pressAt(xy);
    }
    async function shot(file,selector,block="start"){
      await evaluate(`document.querySelector(${JSON.stringify(selector)}).scrollIntoView({block:${JSON.stringify(block)},behavior:'instant'})`);
      const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90,fromSurface:true})).data,"base64");
      await writeFile(join(out,file),bytes);proof.images[file]=sha(bytes);
    }
    const view={width,height};
    view.coverage_link_in_view=await evaluate(`(()=>{
      const a=document.getElementById('qnxCoverageLink'),r=a?.getBoundingClientRect();
      return a?.getAttribute('href')==='QNX-Coverage.html'&&r.width>0&&r.top>=0&&r.bottom<=innerHeight;
    })()`);
    view.first_screen_actions=await evaluate(`['fleetShift','fleetTwinLift'].every(id=>{
      const e=document.getElementById(id),r=e.getBoundingClientRect();
      return !!e.closest('#fleetLaunch')&&r.top>=0&&r.bottom<=innerHeight&&r.height>=44;
    })`);
    await tap("#viewTools summary");
    assert.equal(await evaluate("document.getElementById('viewTools').open"),true);
    for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    view.menu_escape=await evaluate("!document.getElementById('viewTools').open&&document.activeElement===document.querySelector('#viewTools summary')");
    await tap("#fleetShift");
    await until(async()=>{const s=await snap();return s.vehicles.filter(v=>v.state==="Moving").length>=2&&s.history.length===5;},"five independent route orders");
    await tap("#fleetPause");view.dispatch=await snap();assert.ok(view.dispatch.paused);estimates(view.dispatch);
    const selectedVehicle=view.dispatch.vehicles.find(v=>v.id===view.dispatch.selected);
    const etaLabel="ETA "+Math.ceil(selectedVehicle.eta_remaining_s)+" s";
    view.selected_map_status=await evaluate(`(()=>{const el=document.getElementById('fleetMapFocus'),ring=document.getElementById('fleetSelectionRing');
      return el?.dataset.vehicle===${JSON.stringify(selectedVehicle.id)}&&el.offsetHeight>0&&
        document.getElementById('fleetMapStatus').textContent.includes(${JSON.stringify(etaLabel)})&&ring?.offsetWidth>0;})()`);
    if(!mobile)await shot("dispatch-desktop.jpg",".fleetMast");
    const camera=()=>evaluate(`(()=>{
      const floor=squareInspection(),fleet=squareFleetInspection(),map=document.getElementById('map');
      const x=floor.world_corners.map(c=>c.screen[0]);
      return {mode:floor.mode,department:floor.department||'',section:fleet.section||'',
        anchor_xy_m:fleet.section_anchor_xy_m,selector:document.getElementById('fleetSection').value,
        center_px:floor.centers[floor.department],map_px:[map.clientWidth,map.clientHeight],
        extent_width_px:Math.max(...x)-Math.min(...x)};
    })()`);
    async function selectValue(field,value){
      const index=await evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(field)});e.focus();
        return [...e.options].findIndex(o=>o.value===${JSON.stringify(value)});})()`);
      assert.ok(index>=0,"Missing option "+field+" "+value);
      const key=async(name,number)=>{for(const type of ["keyDown","keyUp"])
        await cdp("Input.dispatchKeyEvent",{type,key:name,code:name,windowsVirtualKeyCode:number});};
      await key("Home",36);
      for(let n=0;n<index;n++)await key("ArrowDown",40);
      assert.equal(await evaluate(`document.getElementById(${JSON.stringify(field)}).value`),value);
    }
    const selectSection=async id=>{
      await selectValue("fleetSection",id);
      const state=await camera();
      assert.deepEqual([state.section,state.selector,state.department],[id,id,id]);
      return state;
    };
    view.section_zoom={};
    for(const mode of ["orbit","plan"]){
      await tap('[data-mode="'+mode+'"]');
      const full=await camera();assert.equal(full.mode,mode);assert.equal(full.department,"");
      const sample={factory_width_px:full.extent_width_px};
      for(const id of ["A","E"]){
        const {extent_width_px,anchor_xy_m,center_px,map_px}=await selectSection(id);
        sample[id]={extent_width_px,anchor_xy_m,center_px,map_px};
        if(mode==="orbit"&&id===(mobile?"E":"A"))
          await shot(mobile?"section-e-phone.jpg":"section-a-desktop.jpg",".fleetTools");
      }
      const other=mode==="orbit"?"plan":"orbit";
      await tap('[data-mode="'+other+'"]');const switched=await camera();
      assert.deepEqual([switched.mode,switched.department,switched.selector],[other,"E","E"]);
      await tap('[data-mode="'+mode+'"]');
      await tap("#whole");const restored=await camera();
      assert.deepEqual([restored.mode,restored.department,restored.selector,restored.section],[mode,"","",""]);
      sample.restored_width_px=restored.extent_width_px;view.section_zoom[mode]=sample;
      const fleet=await snap();assert.equal(fleet.time_s,view.dispatch.time_s);
      assert.deepEqual(fleet.vehicles,view.dispatch.vehicles);assert.deepEqual(fleet.history,view.dispatch.history);
      assert.equal(fleet.selected,view.dispatch.selected);assert.equal(fleet.destination,view.dispatch.destination);
    }
    Object.assign(view.section_zoom,{orders_preserved:true,selection_preserved:true,section_survived_projection_change:true});
    if(sectionsOnly){verifyZoom(view.section_zoom);proof.views[label]={width,height,section_zoom:view.section_zoom};continue;}
    await tap('[data-mode="plan"]');const plan=await snap();
    assert.equal(plan.mode,"plan");assert.deepEqual(plan.vehicles,view.dispatch.vehicles);
    view.paused_time=plan.time_s;view.travel_after_pause_frozen=true;view.projection_preserved=true;
    await tap("#fleetPause");
    await until(()=>evaluate("!!document.querySelector('[data-next-order]')"),"first arrival and its next order",120000);
    const event=(await snap()).arrivals[0];view.arrival=event;
    if(mobile)await shot("arrived-phone.jpg",".fleetTools");
    assert.equal(event.vehicle,(await snap()).selected);await tap("#fleetEditMapOrder");
    let q=await snap();assert.equal(q.selected,event.vehicle);assert.equal(q.history.length,5);
    view.next_from_map=await evaluate("document.activeElement===document.getElementById('fleetDestination')");
    assert.equal(q.destination,event.from);
    await tap("#fleetAssign");
    q=await snap();assert.equal(q.history.length,6);view.follow_up=q.history.at(-1);
    view.duplicate_arrivals=new Set(q.arrivals.map(a=>a.order)).size!==q.arrivals.length;
    await tap("#fleetReset");await tap('[data-mode="orbit"]');
    await tap("#fleetTwinLift");
    await until(async()=>{const s=await snap();return s.vehicles.filter(a=>a.handling?.progress>.12&&a.handling.progress<.85).length===2;},"overlapping fork motions");
    await tap("#fleetPause");q=await snap();view.lift_clock=q.time_s;
    view.concurrent_lifts=q.vehicles.filter(a=>a.handling?.progress>0&&a.handling.progress<1);
    if(!mobile)await shot("lifting-desktop.jpg",".workspace");
    await tap("#fleetPause");
    // Speed changes advance simulation time while preserving the station and arrival order.
    await evaluate("document.getElementById('fleetRate').focus()");
    for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});
    for(let i=0;i<2;i++){
      await until(()=>evaluate("!!document.querySelector('[data-place-order]:not(:disabled)')"),"free receiver at next station");
      const order=await evaluate("Number(document.querySelector('[data-place-order]:not(:disabled)').dataset.placeOrder)");
      const arrived=(await snap()).history.find(j=>j.order===order).vehicle;
      await tap('[data-fleet-actor="'+arrived+'"]');await tap("#fleetEditMapOrder");
      await until(async()=>{const s=await snap();return s.history.find(j=>j.order===order)?.placed_at!==undefined;},"load on receiver");
    }
    const done=await snap();view.placed=done.history.filter(j=>j.placed_at!==undefined);
    view.station_inventory=done.station_inventory;
    view.forks_unloaded=done.vehicles.filter(a=>a.kind==="forklift").every(a=>a.cargo_aboard===null&&a.state==="Placed");
    view.place_from_map=view.placed.length===2;
    await tap("#fleetReset");await tap('[data-mode="orbit"]');await selectSection("F");
    await tap("#fleetStockZoom");
    const stock=()=>evaluate("squareFleetInspection().stock");
    const stockStart=await stock(),historyBefore=(await snap()).history;
    async function mapPick(item,source){
      const xy=await evaluate(`(()=>{const map=document.getElementById('map');map.scrollIntoView({block:'center',behavior:'instant'});
        const item=squareFleetInspection().stock.items.find(i=>i.id===${JSON.stringify(item.id)}),
          r=map.getBoundingClientRect(),[u,v]=item.screen_xy,x=r.left+u,y=r.top+v;
        return document.elementFromPoint(x,y)?.matches('canvas')?{x,y}:null;
      })()`);
      assert.ok(xy,"Carton is not under the pointer "+item.id);await pressAt(xy);
      const state=await stock();assert.equal(state.source,source);assert.equal(state.selected,item.id);
      return state;
    }
    const cartons=stockStart.items.map(({screen_xy,...geometry})=>geometry);
    const loc=(rack,level,bay)=>cartons.find(i=>i.rack===rack&&i.level===level&&i.bay===bay);
    const mesh=loc("N1",3,3);await mapPick(mesh,"mesh");
    const rackWidth=(await camera()).extent_width_px;
    await tap("#fleetStockDetail");const detailWidth=(await camera()).extent_width_px;
    if(!mobile)await shot("carton-f-desktop.jpg","#fleetRackStock","end");
    await tap("#fleetStockZoom");
    await tap('[data-mode="plan"]');await selectValue("fleetStockTier","1");
    const floor=loc("N1",1,4);await mapPick(floor,"plan");
    const high=loc("N2",3,2);
    await selectValue("fleetStockRack",high.rack_id);await selectValue("fleetStockTier","3");
    await selectValue("fleetStockItem",high.id);
    const byKeyboard=await stock();
    assert.equal(byKeyboard.source,"list");assert.equal(byKeyboard.selected,high.id);
    const scope=await evaluate("document.getElementById('fleetStockReach')?.innerText||''");
    assert.equal(byKeyboard.eligible,true);
    await tap("#fleetStockPick");
    const reserved=await stock(),request=reserved.requests.at(-1);
    assert.equal(reserved.requests.length,stockStart.requests.length+1);
    assert.deepEqual((await snap()).history,historyBefore);
    assert.deepEqual(reserved.items.map(({screen_xy,...geometry})=>geometry),cartons);
    await tap("#fleetStockApproach");
    assert.deepEqual((await snap()).history,historyBefore);
    await tap("#fleetAssign");const approach=await until(async()=>{
      const s=await snap();return s.history.length===historyBefore.length+1?s.history.at(-1):null;
    },"separate Shipping F vehicle approach");
    assert.equal((await stock()).requests.at(-1).pickup_confirmed,false);
    const stockPick={cartons,mesh_id:mesh.id,plan_id:floor.id,keyboard_id:high.id,
      request,scope,approach,detail_zoom_ratio:detailWidth/rackWidth,duplicate_prevented:!reserved.eligible,no_native_action:true};
    verifyStock(stockPick);view.stock_pick=stockPick;
    view.trusted=await evaluate("['fleetShift','fleetTwinLift','fleetAssign','fleetPause'].every(id=>opsInputs.includes(id))");
    view.fits=await evaluate("document.documentElement.scrollWidth<=innerWidth+1");
    proof.views[label]=view;verify(view);
  }
  await cdp("Page.navigate",{url:"about:blank"});
  await cdp("Emulation.setDeviceMetricsOverride",{width:320,height:700,deviceScaleFactor:1,mobile:true});
  await cdp("Page.navigate",{url:target});
  await until(()=>evaluate("window.squareFleetInspection?.().active"),"narrow opening map");
  proof.narrow=await evaluate(`(()=>{
    const fits=r=>r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight&&r.height>=44;
    const hit=id=>{const e=document.getElementById(id),r=e.getBoundingClientRect();
      return fits(r)&&e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));};
    const buttons_in_view=['fleetShift','fleetTwinLift'].every(id=>fits(document.getElementById(id).getBoundingClientRect()));
    const section_control_in_view=hit('fleetSection'),section_reset_in_view=hit('whole');
    const c=document.getElementById('fleetEditMapOrder');c.scrollIntoView({block:'nearest',behavior:'instant'});
    const r=c.getBoundingClientRect();
    return {width:innerWidth,buttons_in_view,section_control_in_view,section_reset_in_view,
      map_action_in_view:fits(r)&&c.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)),overflow:document.documentElement.scrollWidth>innerWidth+1};
  })()`);
  assert.deepEqual(exceptions,[]);
});
if(sectionsOnly){
  assert.ok(proof.narrow.section_control_in_view&&proof.narrow.section_reset_in_view&&!proof.narrow.overflow);
  await writeFile(join(out,"section-zoom.json"),JSON.stringify({...proof,schema:"loadwise-fleet-section-check/1"},null,2)+"\n");
  console.log("PASS section A and E focus in both projections with active orders",proof.page_sha256);
}else{
  await verifyFile(proof);await writeFile(join(out,"browser.json"),JSON.stringify(proof,null,2)+"\n");
  console.log("PASS section zoom, five ETAs, occupied bay, arrival, next job, two concurrent lifts and explicit placement",proof.page_sha256);
}
