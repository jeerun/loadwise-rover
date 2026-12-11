// node check_four_camera_targets.mjs REPO PYTHON CHROME REPORT_JSON [STAGE]
import {resolve,join,dirname} from "node:path";
import {pathToFileURL} from "node:url";
import {writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
const [root,python,chrome,out,stage]=process.argv.slice(2);
const ui=join(root,"operator_ui");
const {withBrowser,until}=await import(pathToFileURL(join(ui,"chromium.mjs")));
const {testClock}=await import(pathToFileURL(join(ui,"fleet_review_clock.mjs")));
process.env.PYTHONDONTWRITEBYTECODE="1";
const results=[];
function sample(){
 const snap=e=>{const r=e.getBoundingClientRect(); const inner=e.querySelector(".cameraTileName")?.getBoundingClientRect();const hit=(x,y)=>e.contains(document.elementFromPoint(x,y)); const at=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {id:e.dataset.cameraPreview||e.id||e.className||e.tagName,rect:[r.x,r.y,r.width,r.height],center:hit(r.x+r.width/2,r.y+r.height/2),lens:at?.closest("[data-camera-preview]")?.dataset.cameraPreview||null,label:inner?hit(inner.x+inner.width/2,inner.y+inner.height/2):null}};
 const show=e=>e.checkVisibility()&&e.getBoundingClientRect().width>0;
 const tiles=Array.from(fleetCameraPreviews.children,snap);
 const controls=Array.from(document.querySelectorAll("#motionMonitor > summary,#motionSource,#mapNavigation button,#fleetCameraBrowse,#mapSizeToggle,#map > .truckMotionControl button,#fleetWireConsole > summary")).filter(show).map(snap);
 const pins=Array.from(document.querySelectorAll("#map .fleetStationPin,#map .fleetCarPin")).filter(show).map(snap);
 const rect=motionMonitor.getBoundingClientRect();const overlap=tiles.some(({rect:[x,y,w,h]})=>x<rect.right&&x+w>rect.left&&y<rect.bottom&&y+h>rect.top);
 return {open:motionMonitor.open,tiles,controls,pins,overlap,phases:squareFleetInspection().vehicles.map(v=>[v.id,v.state])};
}
await withBrowser(python,chrome,async({origin,cdp,evaluate,exceptions})=>{
 const manifest=createHash("sha256").update(new Uint8Array(await (await fetch(origin+"/manifest.json")).arrayBuffer())).digest("hex");
 await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
 const wait=(s,label)=>until(()=>evaluate(s).catch(()=>false),label,20000);
 const key=async(name,keyCode)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:name,code:name,text:type==="keyDown"?"\r":"",windowsVirtualKeyCode:keyCode,nativeVirtualKeyCode:keyCode})};
 for(const [width,height,touch] of [[320,690,true],[390,844,true],[1440,900,false]]){
  await cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile:touch,deviceScaleFactor:1});
  await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
  await cdp("Page.navigate",{url:origin+"/submission/Fleet-Orders.html?drive=curves"});
  await wait("window.squareFleetInspection && fleetCameras.dataset.ready==='true' && !deliverySend.disabled","desk");
  await evaluate("window.pick=(el,value)=>{el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}))};window.sample="+sample.toString());
  for(const [task,to] of [["loaded-pallet","shipping"],["loaded-pallet","packing"],["parts-case","storage-low"],["scout-visit","dispatch"]]){
   const n=await evaluate("squareFleetInspection().history.length");
   const sent=await evaluate("pick(deliveryLoad,"+JSON.stringify(task)+");pick(deliveryTo,"+JSON.stringify(to)+");!deliverySend.disabled&&(deliverySend.click(),true)");
   if(sent)await wait("squareFleetInspection().history.length>"+n,"order");
  }
  await evaluate("mapSizeToggle.click();if(!motionMonitor.open)motionMonitor.querySelector('summary').click()");
  await wait("document.querySelector('.mapExpanded')&&motionMonitor.open","open");
  const snapshots=[];
  for(const t of [6,9,13,17,22,27]){
   await evaluate("opticsClock.target="+((t+1)*1000));await wait("Math.abs(squareFleetInspection().time_s-"+t+")<1e-5","clock");
   await new Promise(ok=>setTimeout(ok,350));
   const s=await evaluate("sample()");snapshots.push({t,...s});
   console.log(width,t,"tiles",s.tiles.map(t=>[t.id,t.center,t.label]),"ETA overlap",s.overlap,"blocked controls",s.controls.filter(c=>!c.center).map(c=>c.id));
   if(s.tiles.length>=3)break;
  }
  const best=snapshots.at(-1);assert.ok(best.tiles.length>=2);
  const taps=[];
  {
   const clickTarget=async(selector)=>{
    const pt=await evaluate("(()=>{const b=document.querySelector("+JSON.stringify(selector)+"),r=b.getBoundingClientRect();const x=r.x+r.width/2,y=r.y+r.height/2;return b.closest('button').contains(document.elementFromPoint(x,y))&&{x,y}})()");
    assert.ok(pt,"obscured "+selector);
    if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
    else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pt,button:"left",clickCount:1});
   };
   for(const tile of best.tiles){
    await clickTarget('[data-camera-preview="'+tile.id+'"] .cameraTileName');
    await wait("fleetCameras.dataset.vehicle==="+JSON.stringify(tile.id)+" && JSON.parse(fleetCameraPicture.dataset.cameraSample||'null')?.vehicle===fleetCameras.dataset.vehicle","camera and lens");
    taps.push(await evaluate("({camera:fleetCameras.dataset.vehicle,telemetry:motionMonitor.dataset.vehicle,pose:JSON.parse(fleetCameraPicture.dataset.cameraSample).vehicle})"));
    await clickTarget("#fleetCameraBack");
    await wait("fleetCameras.dataset.view==='map'","return to map");
   }
   const tagInfo=await evaluate("Array.from(fleetCameraPreviews.children,b=>[b.lastElementChild.textContent,b.lastElementChild.clientWidth,b.lastElementChild.scrollWidth])");
   best.label_widths=tagInfo;
   assert.ok(tagInfo.every(([,width,content])=>width===content),"a vehicle caption is truncated");
   if(width===320){
    const shot=await cdp("Page.captureScreenshot",{format:"png"});
    const bytes=Buffer.from(shot.data,"base64");await writeFile(join(dirname(out),"four-active-cameras-320.png"),bytes);
    best.image_sha256=createHash("sha256").update(bytes).digest("hex");
   }
   console.log("Taps",width,taps,"labels",tagInfo);
   assert.ok(taps.every(t=>t.camera===t.telemetry&&t.camera===t.pose));
   assert.ok(!best.overlap&&best.controls.every(t=>t.center));
   assert.equal(best.pins.filter(pin=>pin.lens).length,0,"camera intercepts map pin at "+width);
   assert.equal(best.pins.filter(pin=>pin.id==="fleetStationPin" && pin.center).length,6,"expected six reachable stations");
   assert.equal(taps.length,4,"expected four independently dispatched vehicles");
  }
  const target=best.tiles.find(t=>t.id==="forklift")?.id || best.tiles[0].id;
  await evaluate("document.querySelector('[data-camera-preview=\""+target+"\"]').focus({preventScroll:true})");
  await key("Enter",13);await wait("fleetCameras.dataset.vehicle==="+JSON.stringify(target),"keyboard select");
  const entered=await evaluate("document.activeElement.id");
  await key("Enter",13);await wait("fleetCameras.dataset.view==='map'","keyboard back");
  const returned=await evaluate("document.activeElement.dataset.cameraPreview||document.activeElement.id");
  const t=best.t;
  await evaluate("document.querySelector('[data-camera-preview=\""+target+"\"]').focus({preventScroll:true})");
  const finish=await evaluate("Math.ceil(squareFleetInspection().vehicles.find(v=>v.id==="+JSON.stringify(target)+").end_s)+2");
  if(finish>t){await evaluate("opticsClock.target="+1000*(finish+1));await wait("Math.abs(squareFleetInspection().time_s-"+finish+")<1e-5","end");}
  await new Promise(ok=>setTimeout(ok,400));
  const gone=await evaluate("({active:document.activeElement.id,remaining:Array.from(fleetCameraPreviews.children,b=>b.dataset.cameraPreview)})");
  results.push({width,height,manifest,snapshots,entered,returned,gone,taps});console.log("KEY",width,{entered,returned,gone});
  {assert.equal(returned,target);assert.equal(entered,"fleetCameraBack");assert.equal(gone.active,"fleetCameraBrowse");}
  await writeFile(out,JSON.stringify(results,null,2)+"\n");
 }
 assert.deepEqual(exceptions,[]);
},["--stage",resolve(stage||join(root,"build/camera-target/dist"))],join(ui,"serve_camera_stage.py"));
