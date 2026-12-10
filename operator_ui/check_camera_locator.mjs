// Compare the cab map locator with the projected world position and the painted pixels.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [python,chrome,address,edition,folder,library] = process.argv.slice(2);
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const file = (out, part) => join(out,"locator-"+part+".json");
function verify(report, part) {
  assert.equal(report.schema,"loadwise-viewed-camera-locator/1");
  assert.match(report.manifest,/^[a-f0-9]{64}$/);
  assert.match(report.application,/^[a-f0-9]{64}$/);
  assert.equal(report.edition,part);
  assert.deepEqual(Object.keys(report.views).sort(),["desktop","phone"]);
  const expectedImages=["desktop","phone"].flatMap(device=>[".jpg","-minimap.png"].map(
    suffix=>device+"-"+part+"-cab"+suffix));
  assert.deepEqual(Object.keys(report.pictures).sort(),expectedImages.sort());
  for (const view of Object.values(report.views)) {
    assert.deepEqual(view.orders.map(o=>[o.vehicle,o.seq,o.decision,o.mode]),
      [["forklift",99,"ADMIT","RECORDED_QNX"],["forklift-2",65,"ADMIT","RECORDED_QNX"]]);
    assert.ok(view.restored);
    const {first,second,track,halt,held,idle,pausedPeer,plan,offscreen}=view.samples;
    assert.equal(first.vehicle,"forklift"); assert.equal(second.vehicle,"forklift-2");
    assert.equal(first.state,"Moving"); assert.equal(second.state,"Moving");
    assert.deepEqual(second.xy,track.xy);
    assert.equal(halt.state,"Stopped");assert.deepEqual(halt.xy,held.xy);
    assert.ok(Math.hypot(...held.peer.map((c,i)=>c-halt.peer[i]))>.1,"Other forklift keeps moving");
    assert.equal(idle.state,"Ready");assert.equal(idle.vehicle,"scout");
    assert.equal(pausedPeer.vehicle,"forklift");assert.ok(pausedPeer.paused);
    assert.ok(Math.abs(idle.t-pausedPeer.t)<1e-6);
    assert.equal(plan.source,"diagram");assert.ok(plan.inside);
    assert.equal(offscreen.inside,false);
    if(part==="after"){
      assert.match(offscreen.buttonName,/outside map view/i);
      assert.match(offscreen.caption,/locate/i);
      assert.ok(offscreen.captionOverhang<=1,"Off-view caption overhang "+offscreen.captionOverhang+" CSS px");
      assert.ok(view.switches.length>=8);
      assert.ok(view.switches.every(s=>s.viewed===s.located),"First painted locator follows the viewed vehicle: "+JSON.stringify(view.switches));
    }
    for(const [key,s] of Object.entries(view.samples)){
      assert.ok(s.layerVisible,key+" visible thumbnail");assert.ok(s.expected.every(Number.isFinite),key+" projected point");
      assert.ok(s.dest[2]>0 && s.dest[3]>0);
      if (part==="before") {assert.equal(s.pixels.count,0);assert.equal(s.marker,null);continue;}
      const m=s.marker;
      assert.equal(m?.vehicle,s.vehicle,key+" viewed vehicle");
      assert.deepEqual(m.xy_m,s.xy,key+" actual position");
      assert.ok(Math.abs(m.time_s-s.t)<1e-6,key+" actual map time");
      assert.ok(Math.abs(m.heading_rad-s.heading)<1e-6,key+" actual heading");
      assert.equal(m.inside,s.inside,key+" marker bounds");
      if(!s.inside){assert.equal(s.pixels.count,0,key+" no false offscreen marker");continue;}
      assert.ok(Math.hypot(...m.point.map((v,i)=>v-s.expected[i]))<0.2,key+" independent ground projection");
      assert.ok(Math.cos(m.bearing_rad-s.bearing)>.9999,key+" heading from survey axes");
      assert.ok(s.pixels.count>=15 && s.pixels.outside===0,key+" marker visible only at viewed truck");
      assert.ok(s.pixels.nearest<2.1 && s.pixels.maxR>3.5,key+" marker covers position and has a visible tip");
      // The long end of the colored arrowhead points along the surveyed bearing.
      assert.ok(s.pixels.nose>5.5 && s.pixels.nose>s.pixels.tail+1 && s.pixels.colored>10,key+" painted arrow heading");
    }
  }
}
async function check(out,part) {
  const report = JSON.parse(await readFile(file(out,part),"utf8"));
  verify(report,part);
  for(const [name,sha] of Object.entries(report.pictures))assert.equal(hash(await readFile(join(out,name))),sha);
  return report;
}
if(python==="--check"){
  const before=await check(chrome,"before"),after=await check(chrome,"after");
  assert.notEqual(before.manifest,after.manifest);assert.notEqual(before.application,after.application);
  assert.equal(before.chrome,after.chrome);
  const wrongSubject=structuredClone(after);
  wrongSubject.views.desktop.samples.first.marker.vehicle="forklift-2";
  assert.throws(()=>verify(wrongSubject,"after"),/viewed vehicle/);
  const missingArrow=structuredClone(after);
  missingArrow.views.phone.samples.track.pixels.count=0;
  assert.throws(()=>verify(missingArrow,"after"),/marker visible only at viewed truck/);
  for(const [name,view] of Object.entries(before.views)){
    const final=after.views[name];
    assert.deepEqual(view.viewport,final.viewport);assert.deepEqual(view.orders,final.orders);
    for(const [key,sample] of Object.entries(view.samples)){
      const updated=final.samples[key];
      for(const field of ["vehicle","xy","heading","peer","state","t","inside","source"])assert.deepEqual(updated[field],sample[field],name+" "+key+" "+field);
    }
  }
  console.log("PASS recorded locator states, source identities, independent pixels and screenshots");
  process.exit(0);
}
assert.ok(["before","after"].includes(edition) && folder,"PYTHON CHROME ROOT before|after OUTPUT [OPERATOR_UI]");
const out=resolve(folder);
await mkdir(out,{recursive:true});
const helpers=library?pathToFileURL(resolve(library)+"/"):new URL("./",import.meta.url);
const {until,withBrowser}=await import(new URL("chromium.mjs",helpers));
const {testClock}=await import(new URL("fleet_review_clock.mjs",helpers));
process.env.PYTHONDONTWRITEBYTECODE="1";
const root=new URL(address);
assert.ok(["127.0.0.1","localhost","[::1]"].includes(root.hostname));
const manifestResponse=await fetch(new URL("manifest.json",root));assert.ok(manifestResponse.ok);
const manifestBytes=Buffer.from(await manifestResponse.arrayBuffer());
const report={schema:"loadwise-viewed-camera-locator/1",edition,manifest:hash(manifestBytes),application:JSON.parse(manifestBytes).forklift_driving_application_sha256,views:{},pictures:{}};

