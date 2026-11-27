// Run the rail control in Chromium and independently join its returned positions to the native reports.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {runInNewContext} from "node:vm";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, target] = process.argv.slice(2);
const portable=["--check","--check-public"].includes(python);
assert.ok(portable || python && chrome, "Usage: node operator_ui/check_factory_rail_control.mjs PYTHON CHROME [FLEET_ORDERS_URL] | --check | --check-public");
const script=await readFile("operator_ui/static/factory_rail_control.js","utf8");
const railSpec=JSON.parse(await readFile("sim/square_rail.json","utf8"));
const car=railSpec.car;
const assess=runInNewContext(script+"\nassessRailStowage",{window:{}});
const units=car.pallets.map((p,i)=>({id:"RT1-0"+(i+1),size_xy_m:p.size_xy_m,height_m:p.top_m-car.deck_top_m,mass_kg:p.design_loaded_kg}));
const planned=car.pallets.map((p,i)=>({...p,unit_id:units[i].id,loaded:true,secured:true}));
const check=(customUnits,customPlan)=>assess(car,customUnits,customPlan);
const normal=check(units,planned);
assert.ok(normal.ready);assert.equal(normal.gross_kg,880);assert.equal(normal.center_xy_m[0],0);
assert.ok(normal.bogie_n.every(f=>Math.abs(f-4316.4)<1e-6));
const one=check(units,planned.slice(0,1));
assert.equal(one.ready,false);assert.equal(one.gross_kg,640);assert.equal(one.center_xy_m[0],-1.34*120/640);
assert.ok(one.bogie_n[0]>one.bogie_n[1]);
const changed=(rows,i,changes)=>rows.map((row,j)=>i===j?{...row,...changes}:row);
for(const [unit,plan,pattern] of [
  [units,changed(planned,1,{unit_id:units[0].id}),/more than one position/],
  [units,changed(planned,1,{id:"P1"}),/assigned twice/],
  [changed(units,0,{size_xy_m:[1.50,0.80]}),planned,/captive footprint/],
  [changed(units,1,{height_m:0.70}),planned,/unit-load height/],
  [changed(units,1,{height_m:-0.30}),planned,/invalid dimensions/],
  [changed(units,1,{mass_kg:-100}),planned,/invalid dimensions/],
  [units,changed(planned,0,{offset_xy_m:[-2.1,0]}),/beyond the deck/],
  [units,changed(planned,1,{offset_xy_m:[-1,0]}),/overlaps/],
  [changed(units,2,{mass_kg:140}),planned,/design limit/],
  [changed(units,0,{mass_kg:105}),planned,/recorded 120 kg/],
]){
  const rejected=check(unit,plan);assert.equal(rejected.ready,false);
  assert.match(rejected.errors.join(" "),pattern);
}
assert.equal(check(units,changed(planned,2,{secured:false})).ready,false);
const reports=await Promise.all(["rail-transfer","rail-curve"].map(async folder =>
  JSON.parse(await readFile("results/endurance-v2/"+folder+"/report.json"))));
const localMap=resolve("submission/Fleet-Orders.html");
const app=target ?? pathToFileURL(localMap).href;
const hosted=python==="--check-public" || /^https:/.test(app);
const evidence=resolve("results/endurance-review/factory-square/rail-stowage",hosted?"online":"offline");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const receipt={scope:"Static stowage assumptions, browser shift manifest, separate recorded native QNX rail and parked-receiver lift trials.",
  map_sha256:sha(await readFile(localMap)), loader_sha256:sha(await readFile("submission/Freight-Loading.html")),views:{}};
