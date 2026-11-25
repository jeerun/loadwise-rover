// Exercise the shipped analog stick with trusted Chrome touch points, a mouse and keyboard.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,target,outArg]=process.argv.slice(2);
const canonical=path.resolve("submission/Factory-Square.html");
const source=target&&!/^https?:/.test(target)?path.resolve(target):canonical;
const location=target&&/^https?:/.test(target)?target:pathToFileURL(source).href+"#drive";
const folder=path.resolve(outArg||"results/endurance-review/factory-square/joystick");
const sha=b=>createHash("sha256").update(b).digest("hex");
const page=sha(await readFile(source)),norm=s=>Math.hypot(s.stick_x,s.stick_y);
const schema="loadwise-square-analog-control/1";
function neutral(s){return s.stick_x===0&&s.stick_y===0;}
function bend(s,direction){
  assert.ok(s.heading*direction>.05 && s.steering*direction>.12 && (s.y-1.5)*direction>.009,"Travel and wheel steering did not curve together");
  assert.ok(s.stick_x*direction<-.2 && s.stick_y>.25 && s.x>39.7);
  const curve=s.heading/Math.hypot(s.x-39.6,s.y-1.5);
  assert.ok(curve*direction>.04);
}
function verify(p){
  assert.equal(p.schema,schema);assert.equal(p.page_sha256,page);
  for(const v of [p.desktop,p.phone]){
    assert.ok(v.pad[0]>=65&&v.pad[1]>=65 && v.brake_visible && v.pad_visible && v.fits_page);
  }
  assert.ok(p.desktop.mouse_engaged.active && p.desktop.mouse_engaged.stick_y>.25);
  assert.ok(neutral(p.desktop.mouse_released));
  assert.ok(p.deadzone.active && neutral(p.deadzone) && p.deadzone.speed===0 && p.deadzone.x===39.6);
  assert.ok(p.partial.stick_y>.15&&p.partial.stick_y<.65&&p.partial.speed>.24);
  assert.ok(p.full.stick_y>.96&&p.full.speed>p.partial.speed+.45&&p.full.x>p.partial.x);
  assert.ok(neutral(p.coasting)&&p.coasting.speed<p.full.speed&&p.coasting.speed>.04);
  assert.ok(p.at_rest.speed===0 && neutral(p.at_rest));
  assert.ok(p.reverse.stick_y<-.65&&p.reverse.speed<-.25&&p.reverse.x<39.59);
  bend(p.left,1);bend(p.right,-1);
  assert.ok(p.outside.captured && Math.abs(norm(p.outside)-1)<.01);
  assert.ok(neutral(p.cancelled)&&!p.cancelled.active);
  assert.ok(p.two_fingers.down>=2&&p.two_fingers.brake&&!p.two_fingers.active&&neutral(p.two_fingers)
            && p.two_fingers.speed===0,"Second contact did not interlock propulsion and engage the separate brake");
  assert.ok(!p.after_both_up.brake && neutral(p.after_both_up)&&p.after_both_up.speed===0);
  assert.ok(p.resumed.active&&p.resumed.speed>.20);
  assert.ok(neutral(p.reset)&&p.reset.speed===0&&p.reset.x===39.6);
  assert.ok(p.auto_before_takeover.mission==="auto"&&p.auto_before_takeover.route_seq>0&&p.auto_before_takeover.speed>.15);
  assert.ok(p.manual_takeover.mission==="manual"&&p.manual_takeover.stick_x<-.2&&p.manual_takeover.steering>.08);
  assert.ok(p.trusted.pointerdown>=8&&p.trusted.pointercancel>=1&&p.trusted.gotpointercapture>=5,JSON.stringify(p.trusted));
  assert.deepEqual(p.errors,[]);
}
async function checkSaved(){
  const record=JSON.parse(await readFile(path.join(folder,"check.json")));
  verify(record);
  for(const [name,size] of [["desktop",[1360,850]],["phone",[390,844]]]){
    const pic=await readFile(path.join(folder,name+".jpg"));
    assert.equal(sha(pic),record.images[name+".jpg"]);assert.deepEqual(record[name].viewport,size);
    assert.equal(pic.readUInt16BE(0),0xffd8);
  }
  console.log("PASS analog steering, proportional speed, trusted two-finger brake, pointer capture/cancel, desktop and phone.");
}
if(python==="--check"){await checkSaved();process.exit(0);}
if(!python||!chrome)throw Error("Supply Python and Chrome, optionally source URL/file and an output folder, or use --check.");
await mkdir(folder,{recursive:true});
const p={schema,page_sha256:page,mode:"Human-driven browser practice",images:{}};
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  p.browser=info.product;
  const phone=[390,844],desktop=[1360,850];
  async function open(viewport,mobile){
    const [width,height]=viewport;
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:5});
    await cdp("Page.navigate",{url:"about:blank"});
    await until(()=>evaluate("location.href==='about:blank'"),"fresh operator session");
    await cdp("Page.navigate",{url:location});
    await until(()=>evaluate("document.querySelector('#pilot')?.open && document.querySelector('#pilotStick') && document.querySelector('#pilot')?.dataset.sceneDepth==='true'"),"photographic factory driving");
    return evaluate(`(()=>{
      const stick=document.querySelector('#pilotStick'),brake=document.querySelector('[data-drive=brake]');
      const r=stick.getBoundingClientRect(),b=brake.getBoundingClientRect();
      const on=v=>v.width>0&&v.height>0&&v.left>=0&&v.top>=0&&v.bottom<=innerHeight+1&&v.right<=innerWidth+1;
      const logs={pointerdown:0,pointercancel:0,gotpointercapture:0},ids=new Set();
      window.stickWitness={logs,ids,padId:-1};
      for(const kind of ['pointerdown','pointercancel','pointerup','lostpointercapture','gotpointercapture'])
        addEventListener(kind,e=>{
          if(!e.isTrusted)return;
          if(kind in logs)logs[kind]++;
          if(kind==='pointerdown'){ids.add(e.pointerId);if(stick.contains(e.target))window.stickWitness.padId=e.pointerId;}
          if(kind==='pointerup'||kind==='pointercancel')ids.delete(e.pointerId);
        },true);
      return {viewport:[innerWidth,innerHeight],pad:[r.width,r.height],pad_visible:on(r),brake_visible:on(b),fits_page:document.documentElement.scrollWidth<=innerWidth+1};
    })()`);
  }
  const state=()=>evaluate(`(()=>{
    const vehicle=document.querySelector('#pilot').dataset,pad=document.querySelector('#pilotStick'),axes=pad.dataset;
    return {x:+vehicle.x,y:+vehicle.y,heading:+vehicle.heading,speed:+vehicle.speed,steering:+vehicle.steering,
      mission:vehicle.mission,route_seq:+vehicle.routeSeq,
      stick_x:+axes.x,stick_y:+axes.y,active:axes.active==='true',captured:pad.hasPointerCapture(window.stickWitness.padId),
      down:window.stickWitness.ids.size,brake:document.querySelector('[data-drive=brake]').getAttribute('aria-pressed')==='true'};
  })()`);
  const wait=(predicate,label)=>until(async()=>{const s=await state();return predicate(s)?s:false},label,8000);
  async function photo(name){
    const data=await cdp("Page.captureScreenshot",{format:"jpeg",quality:92,fromSurface:true});
    const bytes=Buffer.from(data.data,"base64");await writeFile(path.join(folder,name+".jpg"),bytes);p.images[name+".jpg"]=sha(bytes);
  }
  async function geometry(){
    return evaluate(`(()=>{
      const s=document.querySelector('#pilotStick'),k=s.querySelector('[data-stick-knob]'),r=s.getBoundingClientRect(),b=document.querySelector('[data-drive=brake]').getBoundingClientRect();
      return {x:r.left+r.width/2,y:r.top+r.height/2,travel:Number(s.dataset.travelPx)||(r.width-k.getBoundingClientRect().width)/2-5,
        edge:r.right,brakeX:b.left+b.width/2,brakeY:b.top+b.height/2};
    })()`);
  }
  let g;
  const point=(horizontal,forward,id=11)=>({x:g.x+horizontal*g.travel,y:g.y-forward*g.travel,id,radiusX:5,radiusY:5});
  const touch=(type,points)=>cdp("Input.dispatchTouchEvent",{type,touchPoints:points});
  const down=()=>touch("touchStart",[point(0,0)]);
  const move=(x,y)=>touch("touchMove",[point(x,y)]);
  const up=()=>touch("touchEnd",[]);
  async function reset(){
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",code:"KeyR",key:"r",windowsVirtualKeyCode:82});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",code:"KeyR",key:"r",windowsVirtualKeyCode:82});
    return wait(s=>s.x===39.6&&s.speed===0&&neutral(s),"restart returned to neutral");
  }
  p.desktop=await open(desktop,false);g=await geometry();
  await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x:g.x,y:g.y,button:"left",buttons:1,clickCount:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:g.x+.3*g.travel,y:g.y-.68*g.travel,button:"left",buttons:1});
  p.desktop.mouse_engaged=await wait(s=>s.active&&s.stick_y>.25,"mouse response");await photo("desktop");
  await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:g.x,y:g.y,button:"left",buttons:0,clickCount:1});
  p.desktop.mouse_released=await wait(neutral,"mouse neutral");
  p.phone=await open(phone,true);g=await geometry();await reset();
  await down();await move(.038,.035);p.deadzone=await wait(s=>s.active&&neutral(s),"radial deadzone");
  await move(0,.52);p.partial=await wait(s=>s.active&&s.speed>.48&&s.speed<.85,"partial throttle");
  await move(0,1.12);p.full=await wait(s=>s.speed>1.34&&s.stick_y>.96,"full throttle");await up();
  p.coasting=await wait(s=>neutral(s)&&s.speed<p.full.speed-.08&&s.speed>.04,"coasting after release");
  p.at_rest=await wait(s=>s.speed===0,"neutral coast to rest");
  await reset();await down();await move(0,-.94);
  p.reverse=await wait(s=>s.speed<-.32&&s.x<39.57,"negative throttle changes world position");await up();
  for(const [key,axis,sign] of [["left",-.64,1],["right",.64,-1]]){
    await reset();await down();await move(axis,.68);
    p[key]=await wait(s=>s.heading*sign>.065&&(s.y-1.5)*sign>.011,"signed world curvature "+key);
    if(key==="left")await photo("phone");await up();
  }
  await reset();await down();await touch("touchMove",[{x:g.edge+36,y:g.y-14,id:11}]);
  p.outside=await wait(s=>s.captured&&norm(s)>.98,"out-of-bounds contact retained");
  await touch("touchCancel",[]);p.cancelled=await wait(s=>neutral(s)&&!s.active,"real touchcancel");
  await reset();await down();await move(0,.93);await wait(s=>s.speed>.7,"forward before emergency brake");
  await touch("touchStart",[point(0,.93),{id:27,x:g.brakeX,y:g.brakeY,radiusX:5,radiusY:5}]);
  p.two_fingers=await wait(s=>s.down>=2&&s.brake&&neutral(s)&&s.speed===0,"independent brake with two fingers");
  await up();p.after_both_up=await wait(s=>s.down===0&&!s.brake&&neutral(s),"released both contacts");
  await down();await move(0,.77);p.resumed=await wait(s=>s.speed>.2,"fresh touch resumes after brake");
  p.reset=await reset();await up();
  const send=await evaluate("(()=>{const r=document.querySelector('#pilotDispatch').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2,id:31}})()");
  await touch("touchStart",[send]);await up();
  p.auto_before_takeover=await wait(s=>s.mission==="auto"&&s.speed>.15,"recorded route admission starts the vehicle");
  await down();await move(-.68,.55);
  p.manual_takeover=await wait(s=>s.mission==="manual"&&s.steering>.08,"joystick overrides automatic delivery");
  await up();
  p.trusted=await evaluate("window.stickWitness.logs");p.errors=exceptions;
});
verify(p);await writeFile(path.join(folder,"check.json"),JSON.stringify(p,null,2)+"\n");await checkSaved();
