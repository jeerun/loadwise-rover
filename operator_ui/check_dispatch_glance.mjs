// PYTHON CHROME STAGE baseline|candidate OUTPUT OPERATOR_UI LOOPBACK_SERVER, or --check OUTPUT
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [python,chrome,stage,edition,out,helpers,server]=process.argv.slice(2);
const baseline="52aac7e7ea26cedfb35c4c0f973cf175bb5727fd7f836009763dc2f059a0577f";
const sha=x=>createHash("sha256").update(x).digest("hex");
const ids=["forklift","forklift-2"];
function observe(){
  const live=squareFleetInspection(),monitor=document.querySelector("#motionMonitor");
  function geom(el,text=false) {
    const range=document.createRange();range.selectNodeContents(el);
    const rect=text?range.getBoundingClientRect():el.getBoundingClientRect();
    // The expanded camera is a positioned overlay; parents outside its containing block
    // do not necessarily clip it. Sample the browser's painted hit surface instead.
    const target=el.closest(".motionFleetRow")||el;
    const hit=(x,y)=>x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&target.contains(document.elementFromPoint(x,y));
    const samples=(lo,size)=>Array.from({length:Math.ceil(size)},(_,i)=>lo+(i+.5)*size/Math.ceil(size));
    const xs=samples(rect.left,rect.width),ys=samples(rect.top,rect.height);
    const width=xs.length?rect.width*xs.filter(x=>hit(x,rect.top+rect.height/2)).length/xs.length:0;
    const height=ys.length?rect.height*ys.filter(y=>hit(rect.left+rect.width/2,y)).length/ys.length:0;
    return {top:rect.top,bottom:rect.bottom,width:rect.width,height:rect.height,visibleWidth:width,visibleHeight:height,
      visible:rect.width>0&&rect.height>0&&height+.75>=rect.height&&width+.75>=rect.width};
  }
  const rows=Array.from(monitor.querySelectorAll(".motionFleetRow"),r=>{
    const child=c=>r.querySelector(c),scale=child(".motionFleetScale"),plot=child(".motionFleetPlot");
    return {id:r.dataset.vehicle,phase:r.dataset.phase,seq:r.dataset.seq,label:child(".motionFleetName").textContent,
      eta:child(".motionFleetEta").textContent,points:plot.querySelector("polyline").getAttribute("points"),
      caption:scale.textContent,reply:child(".motionFleetReply").textContent,
      box:geom(r),plot:geom(plot),reason:geom(scale,true),unit:geom(child(".motionFleetName"),true)};
  });
  const viewer=document.getElementById("fleetCameraPicture");
  return {time:live.time_s,selected:live.selected,tracked:motionSource.value,viewed:fleetCameras.dataset.vehicle,
    focus:document.activeElement.id||document.activeElement.dataset.vehicle||"", rows,
    wire:Array.from(monitor.querySelectorAll(".wireEntry"),e=>[e.dataset.vehicle,e.dataset.seq]),
    view:[innerWidth,innerHeight],docWidth:document.documentElement.scrollWidth,
    scrollTop:[fleetCameraMonitor.scrollTop,monitor.querySelector(".motionFleetRows").scrollTop],
    cab:geom(viewer), orders:live.history.map(o=>[o.vehicle,o.seq,o.mode,o.run_id]),
    trucks:live.vehicles.filter(a=>idsForCheck.includes(a.id)).map(a=>[a.id,a.state,a.turn_motion?.speed_m_s,a.xy,a.operator_stop?.phase??null])};
}
function verify(r,kind) {
  assert.equal(r.schema,"loadwise-dispatch-glance/1");
  assert.equal(r.manifest===baseline,kind==="baseline");
  const sizes={phone:[390,844],desktop:[1440,900],small:[320,740]};
  assert.deepEqual(Object.keys(r.cases).sort(),Object.keys(sizes).sort());
  for(const [display,run] of Object.entries(r.cases)) {
    const held=run.held,moving=run.moving;
    for(const s of [held,moving]) {
      assert.deepEqual(s.view,sizes[display]);assert.equal(s.focus,"fleetCameraTruckStop");
      assert.deepEqual(s.rows.map(v=>v.id),ids); assert.deepEqual(s.rows.map(v=>v.seq),["99","65"]);
      assert.deepEqual(s.orders.map(o=>o.slice(0,3)),[["forklift",99,"RECORDED_QNX"],["forklift-2",65,"RECORDED_QNX"]]);
      assert.deepEqual(s.wire,[["forklift","99"],["forklift-2","65"]]);assert.equal(s.selected,"forklift-2");assert.equal(s.viewed,"forklift");
    }
    assert.deepEqual(held.rows.map(x=>x.caption),["Operator stop","Waiting for Forklift 01"]);
    assert.deepEqual(held.rows.map(x=>x.phase),["operator-stop","traffic-wait"]);
    assert.deepEqual(moving.rows.map(x=>x.phase),["en-route","en-route"]);
    assert.deepEqual(held.rows.map(x=>x.points),["",""]);assert.deepEqual(held.scrollTop,[0,0]);
    assert.deepEqual(held.trucks.map(v=>v[2]),[0,0]);assert.ok(moving.trucks.every(v=>v[2]>0));
    assert.ok(moving.rows.every(v=>/\d/.test(v.points)&&v.plot.height>0));
    assert.equal(run.drilldown, "forklift-2");
    if(kind==="baseline")assert.ok(held.rows.every(row=>row.plot.height>0));
    else {
      assert.ok(held.rows.every(row=>row.plot.height===0),"hide unused plotting area");
      assert.ok(held.rows.every(row=>row.reason.visible && row.unit.visible),display+" two reasons and names fit");
    }
  }
}
if(python==="--check") {
  const a=JSON.parse(await readFile(join(chrome,"baseline.json"))),b=JSON.parse(await readFile(join(chrome,"candidate.json")));
  verify(a,"baseline");verify(b,"candidate");assert.equal(a.browser,b.browser);
  for(const name of Object.keys(a.cases)){
    for(const phase of ["held","moving"]){
      const x=a.cases[name][phase],y=b.cases[name][phase];
      for(const prop of ["time","trucks","orders","selected","viewed","wire"])assert.deepEqual(x[prop],y[prop],name+" "+phase+" "+prop);
    }
    assert.ok(b.cases[name].held.rows[0].box.height<a.cases[name].held.rows[0].box.height,name+" condensed hold");
    for(const r of [a,b]){const file=r.cases[name].picture;assert.equal(sha(await readFile(join(chrome,file.name))),file.sha256);}
  }
  console.log("PASS compact holds, visible truck names and reasons, real ETA trace after release, fixed camera and commands");process.exit(0);
}
const lib=pathToFileURL(resolve(helpers)+"/");
const {withBrowser,until}=await import(new URL("chromium.mjs",lib));
const {testClock}=await import(new URL("fleet_review_clock.mjs",lib));
const folder=resolve(out); await mkdir(folder,{recursive:true});process.env.PYTHONDONTWRITEBYTECODE="1";
const r={schema:"loadwise-dispatch-glance/1",manifest:null,cases:{}};
await withBrowser(python,chrome,async({origin,cdp,evaluate,info,exceptions})=>{
  r.browser=info.product;r.manifest=sha(Buffer.from(await (await fetch(origin+"/manifest.json")).arrayBuffer()));
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
  const wait=(expr,name)=>until(()=>evaluate(expr).catch(()=>false),name,25000);
  for(const [name,width,height,touch] of [["phone",390,844,true],["desktop",1440,900,false],["small",320,740,true]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
    await cdp("Page.navigate",{url:origin+"/submission/Fleet-Orders.html?drive=curves"});
    await wait("window.squareFleetInspection && fleetCameras.dataset.ready==='true' && !deliverySend.disabled","ready");
    await evaluate("window.idsForCheck=['forklift','forklift-2'];window.glanceMeasure="+observe.toString());
    const choose=(id,v)=>evaluate("(()=>{const e=document.getElementById("+JSON.stringify(id)+");e.value="+JSON.stringify(v)+";e.dispatchEvent(new Event('change',{bubbles:true}));})()");
    async function press(selector){
      const xy=await wait("(()=>{const b=document.querySelector("+JSON.stringify(selector)+");if(!b?.checkVisibility()||b.disabled)return false;b.scrollIntoView({block:'nearest',behavior:'instant'});const a=b.getBoundingClientRect(),x=a.x+a.width/2,y=a.y+a.height/2;return b.contains(document.elementFromPoint(x,y))&&{x,y}})()",selector);
      if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...xy,button:"left",clickCount:1});
    }
    async function advance(time){
      await evaluate("opticsClock.target="+Math.round(1000*(1+time)));
      await wait("Math.abs(squareFleetInspection().time_s-"+time+")<.00001","time "+time);
    }
    await choose("fleetRate","1");await choose("deliveryLoad","loaded-pallet");
    for(const [i,to] of ["shipping","packing"].entries()){
      await choose("deliveryTo",to);await press("#deliverySend");await wait("squareFleetInspection().history.length==="+(i+1),"order");
    }
    await press("#mapSizeToggle");await advance(4.5);await press('[data-camera-preview="forklift"]');await choose("motionSource","moving");
    await wait("motionMonitor.querySelectorAll('.motionFleetRow').length===2","two moving trucks");
    await press("#fleetCameraTruckStop");await advance(6);
    await wait("glanceMeasure().trucks[1][4]==='traffic-wait' && glanceMeasure().rows[1].phase==='traffic-wait'","settled wait");
    const run=r.cases[name]={held:await evaluate("glanceMeasure()")};
    const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
    const bytes=Buffer.from(shot.data,"base64"),file=edition+"-"+name+"-held.jpg";
    await writeFile(join(folder,file),bytes);run.picture={name:file,sha256:sha(bytes)};
    console.log(name,JSON.stringify(run.held.rows.map(v=>({unit:v.unit.visible,reason:v.reason.visible,reasonHeight:v.reason.visibleHeight,rowHeight:v.box.height,plotHeight:v.plot.height}))),run.held.scrollTop);
    await evaluate("motionMonitor.querySelector('.motionFleetRow[data-vehicle=\"forklift-2\"]').focus()");
    await wait("document.activeElement.matches('.motionFleetRow[data-vehicle=\"forklift-2\"]')","focused row");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Enter",code:"Enter",text:"\r",unmodifiedText:"\r",windowsVirtualKeyCode:13});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
    run.drilldown=await wait("motionMonitor.dataset.vehicle==='forklift-2'&&motionMonitor.dataset.vehicle","telemetry subject");
    await choose("motionSource","moving");await press("#fleetCameraTruckStop");
    await wait("glanceMeasure().trucks.every(v=>v[1]==='Moving'&&!v[4])","released");
    await advance(7);await wait("glanceMeasure().rows.every(r=>r.eta.endsWith(' s')&&r.points)","ETA graphs");
    run.moving=await evaluate("glanceMeasure()");
    await writeFile(join(folder,edition+"-partial.json"),JSON.stringify(r,null,2)+"\n");
  }
  assert.deepEqual(exceptions,[]);
},["--stage",resolve(stage)],resolve(server));
await writeFile(join(folder,edition+".json"),JSON.stringify(r,null,2)+"\n");verify(r,edition);
console.log("PASS",edition,r.manifest);
