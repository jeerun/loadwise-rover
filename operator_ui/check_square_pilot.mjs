// Exercise the public driver's controls through Chromium's keyboard and touch inputs.
import assert from "node:assert/strict";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {resolve, join} from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser, until} from "./chromium.mjs";

const [python,chrome,target,outDir]=process.argv.slice(2);
const file=resolve("submission/Factory-Square.html");
const hash=b=>createHash("sha256").update(b).digest("hex");
const local=resolve("results/endurance-review/factory-square/driving");
if(python==="--check"){
  const receipt=JSON.parse(await readFile(join(local,"practice.json")));
  assert.equal(receipt.page_sha256,hash(await readFile(file)));
  for(const n of ["desktop","phone"])assert.equal(receipt[n+"_sha256"],hash(await readFile(join(local,n+".jpg"))));
  assert.ok(receipt.arrival.complete==="true" && receipt.returnTrip.x<46.0 && receipt.touch.x>39.9);
  assert.equal(receipt.boundary.blocked,"true");assert.equal(receipt.reset.speed,"0.000");assert.equal(receipt.errors.length,0);
  console.log("PASS browser practice receipt, real input and source binding.");process.exit(0);
}
if(!python||!chrome)throw Error("Provide Python, Chromium, optional public front-page URL and output directory.");
const dir=outDir?resolve(outDir):local;
const saved={schema:"loadwise-square-driving/1",mode:"Browser kinematic driving practice",url:target||"file:Factory-Square.html#drive",page_sha256:hash(await readFile(file))};
await mkdir(dir,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  saved.browser=info.product;
  const key=(code,down)=>cdp("Input.dispatchKeyEvent",{type:down?"keyDown":"keyUp",code,key:code==="Space"?" ":code.slice(-1).toLowerCase(),windowsVirtualKeyCode:code==="Space"?32:code.charCodeAt(3)});
  const state=()=>evaluate("({...document.querySelector('#pilot').dataset})");
  const waitState=(fn,msg)=>until(async()=>{const p=await state();return fn(p)?p:false;},msg,90000);
  const capture=async n=>{const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});const b=Buffer.from(data,"base64");
    saved[n+"_sha256"]=hash(b);await writeFile(join(dir,n+".jpg"),b);};
  const size=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await size(1440,900,false);
  await cdp("Page.navigate",{url:target||pathToFileURL(file).href+"#drive"});
  if(target){
    await until(()=>evaluate("!!document.querySelector('a[href*=\"Factory-Square.html#drive\"]')"),"anonymous judge front door");
    saved.lenses={};
    for(const lens of ["court","scout","square"]){
      await evaluate("document.querySelector('[data-lens="+lens+"]').click()");
      saved.lenses[lens]=await until(()=>evaluate("(()=>{const im=document.querySelector('#plate');return im.complete&&im.naturalWidth===3840&&new URL(im.src).pathname.endsWith('/"+lens+".jpg')?[im.naturalWidth,im.naturalHeight]:false})()"),"anonymous 4K "+lens);
      assert.deepEqual(saved.lenses[lens],[3840,2160]);
    }
    await evaluate("document.querySelector('video').load()");
    saved.reel_s=await until(()=>evaluate("document.querySelector('video').duration||false"),"public shipping film");
    assert.ok(Math.abs(saved.reel_s-18.76)<.06);
    await evaluate("document.querySelector('a[href*=\"Factory-Square.html#drive\"]').click()");
  }
  await until(()=>evaluate("document.querySelector('#pilot')?.open && Number(document.querySelector('#pilot').dataset.x)>39"),"ready driver");
  if(target)saved.driving_navigation=await evaluate("(()=>{const n=performance.getEntriesByType('navigation')[0];return {elapsed_ms_until_check:Math.round(performance.now()),encoded_bytes:n.encodedBodySize,decoded_bytes:n.decodedBodySize}})()");
  assert.equal(+(await state()).x,39.6);await capture("desktop");
  await key("KeyW",true);await waitState(p=>+p.x>44.5,"cross the shipping shutter");
  // Approach the marked point at low speed to brake inside the dock tolerance.
  await key("KeyW",false);await waitState(p=>+p.x>45.6||+p.speed<.1,"approach shipping");
  if(+(await state()).x<45.98){await key("KeyW",true);await waitState(p=>+p.x>=45.98,"align with bay");await key("KeyW",false);}
  await key("Space",true);saved.arrival=await waitState(p=>p.complete==="true","park the carrier at Shipping F");await key("Space",false);
  await evaluate("document.querySelector('#pilotDestination').value='dispatch'; document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
  await key("KeyW",true);saved.returnTrip=await waitState(p=>+p.x<45.9,"depart back to Dispatch");await key("KeyW",false);
  await click("resetPilot");await key("KeyA",true);await key("KeyW",true);saved.boundary=await waitState(p=>p.blocked==="true","stop at the aisle boundary");await key("KeyA",false);await key("KeyW",false);
  await click("resetPilot");saved.reset=await state();assert.equal(+saved.reset.speed,0);assert.equal(+saved.reset.x,46.3);
  await click("leavePilot");assert.ok(await evaluate("!document.querySelector('#pilot').open && document.querySelector('#map #world')!==null"));
  await size(390,844,true);await cdp("Emulation.setTouchEmulationEnabled",{enabled:true});
  await click("takeControl");await evaluate("document.querySelector('#pilotDestination').value='shipping'; document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
  const touchPoint=await evaluate("(()=>{const r=document.querySelector('[data-drive=forward]').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
  await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[touchPoint]});saved.touch=await waitState(p=>+p.x>39.93,"phone touch acceleration");
  await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await waitState(p=>+p.speed===0,"release pedal");
  assert.ok(await evaluate("document.querySelector('#pilot').scrollWidth<=innerWidth+1"));await capture("phone");
  await click("leavePilot");
  if(target){
    assert.equal(await evaluate("document.querySelector('#liveDesk').hidden"),true);
    saved.public_authority=await evaluate("squareInspection().authority");assert.equal(saved.public_authority,"RECORDED_QNX");
    assert.ok(await evaluate("!!squareInspection().seq && document.querySelector('#wireDownload').href.startsWith('blob:')"));
  }
  saved.errors=exceptions;assert.deepEqual(exceptions,[]);
});
await writeFile(join(dir,"practice.json"),JSON.stringify(saved,null,2)+"\n");
console.log("PASS shipping dock, return, steering boundary, reset, touch, recorded-map restoration.",saved.arrival.x,saved.touch.x);