// Copy the miniature after it draws the factory but before any locator is painted.
// This observes the existing blit and does not inject a synthetic marker.
function observeSwitches() {
  window.firstLocatorFrames=[];
  document.addEventListener("loadwise:camera-vehicle",event=>{
    if(!event.detail?.vehicle)return;
    const id=event.detail.vehicle;
    requestAnimationFrame(()=>{
      const canvas=document.getElementById("fleetCameraMapPreview");
      const sample=JSON.parse(canvas?.dataset.mapSample||"null");
      window.firstLocatorFrames.push({viewed:id,located:sample?.locator?.vehicle??null,frame:sample?.frame??null});
    });
  });
}
function observeBase() {
  const draw=CanvasRenderingContext2D.prototype.drawImage;
  CanvasRenderingContext2D.prototype.drawImage=function(...args){
    const result=draw.apply(this,args);
    if(this.canvas.id==="fleetCameraMapPreview" && ["world","diagram"].includes(args[0]?.id)){
      window.locatorBase = this.getImageData(0,0,this.canvas.width,this.canvas.height);
    }
    return result;
  };
}

function readScreen() {
  const mini=document.getElementById("fleetCameraMapPreview"), dock=document.getElementById("fleetCameras");
  const data=JSON.parse(mini.dataset.mapSample||"null");
  if(!data||!window.locatorBase)return null;
  const fleet=squareFleetInspection(), vehicle=dock.dataset.vehicle, actor=fleet.vehicles.find(v=>v.id===vehicle);
  if(!actor)return null;
  const {world_corners:[o,e,,n]}=squareInspection();
  const box=document.getElementById("map"), [x,y,w,h]=data.dest;
  const ax=(e.screen[0]-o.screen[0])/(e.xy[0]-o.xy[0]), ay=(e.screen[1]-o.screen[1])/(e.xy[0]-o.xy[0]);
  const bx=(n.screen[0]-o.screen[0])/(n.xy[1]-o.xy[1]), by=(n.screen[1]-o.screen[1])/(n.xy[1]-o.xy[1]);
  const u=actor.xy[0]-o.xy[0],v=actor.xy[1]-o.xy[1],sx=w/box.clientWidth,sy=h/box.clientHeight;
  const expected=[x+sx*(o.screen[0]+ax*u+bx*v),y+sy*(o.screen[1]+ay*u+by*v)];
  const heading=actor.heading_rad,dx=Math.cos(heading),dy=Math.sin(heading);
  const bearing=Math.atan2(sy*(ay*dx+by*dy),sx*(ax*dx+bx*dy));
  const actual=mini.getContext("2d").getImageData(0,0,mini.width,mini.height).data;
  const bare=window.locatorBase.data;
  let count=0,nearest=100,maxR=0,outside=0,nose=0,tail=0,colored=0;
  for(let i=0;i<actual.length;i+=4) {
    if(Math.max(...[0,1,2].map(k=>Math.abs(bare[i+k]-actual[i+k])))<16)continue;
    const index=i/4,r=Math.hypot(index%mini.width+.5-expected[0],Math.floor(index/mini.width)+.5-expected[1]);
    count++;nearest=Math.min(nearest,r);maxR=Math.max(maxR,r);
    if(r>13)outside++;
    if(Math.max(...[113,244,210].map((c,k)=>Math.abs(actual[i+k]-c)))<=12){
      const along=(index%mini.width+.5-expected[0])*Math.cos(bearing)+(Math.floor(index/mini.width)+.5-expected[1])*Math.sin(bearing);
      nose=Math.max(nose,along);tail=Math.max(tail,-along);colored++;
    }
  }
  const peer=fleet.vehicles.find(v=>v.id==="forklift").xy;
  const control=mini.parentElement.getBoundingClientRect();
  const captionBox=mini.parentElement.querySelector(".cameraMapCaption").getBoundingClientRect();
  return {vehicle,xy:actor.xy,state:actor.state,peer,heading,t:fleet.time_s,paused:fleet.paused,
    layerVisible:mini.checkVisibility(),dest:data.dest,frame:data.frame,source:data.source,
    buttonName:mini.parentElement.getAttribute("aria-label"),caption:mini.parentElement.innerText.trim(),
    captionOverhang:Math.max(0,captionBox.right-control.right,captionBox.bottom-control.bottom),
    expected,bearing,inside:expected[0]>=x&&expected[1]>=y&&expected[0]<x+w&&expected[1]<y+h,
    marker:data.locator??null,pixels:{count,nearest,maxR,outside,nose,tail,colored}};
}

