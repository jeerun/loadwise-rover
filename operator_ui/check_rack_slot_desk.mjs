// Drive the Shipping F rack desk through real browser input, then independently read its shift export.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rmdir,unlink,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {dirname,join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";
import {publishedReleases} from "./published_release.mjs";

const [python,chrome,entry,override] = process.argv.slice(2);
const check = ["--check","--check-public"].includes(python);
const remote = python==="--check-public" || /^https:\/\//.test(entry||"");
const app = resolve("submission/Fleet-Orders.html");
const url = entry || pathToFileURL(app).href;
// --check-public [OUT] checks the receipt in OUT, or every registered online receipt of this check.
let out = resolve((python==="--check-public" ? chrome : override) || join("results/endurance-review/factory-square/rack-slot-orders",remote?"online":"offline"));
const json = async file => JSON.parse(await readFile(file,"utf8"));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const pageHash = sha(await readFile(app));
// A stored online receipt describes the published release it observed: check it against that release's
// record. The pages in this checkout are covered by the offline and loopback-staged receipts.
const published = python==="--check-public" ? await publishedReleases() : null;
let release = null, appHash = pageHash;
const routeReport = await json("results/endurance-v2/square-dispatch/report.json");
const graphFile="results/endurance-v2/shipping-loaded-turn/loaded-turn.png", graph=await readFile(graphFile);
const catalogFile="sim/shipping_f_cartons.json", catalog=await json(catalogFile);
const catalogSha=sha(await readFile(catalogFile));
const cartons=new Map(catalog.cartons.map(c=>[c.cargo_id,c]));
assert.equal(catalog.schema,"loadwise-shipping-f-cartons/1");
assert.equal(new Set(catalog.cartons.map(c=>c.net_mass_kg)).size,30);
assert.equal(catalog.pallet_mass_kg,4);
const A = "F-N1-L1-B1", B = "F-N2-L3-B5", C = "F-N2-L3-B4";
const S1 = "F-STAND-1", S2 = "F-STAND-2";
const matrix = slot => json(join("results/endurance-v2/shipping-pallet-matrix",slot,"trial.json"));
const upperRegistration = (await matrix(B)).registration;
const handlingPlan=await json("results/endurance-v2/shipping-pallet-matrix/plan.json");
const moves = [[A,S1],[B,S2],[S1,B],[S2,A]];
const sizes = {desktop:[1440,900],phone:[390,844]};
const selector = (type,value) => `[data-rack-${type}="${value}"]`;
const expectedSlots = [];
for (const rack of [1,2]) for (const level of [1,2,3]) for (const bay of [1,2,3,4,5])
  expectedSlots.push(`F-N${rack}-L${level}-B${bay}`);

function inventory(state) {
  return Object.fromEntries([...state.slots,...state.stands].map(x=>[x.id,x.cargo_id]));
}
function checkLoad(row,id) {
  assert.equal(row.cargo_id,id);
  const c=cartons.get(id);
  if(id===null){
    assert.deepEqual([row.contents,row.net_mass_kg,row.pallet_mass_kg,row.gross_mass_kg],[null,null,null,null]);
  }else{
    assert.deepEqual([row.contents,row.net_mass_kg,row.pallet_mass_kg],[c.contents,c.net_mass_kg,catalog.pallet_mass_kg]);
    assert.ok(Math.abs(row.gross_mass_kg-(c.net_mass_kg+catalog.pallet_mass_kg))<1e-8);
  }
}
function visibleKg(text){
  const matches=[...text.matchAll(/(\d+(?:\.\d+)?)\s*kg\b/gi)];
  assert.equal(matches.length,1,"One readable mass with units: "+text);
  return Number(matches[0][1]);
}
function checkVisibleMass(display,id){
  const c=cartons.get(id);
  assert.ok(display.carton.includes(id));
  assert.equal(display.contents,c.contents);
  assert.equal(visibleKg(display.net),c.net_mass_kg);
  assert.equal(visibleKg(display.tare),catalog.pallet_mass_kg);
  assert.ok(Math.abs(visibleKg(display.gross)-c.net_mass_kg-catalog.pallet_mass_kg)<1e-8);
}
function checkMassPair(label,id){
  const c=cartons.get(id), values=[...label.matchAll(/(\d+(?:\.\d+)?)\s*kg\b/gi)].map(match=>Number(match[1]));
  assert.ok(values.includes(c.net_mass_kg) && values.some(kg=>Math.abs(kg-c.net_mass_kg-catalog.pallet_mass_kg)<1e-8),
    "Carton and loaded-pallet masses: "+label);
}

