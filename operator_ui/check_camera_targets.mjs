// node check_camera_targets.mjs PYTHON CHROME STAGE OPERATOR_UI baseline|candidate|compact OUTPUT
// node check_camera_targets.mjs --check OUTPUT
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [python,chrome,stage,ui,edition,output] = process.argv.slice(2);
const digest = data => createHash("sha256").update(data).digest("hex");
const ids = ["forklift","forklift-2"];
const sizes = [["desktop",1440,900,false],["phone",390,844,true],["small",320,740,true]];
const scenarios = [["arrival","forklift",["forklift"],ids],["departure","forklift-2",ids,["forklift-2"]]];

function inspectMap() {
  const state = squareFleetInspection();
  return {
    time_s: Number(state.time_s.toFixed(3)),
    orders: state.history.map(({vehicle,seq,decision,mode,run_id,to})=>({vehicle,seq,decision,mode,run_id,to})),
    poses: state.vehicles.filter(v=>["forklift","forklift-2"].includes(v.id)).map(v=>[v.id,v.state,v.xy]),
    viewport: [innerWidth,innerHeight],
    focus: document.activeElement?.dataset.cameraPreview || document.activeElement?.id || null,
    tiles: Array.from(document.querySelectorAll("[data-camera-preview]"),b=>{
      const r=b.getBoundingClientRect();
      return {id:b.dataset.cameraPreview, left:r.left, top:r.top, width:r.width, height:r.height};
    }),
  };
}