const nativeDir="results/endurance-v2/freight-berth/native";
const nativeTrial=JSON.parse(await readFile(join(nativeDir,"trial.json")));
const trace=(await readFile(join(nativeDir,"trace.csv"),"utf8")).trim().split(/\r?\n/).map(row=>row.split(","));
const get=(row,name)=>row[trace[0].indexOf(name)];
const received=trace.find(row=>get(row,"action")==="RETRACT" && get(row,"train_contacts")==="7");
assert.ok(received && get(received,"lift_contacts")==="0");
async function verifyReceipt(actual) {
  assert.equal(actual.map_sha256,receipt.map_sha256);
  assert.equal(actual.loader_sha256,receipt.loader_sha256);
  for (const [name,size] of [["desktop",[1440,900]],["phone",[390,844]]]){
    const view=actual.views[name];
    assert.deepEqual(view.viewport,size);assert.equal(view.touch_emulated,name==="phone");
    assert.deepEqual(view.slots.map(p=>p.unit_id),["RT1-03","RT1-01","RT1-02"]);
    assert.ok(view.slots.every(p=>p.loaded && p.secured && p.berth==="west"));
    assert.equal(view.stowage.gross_kg,normal.gross_kg);assert.equal(view.stowage.ready,true);
    assert.ok(view.stowage.bogie_n.every((v,i)=>v===normal.bogie_n[i]));
    assert.equal(view.lift.identity,nativeTrial.run_id);
    assert.equal(view.lift.time,Number(get(received,"time_s")).toFixed(2)+" s");
    assert.equal(view.lift.contacts,"Runner contacts · lift 0/3   ·   receiver 3/3");
    for (const suffix of ["deck","received"]) {
      const file=name+"-"+suffix+".jpg";
      assert.equal(sha(await readFile(join(evidence,file))),view.screenshots[file]);
    }
  }
}
if(portable){
  await verifyReceipt(JSON.parse(await readFile(join(evidence,"browser.json"))));
  console.log("PASS rail deck and 3D receiver screenshots, source hashes, native contact sample and stowage calculations");
  process.exit(0);
}
await mkdir(evidence,{recursive:true});
function verifyRow(s, report, trip, time) {
  const source=report.cases[trip].frames;
  const expected=source.findLast(f=>f.time_s<=time);
  assert.equal(s.case_id,trip); assert.equal(s.run_id,report.run_id); assert.equal(s.seq,expected.seq);
  assert.deepEqual([s.time_s,s.x_m,s.y_m,s.yaw_rad,s.speed_m_s,s.command_m_s,s.release_permit],
    [expected.time_s,expected.x_m,expected.y_m??railSpec.track.center_y_m,expected.yaw_rad??0,
      expected.v_m_s,expected.command_m_s,expected.release_permit]);
}
await withBrowser(python,chrome,async({evaluate,cdp,exceptions,info})=>{
  receipt.browser=info.product;
  async function inspectLoader() {
    let frame;
    await until(async()=>{
      const {frameTree}=await cdp("Page.getFrameTree");
      frame=frameTree.childFrames?.find(child=>child.frame.url &&
        /\/Freight-Loading(?:\.html)?$/.test(new URL(child.frame.url).pathname))?.frame;
      return frame;
    },"load the West P1 evidence document inside the panel");
    const {executionContextId}=await cdp("Page.createIsolatedWorld",{frameId:frame.id,worldName:"rail-transfer-verification"});
    const lift=async expression=>(await cdp("Runtime.evaluate",{contextId:executionContextId,expression,returnByValue:true})).result.value;
    await until(()=>lift("document.getElementById('identity')?.textContent.includes('Guest ELF:')"),"native load-cell record");
    assert.equal(await lift("document.getElementById('mass').textContent"),"120 kg");
    await lift("document.getElementById('received').click()");
    assert.ok(await lift("document.getElementById('support').textContent.includes('receiver 3/3')"));
    return lift;
  }
  async function shutter(file) {
    const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92})).data,"base64");
    await writeFile(join(evidence,file),bytes);return sha(bytes);
  }
  for(const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"try{sessionStorage.setItem('loadwise.ident.seen','1')}catch{}"});
    await cdp("Page.navigate",{url:app});
    await until(()=>evaluate("!!window.factoryWorkcells?.inspection().rail?.stowage"),"shipping-floor stowage controls");
    if(hosted)assert.equal(await evaluate("fetch('../manifest.json').then(r=>r.json()).then(m=>m.fleet_orders_application_sha256)"),receipt.map_sha256);
    await evaluate("factoryControlButton.click();document.querySelector('.workcellNav [data-workcell=rail]').click()");
    await evaluate("rtUnit.value='RT1-03';rtUnit.dispatchEvent(new Event('change'));rtAction.click();rtAction.click();rtAction.click();rtAction.click();rtAction.click();rtAction.click()");
    const stowed=await evaluate("factoryWorkcells.inspection().rail");
    assert.deepEqual(stowed.slots.map(p=>p.unit_id),["RT1-03","RT1-01","RT1-02"]);
    assert.ok(stowed.stowage.ready);assert.equal(stowed.stowage.gross_kg,880);
    assert.deepEqual(await evaluate("squareRailInspection().mesh.loaded_positions"),["P1","P2","P3"]);
    await evaluate("rtReactions.closest('details').open=true;rtDeck.scrollIntoView({block:'start'})");
    const deck=await shutter(name+"-deck.jpg");
    await evaluate("rtLoader.open=true");
    const lift=await inspectLoader();
    await lift("document.getElementById('studio').click()");
    assert.ok(await lift("!document.getElementById('scene').hidden"));
    await evaluate("rtLoaderView.scrollIntoView({block:'center'})");
    await lift("document.getElementById('scene').scrollIntoView({block:'center'})");
    const liftPhoto=await shutter(name+"-received.jpg");
    const transfer=await lift("({identity:document.getElementById('identity').textContent.split('\\n')[0], time:document.getElementById('clock').textContent, contacts:document.getElementById('support').textContent})");
    receipt.views[name]={viewport:[width,height],touch_emulated:touch,slots:stowed.slots,stowage:stowed.stowage,
      lift:transfer,screenshots:{[name+"-deck.jpg"]:deck,[name+"-received.jpg"]:liftPhoto}};
  }
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await cdp("Page.navigate",{url:app});
  await until(()=>evaluate("!!window.factoryRailMap?.record"),"factory commissioning records");
  await evaluate(script);
  await evaluate('(()=>{'+
    'const root=document.createElement("section");root.style.cssText="position:fixed;inset:0 auto 0 0;width:312px;overflow:auto;z-index:99999;background:#151e24";root.id="gateRail";document.body.append(root);'+
    'window.gateRT=createFactoryRailControl({root,record:factoryRailMap.record,onChange:s=>window.lastRT=s});})()');
  const act=(key,value)=>evaluate("gateRT.act("+JSON.stringify(key)+","+JSON.stringify(value??null)+")");
  const click=id=>evaluate("document.querySelector('#gateRail #"+id+"').click()");
  const snap=()=>evaluate("gateRT.state()");
  const advance=s=>evaluate("gateRT.update("+s+");gateRT.state()");
  assert.equal(await act("dispatch"),false);
  assert.equal(await act("unload"),false);
  assert.deepEqual((await snap()).slots.map(p=>[p.id,p.loaded,p.secured,p.mass_kg]),
    [["P1",false,false,120],["P2",false,false,120],["P3",false,false,120]]);
  assert.equal(await evaluate("!!document.querySelector('#gateRail #rtLoader iframe')"),false);
  await click("rtP2");await click("rtAction");
  assert.equal((await snap()).slots[1].loaded,true);
  const placed=(await snap()).slots[1].unit_id;
  await click("rtP1");assert.equal(await act("consignment",placed),false);
  assert.equal(await act("load",placed),false);
  assert.equal(await act("consignment","RT1-03"),true);
  assert.equal(await act("load"),true);await click("rtRemove");
  assert.equal((await snap()).slots[0].loaded,false);
  await click("rtP2");
  assert.equal(await act("dispatch"),false); // A partially loaded deck has no native travel case.
  await click("rtAction");
  const destinations=["north","west","east","west"];
  const cases=["corner_north","corner_west","eastbound","westbound"];
  for(const [index,destination] of destinations.entries()){
    if(index===1)assert.equal(await act("destination","east"),false,"No direct north-to-east recording");
    for(const slot of (await snap()).slots){
      await act("slot",slot.id);
      if(!slot.loaded)assert.equal(await act("load"),true);
      if(!slot.secured)assert.equal(await act("secure"),true);
    }
    assert.equal(await act("destination",destination),true);
    await click("rtAction");
    const trip=cases[index], report=reports[index<2?1:0];
    verifyRow(await snap(),report,trip,0);
    const middle=index<2?21.4:8.4;
    const travel=await advance(middle);verifyRow(travel,report,trip,middle);
    assert.equal(travel.at_berth,null);assert.equal(travel.payload_kg,360);
    assert.ok(travel.slots.every(p=>p.loaded && p.secured));
    assert.equal(await act("unload"),false);assert.equal(await act("destination","west"),false);
    await click("rtAction");assert.equal((await snap()).paused,true);await advance(2);
    assert.equal((await snap()).seq,travel.seq);await click("rtAction");
    const arrived=await advance(60);verifyRow(arrived,report,trip,Infinity);
    assert.equal(arrived.speed_m_s,0);assert.equal(arrived.release_permit,true);assert.equal(arrived.at_berth,destination);
    for(const id of ["P2","P1","P3"]){await click("rt"+id);await click("rtAction");}
    const empty=await snap();
    assert.equal(empty.payload_kg,0);assert.equal(empty.completed,index+1);
    assert.ok(empty.slots.every(p=>!p.loaded&&!p.secured&&p.berth===destination));
  }
  assert.ok(await evaluate("(()=>{const d=document.querySelector('#gateRail #rtDeck').getBoundingClientRect();return [...document.querySelectorAll('#gateRail #rtDeck button')].every(e=>{const x=e.getBoundingClientRect();return x.width>=44&&x.height>=44&&x.left>=d.left&&x.right<=d.right;});})()"));
  await evaluate("document.querySelector('#gateRail #rtLoader').open=true");
  await until(()=>evaluate("document.querySelector('#gateRail #rtLoader iframe')?.src.endsWith('/Freight-Loading.html#diagram')"),"load embedded P1 transfer on demand");
  const lift=await inspectLoader();
  await lift("document.getElementById('ground').click();document.getElementById('play').click()");
  assert.equal(await lift("document.getElementById('play').textContent"),"Pause");
  await evaluate("document.querySelector('#gateRail #rtLoader').open=false");
  await until(()=>evaluate("!document.querySelector('#gateRail #rtLoader iframe')"),"release the embedded lift when closed");
  assert.deepEqual(exceptions,[]);
});
await verifyReceipt(receipt);
await writeFile(join(evidence,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS all four recorded rail routes, deck positions, berth release, sample poses, pause, mobile deck and on-demand West P1 lift");