async function verify(proof) {
  assert.equal(proof.schema,"loadwise-rack-slot-browser/2");
  assert.equal(proof.page_sha256,appHash);
  assert.equal(proof.cargo_manifest_sha256,catalogSha);
  assert.deepEqual(proof.exceptions,[]);
  if(remote) {
    assert.equal(proof.served.offline,appHash);
    assert.equal(proof.served.manifest_fleet,appHash);
    assert.equal(proof.served.wrapper.application_html_sha256,proof.served.manifest_file);
    if(release){
      assert.equal(proof.source,release.base+"submission/Fleet-Orders.html","Online receipt of another address than the map of release "+release.id);
      assert.equal(proof.served.manifest_file,release.manifestFile("submission/Fleet-Orders.html"));
    }
  }
  for (const [name,[width,height]] of Object.entries(sizes)) {
    const v=proof.views[name];
    assert.deepEqual(v.viewport,[width,height]);
    assert.equal(v.clock_rate,"4");
    assert.equal(v.overflow,0);
    assert.deepEqual(Object.keys(v.initial).sort(),[...expectedSlots,S1,S2].sort());
    assert.equal(v.initial[S1],null);assert.equal(v.initial[S2],null);
    assert.equal(new Set(expectedSlots.map(id=>v.initial[id])).size,30);
    assert.ok(expectedSlots.every(id=>v.initial[id]));
    // The loads are checked location by location, so there is one location record for every slot and station.
    assert.deepEqual(v.initial_locations.map(loc=>loc.id).sort(),Object.keys(v.initial).sort(),"A location record for every slot");
    for(const loc of v.initial_locations)checkLoad(loc,v.initial[loc.id]);
    for(const [id,readout] of Object.entries(v.initial_labels)){
      assert.equal(visibleKg(readout.text),cartons.get(id).net_mass_kg);
      assert.ok(readout.accessible.includes(id) && readout.accessible.includes("kg"));
    }
    assert.deepEqual(Object.keys(v.initial_labels).sort(),[...expectedSlots].sort());
    assert.deepEqual(v.aimed_slots.sort(),[...expectedSlots].sort());
    assert.ok(v.busy.disabled && /reserved|handling|working/i.test(v.busy.message) && v.busy.count===1);
    assert.ok(v.occupied.disabled && /occupied/i.test(v.occupied.message) && v.occupied.count===2);
    assert.deepEqual(v.in_transit,{id:v.completed[0].id,source:null,destination:null,
      reserved:[v.completed[0].id,v.completed[0].id],cargo:v.initial[A]});
    checkLoad(v.held_load,A);
    checkVisibleMass(v.carry_display,A);
    assert.match(v.scope,/12\s*kg.*4\s*kg.*16\s*kg/i);
    for(const [i,id] of [A,B,A,B,B,A].entries())checkVisibleMass(v.weights[i],id);
    assert.equal(visibleKg(v.reslotted[A]),cartons.get(B).net_mass_kg);
    assert.equal(visibleKg(v.reslotted[B]),cartons.get(A).net_mass_kg);
    checkMassPair(v.stand_labels[0],A);checkMassPair(v.stand_labels[1],B);
    assert.equal(v.upper_height,upperRegistration.board_top_m.toFixed(3)+" m");
    if(name==="desktop")assert.equal(v.keyboard_cell,B);
    const logBytes=await readFile(join(out,name+"-shift.json"));
    assert.equal(sha(logBytes),v.export_sha256);
    const log=JSON.parse(logBytes), rack=log.rack_workcell;
    assert.deepEqual(rack.jobs,v.completed);
    const expected={...v.initial};
    for(const [i,[from,to]] of moves.entries()){
      const j=v.completed[i];
      assert.deepEqual([j.from,j.to,j.status,j.operation,j.vehicle_id,j.cargo_id],
        [from,to,"completed",i<2?"pick":"putaway","F-RT",expected[from]]);
      assert.ok(j.requested_s<=j.started_s && j.started_s<j.picked_s && j.picked_s<j.completed_s);
      assert.ok(expected[from] && expected[to]===null && j.scope==="browser workcell");
      checkLoad(j,expected[from]);assert.equal(j.mass_kg,j.gross_mass_kg);
      checkMassPair(v.job_labels[j.id],expected[from]);
      const cap=Math.min(handlingPlan.mast_slew_mps,catalog.handling_policy.loaded_raise_power_w/((handlingPlan.fork_mass_kg+j.gross_mass_kg)*handlingPlan.gravity_mps2));
      assert.ok(Math.abs(j.loaded_raise_mps-cap)<1e-8);
      expected[to]=expected[from];expected[from]=null;
      assert.deepEqual(v.after[i],expected);
    }
    assert.equal(rack.jobs.length,4);assert.equal(new Set(rack.jobs.map(j=>j.id)).size,4);
    assert.deepEqual(inventory(rack),expected);
    for(const loc of [...rack.slots,...rack.stands])checkLoad(loc,expected[loc.id]);
    assert.ok([...rack.slots,...rack.stands].every(x=>x.reserved_by===null));
    assert.deepEqual(log.orders.map(o=>[o.vehicle,o.to,o.manifest.cargo_id]),[["forklift","shipping","loaded-pallet"]]);
    const order=log.orders[0], grant=routeReport.cases.find(row=>row.seq===order.qnx.sequence);
    assert.deepEqual([order.qnx.run_id,order.qnx.decision,order.qnx.mode,order.from,order.to],
      [routeReport.run_id,grant.decision,"RECORDED_QNX",grant.origin_station,grant.destination]);
    assert.equal(v.overlap.order,order.order);
    assert.ok(v.overlap.eta_s>0 && v.overlap.active_job===v.completed[0].id);
    assert.ok(v.overlap.time_s>=order.timeline.loaded_s && v.overlap.time_s<order.timeline.arrived_s);
    assert.equal(v.pin_entry,true);
    assert.equal(v.focus_on_close,"deliveryRackMap");
    assert.deepEqual(v.map_entry,{cell:name==="desktop"?"F-N1-L3-B3":"F-N1-L1-B4",method:name==="desktop"?"mesh":"plan"});
    assert.equal(v.address_entry,B);
    // The cargo finder is later than the November archive (release.archive); every later receipt records it.
    if(!release?.archive || v.box_locator){
      const found=v.box_locator;
      assert.deepEqual([found.query,found.first_match,found.marked,found.section,found.lens,found.returned],
        [A,B,B,"F","carton",B]);
      assert.equal(found.pin_label,"Open "+B);
      assert.equal(found.screen_visible,true);
      assert.ok(found.entry_visible && found.focused_search,"Find cargo must open directly from the first screen");
      assert.deepEqual(found.jobs_after,found.jobs_before,"Locating cargo must not dispatch a reach truck");
      assert.equal(sha(await readFile(join(out,name+"-located-box.jpg"))),v.images.located);
    }
    assert.deepEqual(v.graph,{label:"Can the truck tip?",href:"../"+graphFile,
      dimensions:[graph.readUInt32BE(16),graph.readUInt32BE(20)],opened:true,sha256:sha(graph)});
    for (const action of ["deliveryRackMap","rackSlotSend","rackSlotClose","saveShiftLog"]) {
      assert.ok(v.interactions.some(e=>e.id===action && e.trusted && ["touchstart","pointerdown","keydown"].includes(e.type)),name+" action "+action);
    }
    assert.ok(v.interactions.some(e=>e.cell===B&&e.trusted),name+" high rack cell selected");
    for (const shot of ["selection","complete"]) {
      const bytes=await readFile(join(out,name+"-"+shot+".jpg"));
      assert.equal(sha(bytes),v.images[shot]);
    }
  }
}