await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  report.chrome=info.product;
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")();("+observeBase.toString()+")()"});
  const wait=(expr,name)=>until(()=>evaluate(expr).catch(()=>false),name,45000);
  async function sample(id){
    await wait('fleetCameras.dataset.vehicle==='+JSON.stringify(id)+' && fleetCameraMapPreview.dataset.mapStatus==="ready" && window.locatorBase!=null',"ready mini "+id);
    await until(async()=>{
      const s=await evaluate("("+readScreen.toString()+")()");
      if(!s||s.vehicle!==id)return false;
      return edition==="before"||s.marker?.vehicle===id&&Math.abs(s.t-s.marker.time_s)<1e-6;
    },"current thumbnail for "+id,10000);
    return evaluate("("+readScreen.toString()+")()");
  }
  const choose=(id,value)=>evaluate("(()=>{const e=document.getElementById("+JSON.stringify(id)+");e.value="+JSON.stringify(value)+";e.dispatchEvent(new Event('change',{bubbles:true}))})()");
  for(const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
    await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",root).href});
    await wait("window.fleetEnvironmentInspection && fleetCameras.dataset.ready==='true' && !deliverySend.disabled","operator ready");
    // The signed loader uses document.open/write to replace the initial document.
    // Bind DOM listeners after the operator controls exist; prototype capture can be installed early.
    await evaluate("("+observeSwitches.toString()+")()");
    async function press(css){
      const point=await wait("(()=>{const b=document.querySelector("+JSON.stringify(css)+");if(!b?.checkVisibility()||b.disabled)return false;b.scrollIntoView({block:'nearest',behavior:'instant'});const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return b.contains(document.elementFromPoint(x,y))&&{x,y}})()",css);
      if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
    }
    async function advance(seconds){
      await evaluate("opticsClock.target="+Math.round(1000+1000*seconds));
      await wait("opticsClock.stamp===opticsClock.target && Math.abs(squareFleetInspection().time_s-"+seconds+")<.00001","advance "+seconds);
    }
    async function photo(suffix){
      const namePart=name+"-"+edition+"-"+suffix+".jpg";
      const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:91});
      const bytes=Buffer.from(data,"base64");await writeFile(join(out,namePart),bytes);report.pictures[namePart]=hash(bytes);
      const miniName=namePart.replace(".jpg","-minimap.png");
      const uri=await evaluate("fleetCameraMapPreview.toDataURL('image/png')");
      const mini=Buffer.from(uri.slice(uri.indexOf(",")+1),"base64");
      await writeFile(join(out,miniName),mini);report.pictures[miniName]=hash(mini);
    }
    await choose("fleetRate","1");await choose("deliveryLoad","loaded-pallet");
    for (const [i,dest] of ["shipping","packing"].entries()){
      await choose("deliveryTo",dest);await press("#deliverySend");await wait("squareFleetInspection().history.length==="+(i+1),"dispatch "+dest);
    }
    const view=report.views[name]={viewport:[width,height],samples:{},orders:await evaluate("squareFleetInspection().history.map(({vehicle,seq,decision,mode,run_id})=>({vehicle,seq,decision,mode,run_id}))")};
    await advance(12);
    await press("#mapSizeToggle");
    const samples=view.samples;
    await press('[data-camera-preview="forklift"]');samples.first=await sample("forklift");
    await press('[data-camera-switch="forklift-2"]');samples.second=await sample("forklift-2");
    await photo("cab");
    await press("[data-track-vehicle]");await wait("fleetTrackingPicture.dataset.cameraStatus==='ready' && !fleetTrackingPicture.hidden","tracking frame");
    samples.track=await sample("forklift-2");
    await press("#fleetCameraTruckStop");await advance(14.5);samples.halt=await sample("forklift-2");
    await advance(15.5);samples.held=await sample("forklift-2");
    // The standard shift pause acquires an actual paused view without changing either order.
    await evaluate("document.getElementById('fleetPause').click()");
    await wait("window.fleetVehicleCameraScene().paused()","paused shift");
    await press('[data-camera-switch="scout"]');samples.idle=await sample("scout");
    await press('[data-camera-switch="forklift"]');samples.pausedPeer=await sample("forklift");
    await press("#fleetCameraBack");await wait("fleetCameraView.hidden && fleetCameras.dataset.view==='map'","map restored");
    view.restored=await evaluate("squareFleetInspection().history.length===2 && window.fleetVehicleCameraScene().paused()");
    await press('[data-mode="plan"]');await press("#fleetCameraBrowse");
    await press('[data-camera-switch="forklift"]');samples.plan=await sample("forklift");
    await press("#fleetCameraBack");await choose("fleetSection","F");
    for(let i=0;i<4;i++) await press("#mapZoomIn");
    await press("#fleetCameraBrowse");await press('[data-camera-switch="scout"]');
    samples.offscreen=await sample("scout");await press("#fleetCameraBack");
    view.switches=await evaluate("window.firstLocatorFrames");
    console.log(name,"caption overhang",samples.offscreen.captionOverhang,"CSS px; first frames",view.switches);
    const current=await fetch(new URL("manifest.json",root),{cache:"no-store"});
    assert.ok(current.ok);assert.equal(hash(Buffer.from(await current.arrayBuffer())),report.manifest,"Stage changed during acquisition");
    console.log(name,edition,Object.fromEntries(Object.entries(samples).map(([k,s])=>[k,[s.vehicle,s.state,s.pixels.count]])));
  }
  assert.deepEqual(exceptions,[]);
});
try { verify(report,edition); }
catch (error) {
  await writeFile(join(out,"locator-rejected-"+report.manifest.slice(0,12)+".json"),JSON.stringify(report,null,2)+"\n");
  throw error;
}
await writeFile(file(out,edition),JSON.stringify(report,null,2)+"\n");
console.log("PASS",edition,report.manifest);
