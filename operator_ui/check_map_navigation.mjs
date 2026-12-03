// Check the floor under the cursor from four surveyed world corners, without
// reading the navigation controller's focus, zoom, or gesture state.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, file = "submission/Fleet-Orders.html"] = process.argv.slice(2);
assert.ok(python && chrome, "PYTHON CHROME [MAP_FILE_OR_LOOPBACK_URL]");
const url = /^https?:\/\//.test(file) ? new URL(file) : pathToFileURL(resolve(file));
assert.ok(url.protocol === "file:" || ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));
const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const span = corners => distance(corners[0], corners[1]);
function coordinates([a,b,,d], [x,y]) {
  const u = [b[0]-a[0], b[1]-a[1]], v = [d[0]-a[0], d[1]-a[1]], det = u[0]*v[1]-u[1]*v[0];
  assert.ok(Math.abs(det) > 1, "Survey projection is singular");
  return [((x-a[0])*v[1]-(y-a[1])*v[0])/det, (u[0]*(y-a[1])-u[1]*(x-a[0]))/det];
}
function project([a,b,,d], [u,v]) {
  return [a[0]+(b[0]-a[0])*u+(d[0]-a[0])*v, a[1]+(b[1]-a[1])*u+(d[1]-a[1])*v];
}
function projection() {
  const map = document.getElementById("map").getBoundingClientRect();
  const state = squareInspection(), fleet = squareFleetInspection();
  return {mode:state.mode, department:state.department, selected:fleet.selected,
    assignments:fleet.history.map(h => [h.order,h.vehicle,h.to,h.seq]),
    corners:state.world_corners.map(c => [c.screen[0]+map.left,c.screen[1]+map.top])};
}
await withBrowser(python, chrome, async ({cdp,evaluate,exceptions}) => {
  const scene = () => evaluate("(" + projection + ")()");
  const mouse = (type,x,y,extra={}) => cdp("Input.dispatchMouseEvent", {type,x,y,...extra});
  const fingers = (type,points) => cdp("Input.dispatchTouchEvent", {type,
    touchPoints:points.map(([x,y],i) => ({x,y,id:i+1,radiusX:2,radiusY:2}))});
  const key = async (name,code) => {
    const data = {key:name,windowsVirtualKeyCode:code};
    await cdp("Input.dispatchKeyEvent",{...data,type:"rawKeyDown"});
    await cdp("Input.dispatchKeyEvent",{...data,type:"keyUp"});
  };
  const settle = () => evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))");
  for (const [width,height,touch] of [[1440,900,false],[390,844,true]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Page.navigate",{url:url.href});
    await until(() => evaluate("!!window.squareFleetInspection && !!document.getElementById('mapZoomIn') && !deliverySend.disabled && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"ready map with navigation",30000);
    async function tap([x,y]) {
      if (touch) {
        // Chrome suppresses a tap issued in the settling period after a pinch.
        await new Promise(r=>setTimeout(r,350));
        await fingers("touchStart",[[x,y]]);
        await new Promise(r=>setTimeout(r,60));
        await fingers("touchEnd",[]);
      }
      else {await mouse("mousePressed",x,y,{button:"left",clickCount:1});await mouse("mouseReleased",x,y,{button:"left",clickCount:1});}
      await settle();
    }
    async function click(selector) {
      const p=await evaluate(`(async()=>{const el=document.querySelector(${JSON.stringify(selector)});el.scrollIntoView({block:"center",behavior:"instant"});
        await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
        window.navClickObserved=false;el.addEventListener('click',e=>{window.navClickObserved=e.isTrusted},{once:true,capture:true});
        const r=el.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;return el.contains(document.elementFromPoint(x,y))?[x,y]:null})()`);
      assert.ok(p, "Obstructed "+selector);await tap(p);
      await until(()=>evaluate("window.navClickObserved"),"trusted click on "+selector,2000);
    }
    const mapInView = () => evaluate("document.getElementById('map').scrollIntoView({block:'center',behavior:'instant'})");
    async function fit() {await click("#whole");await mapInView();await settle();return (await scene()).corners;}
    async function drag(start,dx,dy,modifiers=0) {
      if (touch) await fingers("touchStart",[start]);else await mouse("mousePressed",...start,{button:"left",buttons:1,modifiers});
      for(let i=1;i<=5;i++) {
        const x=start[0]+dx*i/5,y=start[1]+dy*i/5;
        if (touch) await fingers("touchMove",[[x,y]]);else await mouse("mouseMoved",x,y,{button:"left",buttons:1,modifiers});
      }
      if(touch) await fingers("touchEnd",[]);else await mouse("mouseReleased",start[0]+dx,start[1]+dy,{button:"left"});
      await settle();
    }
    await click("#deliverySend");await until(()=>evaluate("squareFleetInspection().history.length===1"),"dispatched route");
    await click("#fleetPause");
    await click(touch?'[data-mode="plan"]':'[data-mode="orbit"]');
    const baseline=await fit(), original=await scene();
    assert.equal(original.mode,touch?"plan":"orbit");
    const surface=await evaluate(`(()=>{const r=document.getElementById("map").getBoundingClientRect();
      for(const fy of [.68,.8,.57])for(const fx of [.78,.69,.24]){
        const x=r.left+fx*r.width,y=r.top+fy*r.height;
        if([0,-35,35].every(d=>document.elementFromPoint(x+d,y)?.tagName==="CANVAS"))return [x,y];
      }return null;})()`);
    assert.ok(surface,"Expected an off-centre map surface for the gesture");
    const [x,y]=surface, ground=coordinates(baseline,surface);
    let destination=surface;
    if(touch){
      await fingers("touchStart",[[x-25,y]]);await fingers("touchStart",[[x-25,y],[x+25,y]]);
      for(let i=1;i<=5;i++)await fingers("touchMove",[[x-25-2*i,y+i],[x+25+5*i,y+i]]);
      destination=[x+7.5,y+5];await fingers("touchEnd",[]);
    }else await mouse("mouseWheel",x,y,{deltaX:0,deltaY:-170});
    const zoomed=await until(async()=>{const s=await scene();return span(s.corners)>span(baseline)*1.05&&s;},"zoom grew map");
    const anchorError=distance(project(zoomed.corners,ground),destination);
    assert.ok(anchorError<2.5,"Point under zoom anchor moved by "+anchorError+" px");
    await drag(surface,-25,19);
    const shifted=await scene(), moved=project(shifted.corners,ground);
    assert.ok(distance(moved,[destination[0]-25,destination[1]+19])<3,"Drag did not translate the floor by the pointer delta");
    assert.equal(shifted.department,original.department);
    const restored=await fit();
    assert.ok(baseline.every((p,i)=>distance(p,restored[i])<1.5),"Fit did not restore the initial overview: "+JSON.stringify({baseline,restored}));
    const pin=await evaluate(`(()=>{for(const e of document.querySelectorAll("[data-fleet-actor]")){
      if(e.dataset.fleetActor===squareFleetInspection().selected)continue;const r=e.getBoundingClientRect(), x=r.left+r.width/2,y=r.top+r.height/2;
      if(e.contains(document.elementFromPoint(x,y)))return {id:e.dataset.fleetActor,p:[x,y]};
    }return null})()`);
    assert.ok(pin);await drag(pin.p,23,16);
    assert.equal((await scene()).selected,original.selected,"Dragging a pin activated it");
    const afterPin=await scene();
    assert.ok(distance(afterPin.corners[0],[restored[0][0]+23,restored[0][1]+16])<3,"Dragging from a pin did not pan");
    await fit();await tap(pin.p);
    assert.equal((await scene()).selected,pin.id,"Tapping the vehicle must still select it");
    await click("#mapZoomIn");await mapInView();assert.ok(span((await scene()).corners)>span(baseline)*1.05);
    await click("#mapZoomOut");await mapInView();
    assert.ok(Math.abs(span((await scene()).corners)-span(baseline))<2);
    if(!touch){
      const initialRotation = await evaluate("squareInspection().cameraQuaternion");
      await drag(surface,32,-12,8);
      const rotated = await evaluate("squareInspection().cameraQuaternion");
      assert.ok(rotated.some((v,i)=>Math.abs(v-initialRotation[i])>.02),"Shift drag did not orbit in 3D");
      await fit();
      await evaluate("document.getElementById('world').focus({preventScroll:true})");await key("ArrowRight",39);await settle();
      assert.ok(distance((await scene()).corners[0],baseline[0])>5,"Arrow key did not pan the map");
      await key("=",187);await settle();assert.ok(span((await scene()).corners)>span(baseline)*1.05,"Keyboard zoom in");
      await key("-",189);await settle();assert.ok(Math.abs(span((await scene()).corners)-span(baseline))<2,"Keyboard zoom out");
      await key("Home",36);await settle();
      assert.ok((await scene()).corners.every((p,i)=>distance(p,baseline[i])<1.5),"Home did not fit the full map");
    }
    const final=await fit(), state=await scene();
    assert.equal(state.selected,pin.id);assert.deepEqual(state.assignments,original.assignments);
    assert.ok(final.every((p,i)=>distance(p,baseline[i])<1.5));
    console.log("PASS",width+"×"+height,original.mode,touch?"two-finger pinch + touch pan":"pointer-centred wheel + mouse and keyboard pan",
      "anchor error "+anchorError.toFixed(2)+" px, pin tap, drag and fit");
  }
  assert.deepEqual(exceptions,[]);
});