if(check) {
  // Every registered online receipt of this check, each against its own release, or only the one given.
  const receipts=!published?[{receipt:join(out,"browser.json")}]
    :chrome?[{receipt:join(out,"browser.json"),release:published.releaseOf(join(out,"browser.json"))}]
    :published.observations("check_rack_slot_desk.mjs");
  for(const observation of receipts){
    out=dirname(observation.receipt);
    if(observation.release){
      release=observation.release;appHash=release.application("submission/Fleet-Orders.html");
      await release.drift("submission/Fleet-Orders.html");
    }
    await verify(await json(observation.receipt));
    console.log("PASS recorded Shipping F rack actions, re-slot, export and independent route"+(release?" (release "+release.id+")":""));
  }
} else {
  assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT] | --check | --check-public [OUT]");
  if(remote)(await publishedReleases()).guardOutput(join(out,"browser.json"));
  await mkdir(out,{recursive:true});
  const proof={schema:"loadwise-rack-slot-browser/2",page_sha256:pageHash,cargo_manifest_sha256:catalogSha,source:remote?url:"submission/Fleet-Orders.html",views:{}};
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    proof.browser=info.product;
    const fleet=()=>evaluate("squareFleetInspection()");
    const rack=()=>evaluate("squareFleetInspection().rack_workcell");
    const status=()=>evaluate(`({disabled:document.getElementById('rackSlotSend').disabled,
      message:document.getElementById('rackSlotFeedback').textContent.trim(),count:squareFleetInspection().rack_workcell.jobs.length})`);
    for(const [name,[width,height]] of Object.entries(sizes)){
      const mobile=name==="phone", v=proof.views[name]={viewport:[width,height],images:{},after:[],weights:[],initial_labels:{},reslotted:{},stand_labels:[]};
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
      await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
      await cdp("Page.navigate",{url:"about:blank"});
      await until(()=>evaluate("location.href==='about:blank'"),"new shift");
      await cdp("Page.navigate",{url});
      await until(()=>evaluate("!!window.squareFleetInspection?.()?.rack_workcell && !!document.getElementById('deliveryRackMap')"),"rack desk entry",45000);
      if(remote && !proof.served){
        proof.served=await evaluate(`(async()=>{
          const response=await fetch(location.href,{cache:'reload',credentials:'omit'});
          if(!response.ok)throw Error('Map unavailable');
          const bytes=await response.arrayBuffer(),wrapper=await (${publicSquareIdentity.toString()})(bytes);
          const html=new TextDecoder().decode(bytes).slice(0,1500);
          const m=await fetch(new URL('../manifest.json',location.href),{cache:'reload',credentials:'omit'}).then(r=>r.json());
          return {wrapper,offline:html.match(/data-offline-sha256="([0-9a-f]{64})"/)?.[1]||wrapper.application_html_sha256,
            manifest_file:m.files['submission/Fleet-Orders.html'].sha256,manifest_fleet:m.fleet_orders_application_sha256};
        })()`);
      }
      await evaluate(`window.rackInputs=[];for(const type of ['touchstart','pointerdown','keydown'])document.addEventListener(type,e=>{
        if(type==='keydown'&&e.key!=='Enter'&&e.key!=='Escape')return;
        const b=e.target.closest('button,[data-rack-cell],summary');if(!b)return;
        rackInputs.push({type,id:b.id,cell:b.dataset.rackCell||null,trusted:e.isTrusted});
      },{capture:true,passive:true})`);
      async function press(point){
        if(mobile){
          await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
          await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        }else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
      }
      async function tap(css){
        const point=await evaluate(`(async()=>{const b=document.querySelector(${JSON.stringify(css)});
          if(!b||b.disabled)return null;b.scrollIntoView({block:'center',behavior:'instant'});await new Promise(requestAnimationFrame);
          const r=b.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
          return b.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
        assert.ok(point,"Clickable "+css);
        await press(point);
      }
      async function shot(label){
        await evaluate(`(async()=>{const d=document.getElementById("rackSlotDesk");
          if(${JSON.stringify(label)}==="selection")d.scrollTop=0;
          else document.getElementById("rackSlotJobs").scrollIntoView({block:"end",behavior:"instant"});
          await new Promise(requestAnimationFrame);})()`);
        const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
        await writeFile(join(out,name+"-"+label+".jpg"),b);v.images[label]=sha(b);
      }
      async function choose(operation,cell,stand) {
        await tap(selector("operation",operation));
        await tap(selector("bank",cell.split("-")[1]));
        await tap(selector("cell",cell));
        await tap(selector("stand",stand));
      }
      async function key(key,code,num){
        const fields={key,code,windowsVirtualKeyCode:num};
        await cdp("Input.dispatchKeyEvent",key==="Enter"?{type:"keyDown",text:"\r",...fields}:{type:"rawKeyDown",...fields});
        await cdp("Input.dispatchKeyEvent",{type:"keyUp",...fields});
      }
      async function complete(n){
        const state=await until(async()=>{const r=await rack();return r.jobs[n-1]?.status==="completed"?r:null;},"rack job "+n+" placed",90000);
        v.after.push(inventory(state));
      }
      const massReadout=()=>evaluate(`Object.fromEntries(Object.entries({carton:"rackSlotCargo",contents:"rackSlotContents",net:"rackSlotNet",tare:"rackSlotTare",gross:"rackSlotGross"}).map(([k,id])=>[k,document.getElementById(id).innerText.trim()]))`);
      const faceLabels=()=>evaluate(`Object.fromEntries([...document.querySelectorAll('[data-rack-cell]')].map(b=>[b.dataset.rackCell,{text:b.querySelector('.rsCellMass').innerText,accessible:b.getAttribute('aria-label')}]))`);
      const standMass=id=>evaluate("document.querySelector("+JSON.stringify(selector("stand",id)+" .rsStandMass")+").innerText");
      const initial=await rack();
      v.initial=inventory(initial);
      v.initial_locations=[...initial.slots,...initial.stands].map(({id,cargo_id,contents,net_mass_kg,pallet_mass_kg,gross_mass_kg})=>
        ({id,cargo_id,contents,net_mass_kg,pallet_mass_kg,gross_mass_kg}));
      // Accelerate with the desk's visible clock, including the independent floor job.
      await tap("#deliveryAdvanced > summary");
      for(let n=0;n<110 && !await evaluate("document.activeElement.id==='fleetRate'");n++)
        await key("Tab","Tab",9);
      assert.equal(await evaluate("document.activeElement.id"),"fleetRate");
      await key("Home","Home",36);await key("ArrowDown","ArrowDown",40);
      v.clock_rate=await evaluate("document.getElementById('fleetRate').value");
      await tap("#deliveryAdvanced > summary");
      await tap("#deliverySend");
      await until(async()=>(await fleet()).history.length===1,"independent forklift dispatch");
      await tap("#deliveryRackMap");
      await choose("pick",A,S1);
      const visibleCells=()=>evaluate("[...document.querySelectorAll('[data-rack-cell]')].map(b=>b.dataset.rackCell)");
      v.aimed_slots=await visibleCells();
      Object.assign(v.initial_labels,await faceLabels());v.weights.push(await massReadout());
      await tap("#rackSlotSend");
      v.busy=await status();
      v.overlap=await until(async()=>{
        const s=await fleet(),driving=s.vehicles.find(t=>t.id===s.history[0]?.vehicle);
        return s.rack_workcell.active && driving?.state==="Moving" && driving.eta_remaining_s>0
          ? {order:s.history[0].order,eta_s:driving.eta_remaining_s,time_s:s.time_s,active_job:s.rack_workcell.active.id} : null;
      },"floor forklift moving while the reach truck is working",12000);
      v.in_transit=await until(async()=>{
        const s=await rack(),j=s.active;
        if(!j||j.picked_s==null)return null;
        const start=s.slots.find(x=>x.id===A),end=s.stands.find(x=>x.id===S1);
        v.held_load=s.held_load;
        return {id:j.id,source:start.cargo_id,destination:end.cargo_id,
          reserved:[start.reserved_by,end.reserved_by],cargo:j.cargo_id};
      },"carton aboard between two reserved locations",60000);
      v.carry_display=await massReadout();
      v.scope=await evaluate("document.getElementById('rackSlotScope').innerText");
      await complete(1);
      v.stand_labels.push(await standMass(S1));
      await choose("pick",B,S2);
      if(!mobile){
        await tap(selector("cell",C));await key("ArrowRight","ArrowRight",39);await key("Enter","Enter",13);
        v.keyboard_cell=await evaluate("document.activeElement.dataset.rackCell");
      }
      v.aimed_slots.push(...await visibleCells());
      Object.assign(v.initial_labels,await faceLabels());v.weights.push(await massReadout());
      v.upper_height=await evaluate("document.getElementById('rackSlotHeight').textContent");
      v.overflow=await evaluate("Math.max(0,document.documentElement.scrollWidth-innerWidth)");
      await shot("selection");
      await tap("#rackSlotSend");await complete(2);
      v.stand_labels.push(await standMass(S2));
      await choose("putaway",C,S1);
      v.occupied=await status();
      await choose("putaway",B,S1);
      v.weights.push(await massReadout());
      await tap("#rackSlotSend");await complete(3);
      await choose("putaway",A,S2);
      v.weights.push(await massReadout());
      await tap("#rackSlotSend");await complete(4);
      v.completed=(await rack()).jobs;
      v.job_labels=await evaluate(`Object.fromEntries([...document.querySelectorAll('[data-rack-job]')].map(row=>[row.dataset.rackJob,row.querySelector('.rsJobMass').innerText]))`);
      await shot("complete");
      for(const slot of [A,B]){
        await choose("pick",slot,S1);
        v.weights.push(await massReadout());v.reslotted[slot]=(await faceLabels())[slot].text;
      }
      await tap("#rackSlotStability > summary");
      const figure=await evaluate(`(async()=>{const details=document.getElementById("rackSlotStability"),a=details.querySelector("a[data-static-plot]"),
        image=new Image();if(!details.open)throw Error("Stability explanation is closed");image.src=a.href;await image.decode();
        let sha256=null;
        if(location.protocol==="https:"){
          const res=await fetch(a.href,{cache:"reload",credentials:"omit"});if(!res.ok)throw Error("Missing published stability plot");
          sha256=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await res.arrayBuffer())),b=>b.toString(16).padStart(2,"0")).join("");
        }
        return {label:details.querySelector("summary").innerText.trim(),href:a.getAttribute("href"),
          url:a.href,dimensions:[image.naturalWidth,image.naturalHeight],sha256};
      })()`);
      await tap("#rackSlotStability a[data-static-plot]");
      const plotTab=await until(async()=>(await cdp("Target.getTargets")).targetInfos.find(t=>t.type==="page" && t.url===figure.url),"registered wheel load plot");
      await cdp("Target.closeTarget",{targetId:plotTab.targetId});
      v.graph={label:figure.label,href:figure.href,dimensions:figure.dimensions,opened:true,sha256:remote?figure.sha256:sha(graph)};
      await tap("#rackSlotClose");v.focus_on_close=await evaluate("document.activeElement.id");
      await tap("#deliveryAdvanced > summary");
      const tmp=await mkdtemp(join(tmpdir(),"loadwise-rack-export-"));
      const file=join(tmp,"loadwise-shift-log.json");
      try{
        await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:tmp});
        await tap("#saveShiftLog");
        const bytes=await until(async()=>{try{return await readFile(file);}catch(e){if(e.code!=="ENOENT")throw e;return null;}},"real shift download",12000);
        v.export_sha256=sha(bytes);await writeFile(join(out,name+"-shift.json"),bytes);
      }finally{
        await cdp("Browser.setDownloadBehavior",{behavior:"default"});
        await unlink(file).catch(e=>{if(e.code!=="ENOENT")throw e;});await rmdir(tmp);
      }
      v.interactions=await evaluate("window.rackInputs");
      // Search the cargo ID after the actual exchange: its current bay differs from its original address.
      await evaluate("window.scrollTo({top:0,behavior:'instant'})");
      const found={query:A,jobs_before:(await rack()).jobs.map(job=>job.id)};
      found.entry_visible=await evaluate(`(()=>{const b=document.getElementById('deliveryFindBox'),r=b.getBoundingClientRect();
        return r.top>=0&&r.bottom<=innerHeight&&b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))})()`);
      await tap("#deliveryFindBox");
      found.focused_search=await evaluate("document.activeElement.id==='shelfCargoQuery'");
      await cdp("Input.insertText",{text:A});
      found.first_match=await evaluate("document.querySelector('#shelfCargoMatches button')?.dataset.cargoLocation");
      await tap('#shelfCargoMatches [data-cargo-location="'+B+'"]');
      const marked=await until(async()=>evaluate(`(()=>{const s=squareFleetInspection(),pin=document.getElementById('factoryShelfPin');
        if(pin.hidden||s.stock.lens!=='carton')return false;
        const r=pin.getBoundingClientRect();return {marked:s.stock.selected,section:s.section,lens:s.stock.lens,pin_label:pin.textContent,
        screen_visible:pin.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))};})()`),"surveyed box marker");
      Object.assign(found,marked);
      const locatedPhoto=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
      await writeFile(join(out,name+"-located-box.jpg"),locatedPhoto);v.images.located=sha(locatedPhoto);
      await tap("#factoryShelfPin");
      found.returned=await evaluate("document.querySelector('#shelfFrom strong').textContent");
      found.jobs_after=(await rack()).jobs.map(job=>job.id);
      v.box_locator=found;
      // Use the geometry's projected address to aim the pointer. The application performs the hit test.
      const floorUrl=new URL(url);floorUrl.searchParams.set("section","F");
      await cdp("Page.navigate",{url:floorUrl.href});
      await until(()=>evaluate("window.squareFleetInspection?.()?.active && !!document.getElementById('deliveryRackMap')"),"fresh Shipping F floor");
      await tap("#rackFloorPin");
      v.pin_entry=await evaluate("document.getElementById('rackSlotDesk').open");
      await tap("#rackSlotClose");
      await tap("#fleetStockZoom");
      if(mobile)await tap('[data-mode="plan"]');
      const cell=mobile?"F-N1-L1-B4":"F-N1-L3-B3";
      const point=await evaluate(`(async()=>{const map=document.getElementById('map');map.scrollIntoView({block:'center',behavior:'instant'});
        await new Promise(requestAnimationFrame);const r=map.getBoundingClientRect(), row=squareFleetInspection().stock.items.find(i=>i.id===${JSON.stringify(cell)});
        const x=r.left+row.screen_xy[0],y=r.top+row.screen_xy[1];return document.elementFromPoint(x,y)?.matches('canvas')?{x,y}:null})()`);
      assert.ok(point,"Rack visible on the factory floor");
      await press(point);
      const selectedCell=()=>evaluate(`document.querySelector('#rackSlotDesk[open] [data-rack-cell][aria-pressed="true"]')?.dataset.rackCell`);
      await until(async()=>await selectedCell()===cell,"carton click from factory floor",12000);
      v.map_entry={cell:await selectedCell(),method:(await fleet()).stock.source};
      const address=new URL(url);address.searchParams.set("rack",B);
      await cdp("Page.navigate",{url:address.href});
      await until(async()=>await selectedCell()===B,"deep-linked upper shelf",15000);
      v.address_entry=await selectedCell();
      console.log(name,"exchanged",v.initial[A],v.initial[B],"at",A,B);
    }
    proof.exceptions=exceptions;
  });
  await verify(proof);
  assert.equal(sha(await readFile(app)),pageHash,"Desk changed during inspection");
  await writeFile(join(out,"browser.json"),JSON.stringify(proof,null,2)+"\n");
  console.log("PASS rack selection and exported physical addresses on desktop and touch");
}