function verifyEdition(r, mode) {
  assert.match(r.manifest,/^[a-f0-9]{64}$/);
  const compact=mode==="compact";
  for(const [layout,w,h] of compact?sizes.slice(0,1):sizes) {
    for(const [scenario,id,beforeIds,afterIds] of compact?scenarios.slice(0,1):scenarios){
      const c=r.layouts[layout][scenario];
      for(const [sample,expected] of [[c.before,beforeIds],[c.after,afterIds]]) {
        assert.deepEqual(sample.viewport,[w,h]);
        assert.deepEqual(sample.tiles.map(t=>t.id).sort(),expected.slice().sort());
        assert.deepEqual(sample.orders.map(o=>[o.vehicle,o.seq,o.mode,o.decision,o.to]),[
          ["forklift",99,"RECORDED_QNX","ADMIT","shipping"],["forklift-2",65,"RECORDED_QNX","ADMIT","packing"]]);
        assert.ok(sample.orders.every(o=>o.run_id==="square-dispatch-4f26b7cb870805aa"));
      }
      assert.equal(c.initialHit,id);
      assert.equal(c.before.focus,"forklift");
      assert.equal(c.after.focus,scenario==="arrival"?"forklift":"fleetCameraBrowse");
      assert.ok(c.after.time_s>c.before.time_s);
      assert.equal(c.clicked.events.filter(e=>e.type==="click")[0]?.id||null,c.clicked.hit);
      if(mode==="baseline" && scenario==="arrival")assert.equal(c.clicked.cab,"forklift-2");
      if(mode!=="baseline") {
        assert.equal(c.clicked.hit,id,layout+" "+scenario+" tapped vehicle");
        assert.equal(c.clicked.cab,id);
        assert.equal(c.clicked.frame,id);
        assert.equal(c.clicked.tracked,id);
        assert.equal(c.returned.focus,id);
        assert.equal(c.returned.map,true);
        assert.ok(c.clicked.events.every(e=>e.trusted));
        const a=c.before.tiles.find(t=>t.id===id),b=c.after.tiles.find(t=>t.id===id);
        for(const k of ["left","top","width","height"])assert.ok(Math.abs(a[k]-b[k])<=1,layout+" "+scenario+" shifted "+k);
      }
      if(compact){
        assert.equal(c.before.expanded,false);assert.equal(c.after.expanded,false);
        assert.equal(c.clicked.wire.subject,id);assert.equal(c.clicked.wire.seq,"99");
        assert.match(c.clicked.wire.reply,/\b99 ADMIT\b/);
      }
    }
  }
}
if(python==="--check") {
  const read = async name=>JSON.parse(await readFile(join(chrome,name+".json")));
  const before=await read("baseline"),after=await read("candidate"),normal=await read("compact");
  verifyEdition(before,"baseline");verifyEdition(after,"candidate");
  verifyEdition(normal,"compact");
  assert.equal(normal.browser,after.browser);assert.equal(normal.manifest,after.manifest);
  assert.equal(before.browser,after.browser);
  assert.notEqual(before.manifest,after.manifest);
  assert.notEqual(before.layouts.desktop.arrival.clicked.hit,ids[0]);
  for(const [layout] of sizes)for(const [scenario] of scenarios){
    const a=before.layouts[layout][scenario],b=after.layouts[layout][scenario];
    for(const phase of ["before","after"])for(const k of ["time_s","poses","orders"])assert.deepEqual(a[phase][k],b[phase][k]);
    for(const c of [a,b])for(const img of c.images)assert.equal(digest(await readFile(join(chrome,img.file))),img.sha256);
  }
  for(const img of normal.layouts.desktop.arrival.images)assert.equal(digest(await readFile(join(chrome,img.file))),img.sha256);
  const fleet = await read("four-truck-check");
  assert.deepEqual(fleet.map(run => run.width).sort((a,b) => a - b), [320,390,1440]);
  for (const run of fleet) {
    assert.equal(run.manifest, after.manifest);
    const snapshot = run.snapshots.at(-1);
    const stations = snapshot.pins.filter(pin => pin.id === "fleetStationPin");
    assert.equal(stations.length, 6);
    assert.ok(stations.every(pin => pin.center), "unobstructed station targets");
    assert.ok(snapshot.controls.every(control => control.center), "accessible map controls");
    assert.deepEqual(run.taps.map(tap => tap.camera).sort(), ["carrier-2","forklift","forklift-2","scout"]);
    assert.ok(run.taps.every(tap => tap.camera === tap.telemetry && tap.camera === tap.pose));
    if (run.width === 320) {
      const capture = await readFile(join(chrome, "four-active-cameras-320.png"));
      assert.equal(digest(capture), snapshot.image_sha256);
    }
  }
  console.log("PASS matched recorded routes and model poses, stable camera hit targets, verified screenshots.");process.exit(0);
}
assert.ok(["baseline","candidate","compact"].includes(edition));
const compact=edition==="compact";
const {withBrowser,until}=await import(pathToFileURL(resolve(ui,"chromium.mjs")));
const {testClock}=await import(pathToFileURL(resolve(ui,"fleet_review_clock.mjs")));
process.env.PYTHONDONTWRITEBYTECODE="1";
await mkdir(output,{recursive:true});
const report={schema:"loadwise-camera-hit-targets/1",layouts:{}};
await withBrowser(python,chrome,async({cdp,evaluate,origin,info,exceptions})=>{
  report.browser=info.product;
  async function manifestHash(){
    const response=await fetch(origin+"/manifest.json");assert.ok(response.ok);
    return digest(Buffer.from(await response.arrayBuffer()));
  }
  report.manifest=await manifestHash();
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
  const wait=(expr,label)=>until(()=>evaluate(expr).catch(()=>false),label,25000);
  const choose=(id,v)=>evaluate("(()=>{const b=document.getElementById("+JSON.stringify(id)+");b.value="+JSON.stringify(v)+";b.dispatchEvent(new Event('change',{bubbles:true}))})()");
  async function advance(t){
    await evaluate("opticsClock.target="+Math.round(1000*(1+t)));
    await wait("Math.abs(squareFleetInspection().time_s-"+t+")<.00001","model clock "+t);
  }
  for(const [layout,width,height,touch] of compact?sizes.slice(0,1):sizes) {
    const layoutResult=report.layouts[layout]={};
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile:touch,deviceScaleFactor:1});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
    await cdp("Page.navigate",{url:origin+"/submission/Fleet-Orders.html?drive=curves"});
    await wait("window.squareFleetInspection && fleetCameras.dataset.ready==='true' && !deliverySend.disabled","ready");
    await evaluate("window.probeMap="+inspectMap.toString());
    await evaluate(`window.inputLog=[];for(const type of ["pointerdown","pointerup","click"])document.addEventListener(type,e=>{const b=e.target.closest("button");inputLog.push({type,id:b?.dataset.cameraPreview??null,trusted:e.isTrusted})},true)`);
    async function clickPoint(xy){
      if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...xy,button:"left",clickCount:1});
    }
    async function press(selector) {
      const xy=await wait("(()=>{const b=document.querySelector("+JSON.stringify(selector)+");if(!b?.checkVisibility()||b.disabled)return false;b.scrollIntoView({block:'nearest',behavior:'instant'});const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return b.contains(document.elementFromPoint(x,y))&&{x,y}})()",selector);
      await clickPoint(xy);
    }
    async function screenshot(suffix){
      const clip=await evaluate(`(()=>{const dock=fleetCameraBrowse.getBoundingClientRect(),top=Math.max(0,Math.floor(dock.top)-6),width=Math.min(410,innerWidth);
        const right=${compact?"Math.min(innerWidth,Math.ceil(dock.right)+6)":"innerWidth"};return {x:Math.max(0,right-width)+scrollX,y:top+scrollY,width,height:Math.min(196,innerHeight-top),scale:1}})()`);
      const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:85,clip});
      const data=Buffer.from(shot.data,"base64"),file=[edition,layout,suffix].join("-")+".jpg";
      await writeFile(join(output,file),data);
      return {file,sha256:digest(data)};
    }
    async function measure(scenario,id,beforeIds,afterIds,from,to){
      await advance(from);
      const idsExpr="Array.from(document.querySelectorAll('[data-camera-preview]'),b=>b.dataset.cameraPreview).sort().join(',')";
      const beforeString=beforeIds.slice().sort().join(",");
      const afterString=afterIds.slice().sort().join(",");
      console.log(layout,scenario,from,(await evaluate("probeMap()")).poses);
      try{await wait(idsExpr+"==="+JSON.stringify(beforeString),scenario+" before previews "+beforeString);}
      catch(error){
        const context=await evaluate("({map:probeMap(),expanded:!!document.querySelector('.workspace.mapExpanded'),view:fleetCameras.dataset.view,tiles:fleetCameraPreviews.innerText,moving:shiftMoving.innerText,button:mapSizeToggle.innerText,scroll:[scrollX,scrollY],focus:document.activeElement.id})");
        throw new Error(error.message+" "+JSON.stringify(context),{cause:error});
      }
      const selector='[data-camera-preview="'+id+'"]';
      await evaluate("document.querySelector("+JSON.stringify(selector)+").scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'})");
      // Aim within the visible part of the tile, including when compact layouts scroll.
      const point=await wait("(()=>{const b=document.querySelector("+JSON.stringify(selector)+"),r=b.getBoundingClientRect();const y=Math.round(r.y+r.height/2);const xs=[];for(let x=Math.max(0,Math.ceil(r.left));x<Math.min(innerWidth,r.right);x++)if(b.contains(document.elementFromPoint(x,y)))xs.push(x);return xs.length>15&&{x:xs[Math.floor(xs.length/2)],y}})()",id+" aim");
      const hit=()=>evaluate("document.elementFromPoint("+point.x+","+point.y+")?.closest('[data-camera-preview]')?.dataset.cameraPreview??null");
      if(!touch)await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",...point});
      await evaluate(`document.querySelector('[data-camera-preview="forklift"]').focus({preventScroll:true})`);
      const initialHit=await hit(),before=await evaluate("probeMap()"),images=[await screenshot(scenario+"-before")];
      if(compact)before.expanded=await evaluate("!!document.querySelector('.workspace.mapExpanded')");
      await advance(to);
      console.log(layout,scenario,to,(await evaluate("probeMap()")).poses);
      await wait(idsExpr+"==="+JSON.stringify(afterString),scenario+" after previews "+afterString);
      const after=await evaluate("probeMap()"),underPoint=await hit();
      if(compact)after.expanded=await evaluate("!!document.querySelector('.workspace.mapExpanded')");
      images.push(await screenshot(scenario+"-after"));
      await evaluate("inputLog.length=0");await clickPoint(point);
      await wait("inputLog.some(e=>e.type==='click')","actual pointer click");
      if(underPoint)await wait("JSON.parse(fleetCameraPicture.dataset.cameraSample||'null')?.vehicle===fleetCameras.dataset.vehicle && !fleetCameraView.hidden","rendered cab");
      const clicked=await evaluate("({events:inputLog.slice(),cab:fleetCameras.dataset.vehicle||null,frame:fleetCameraView.hidden?null:JSON.parse(fleetCameraPicture.dataset.cameraSample)?.vehicle,tracked:motionMonitor.dataset.vehicle})");
      if(compact)clicked.wire=await wait(`(()=>{const row=fleetWireConsole.querySelector('.wireEntry[data-vehicle="forklift"]'),reply=row?.querySelector('[data-wire=reply]')?.textContent;return reply&&{subject:row.dataset.vehicle,seq:row.dataset.seq,reply}})()`,"cab recorded reply");
      clicked.hit=underPoint;
      console.log(layout,scenario,initialHit,"=>",underPoint,"cab",clicked.cab);
      let returned;
      if(clicked.cab && edition!=="baseline"){
        await wait("document.activeElement===fleetCameraBack","Map control has keyboard focus");
        await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Enter",code:"Enter",text:"\r",windowsVirtualKeyCode:13});
        await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
        await wait("fleetCameras.dataset.view==='map' && fleetCameraView.hidden","keyboard return to map");
        returned=await evaluate("({focus:document.activeElement?.dataset.cameraPreview||document.activeElement?.id,map:fleetCameras.dataset.view==='map'&&fleetCameraView.hidden})");
      } else if(clicked.cab)await press("#fleetCameraBack");
      layoutResult[scenario]={before,after,point,initialHit,clicked,returned,images};
      await writeFile(join(output,edition+".json"),JSON.stringify(report,null,2)+"\n");
    }
    await choose("fleetRate","1");await choose("deliveryLoad","loaded-pallet");await choose("deliveryTo","shipping");
    await press("#deliverySend");await wait("squareFleetInspection().history.length===1","shipping admission");
    await advance(10);
    const end=await evaluate("squareFleetInspection().vehicles.find(v=>v.id==='forklift').end_s");
    assert.ok(end>18);
    const dispatchAt=Math.floor(end)-8;
    await advance(dispatchAt);
    await choose("deliveryTo","packing");await press("#deliverySend");await wait("squareFleetInspection().history.length===2","packing admission");
    if(!compact){
      await press("#mapSizeToggle");
      await wait("!!document.querySelector('.workspace.mapExpanded')","map expanded after tapping Expand");
    }
    await measure(...scenarios[0],dispatchAt,dispatchAt+4.5);
    if(!compact){
      await measure(...scenarios[1],Math.floor(end)-1,Math.ceil(end)+1);
      // A trusted Expand gesture may enter native fullscreen. Finish its asynchronous
      // exit before resizing the browser for the next independent viewport journey.
      await press("#mapSizeToggle");
      await wait("!document.querySelector('.workspace.mapExpanded') && !document.fullscreenElement","restored normal map");
    }
  }
  assert.deepEqual(exceptions,[]);
  assert.equal(await manifestHash(),report.manifest,"staged files changed during camera tests");
},["--stage",resolve(stage)],resolve(ui,"serve_camera_stage.py"));
verifyEdition(report,edition);
console.log("PASS",edition,report.manifest);
