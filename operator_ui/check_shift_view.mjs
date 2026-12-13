// Optional pre-release test. The site itself does not ship Playwright.
// node operator_ui/check_shift_view.mjs chromium|webkit|firefox URL OUTPUT [WIDTHxHEIGHT ...]
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {testClock} from "./fleet_review_clock.mjs";

const [engine,root,dir,...screens]=process.argv.slice(2);
const runner=createRequire(import.meta.url)("playwright")[engine];
assert.ok(runner && dir && root.endsWith("/"),"Pass a browser, the site root with its trailing slash, and an output directory");
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const recorded=JSON.parse(await readFile(new URL("../results/web-sweep/one-map/domain-session.json",import.meta.url)));
const ids=recorded.orders.map(row=>row[0]);
const manifest=async()=>{
  const r=await fetch(new URL("manifest.json",root),{cache:"no-store"});
  assert.ok(r.ok);
  return digest(new Uint8Array(await r.arrayBuffer()));
};
const report={browser:engine,views:[],errors:[],writes:[]};

// Sample the composited PNG. A bright WebGL drawing buffer alone can hide
// a lost presentation surface after a resize. Exclude buttons and gauges.
async function imageStats({png,selector}) {
  const bitmap=await createImageBitmap(new Blob([Uint8Array.from(atob(png),c=>c.charCodeAt(0))],{type:"image/png"}));
  const canvas=document.createElement("canvas");
  canvas.width=innerWidth;canvas.height=innerHeight;
  const ctx=canvas.getContext("2d");
  ctx.drawImage(bitmap,0,0,innerWidth,innerHeight);
  bitmap.close();
  const {data}=ctx.getImageData(0,0,innerWidth,innerHeight);
  const {left,top,right,bottom,width,height}=document.querySelector(selector).getBoundingClientRect();
  let count=0,light=0;
  for(let y=Math.ceil(top+4);y<bottom-4;y+=7)for(let x=Math.ceil(left+4);x<right-4;x+=7){
    if(y<0||x<0||x>=innerWidth||y>=innerHeight)continue;
    if(document.elementFromPoint(x,y)?.closest("button,#motionMonitor,#fleetCameraPreviews,#mapCaption,#mapNavigation,.truckMotionControl"))continue;
    const i=(y*innerWidth+x)*4;
    count++;
    if(data[i]+data[i+1]+data[i+2]>320)light++;
  }
  return {width,height,count,light};
}

function mapTargets() {
  return [...document.querySelectorAll("#fleetLayer button,#fleetCameraPreviews button,#fleetCameraBrowse,#railPin,#fleetMapTruckStop")]
    .filter(el=>el.getClientRects().length).map(el=>{
      const {x,y,width,height}=el.getBoundingClientRect();
      const hit=document.elementFromPoint(x+width/2,y+height/2);
      const name=el.id || el.dataset.fleetActor || el.dataset.fleetStation || "cam-"+el.dataset.cameraPreview;
      return {name,x,y,width,height,hit:el.contains(hit)};
    });
}
function verifyTargets(list,width,height) {
  const expected=[...ids,...ids.map(v=>"cam-"+v),"storage","packing","shipping","service","dispatch","conveyor",
    "rackFloorPin","packingFloorPin","fleetMapTruckStop","fleetCameraBrowse","railPin"];
  assert.deepEqual(list.map(t=>t.name).sort(),expected.sort());
  for(const [i,a] of list.entries()){
    assert.ok(a.hit && a.x>=0 && a.y>=0 && a.x+a.width<=width && a.y+a.height<=height,"Obscured "+a.name);
    if(a.name.startsWith("cam-"))assert.ok(a.width>=44&&a.height>=44,"Small tile "+a.name);
    for(const b of list.slice(i+1)){
      const dx=Math.min(a.x+a.width,b.x+b.width)-Math.max(a.x,b.x);
      const dy=Math.min(a.y+a.height,b.y+b.height)-Math.max(a.y,b.y);
      assert.ok(dx<=0||dy<=0,a.name+" covers "+b.name);
    }
  }
}

async function exercise(browser,width,height) {
  const size=width+"x"+height;
  const touch=width<1080 && engine!=="firefox";
  const page=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
  page.setDefaultTimeout(40000);
  page.on("pageerror",e=>report.errors.push(e.message));
  page.on("request",r=>{if(r.method()!=="GET")report.writes.push(r.method())});
  const click=s=>touch?page.locator(s).tap():page.locator(s).click();
  const state=()=>page.evaluate(()=>squareFleetInspection());
  const advance=async t=>{
    await page.evaluate(time=>{window.opticsClock.target=1000+time*1000},t);
    await page.waitForFunction(time=>Math.abs(squareFleetInspection().time_s-time)<1e-6,t);
  };
  const run={width,height,touch,pictures:{},views:[]};
  const frame=async (tag,selector)=>{
    const name=size+"-"+tag;
    const png=await page.screenshot();
    const data=await page.evaluate(imageStats,{png:png.toString("base64"),selector});
    const bytes=await page.screenshot({type:"jpeg",quality:91,path:join(dir,name+".jpg")});
    assert.ok(data.count>100 && data.light>data.count*.04,"Missing painted surface "+name+" "+JSON.stringify(data));
    run.pictures[name]={...data,jpg_sha256:digest(bytes)};
  };
  const sample=async (selector,id)=>{
    await page.waitForFunction(({selector,id})=>{
      const c=document.querySelector(selector),sample=JSON.parse(c?.dataset.cameraSample||"null");
      return c?.dataset.cameraStatus==="ready" && sample?.vehicle===id && Math.abs(sample.elapsed_s-squareFleetInspection().time_s)<1e-6;
    },{selector,id});
    return page.locator(selector).evaluate(el=>JSON.parse(el.dataset.cameraSample));
  };
  await page.addInitScript(testClock);
  await page.goto(root,{waitUntil:"domcontentloaded"});
  await page.waitForFunction(()=>document.documentElement.dataset.factoryEquipment==="ready"&&!document.querySelector("[data-loadwise-intro]"));
  await page.evaluate(()=>document.fonts.ready);
  await page.selectOption("#fleetRate","1");
  await click("#dispatchShift");
  await page.locator("#dispatchConfirm").waitFor();
  assert.equal((await state()).history.length,0);
  await click("#dispatchConfirm");
  await page.waitForFunction(()=>document.querySelectorAll(".motionFleetRow").length===5);
  await click("#mapSizeToggle");
  await advance(8);
  const initial=await state();
  run.orders=initial.history.map(h=>[h.vehicle,h.to,h.seq,h.decision,h.mode,h.run_id]);
  assert.deepEqual(run.orders,recorded.orders);
  const waitMap=async()=>{
    for(const id of ids)await sample('[data-camera-preview="'+id+'"] canvas',id);
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
    const actual=await page.evaluate(()=>[innerWidth,innerHeight]);
    assert.deepEqual(actual,[width,height],"Native fullscreen changed the test viewport");
    const list=await page.evaluate(mapTargets);
    verifyTargets(list,width,height);
    return list;
  };
  run.targets=(await waitMap()).map(t=>t.name);
  await frame("floor","#world");
  await click("[data-mode=plan]");
  await page.locator("#world").waitFor({state:"hidden"});
  await click("[data-mode=orbit]");
  await page.locator("#world").waitFor();
  await waitMap();
  for(const id of ids){
    const tile='[data-camera-preview="'+id+'"]';
    const small=await sample(tile+" canvas",id);
    await click(tile);
    const big=await sample("#fleetCameraPicture",id);
    for(const k of ["vehicle","elapsed_s","eye_m","forward","xy_m","heading_rad"])assert.deepEqual(big[k],small[k],id+" "+k);
    const box=await page.locator("#fleetCameraPicture").boundingBox();
    assert.ok(box && box.width>=300 && box.height>=140,"Lens bounds "+id+" "+JSON.stringify(box));
    assert.ok(await page.locator("#fleetCameraMonitor #motionMonitor[open]").isVisible());
    assert.ok(await page.locator("#fleetCameraMonitor #fleetWireConsole").isVisible());
    if(id==="forklift-2")await frame("forklift","#fleetCameraPicture");
    run.views.push({id,box,time:big.elapsed_s,eye:big.eye_m});
    await click("#fleetCameraBack");
    await waitMap();
  }
  const final=await state();
  for (const k of ["time_s","history","vehicles","station_inventory"])assert.deepEqual(final[k],initial[k],k);
  await frame("return","#world");
  await click("#mapSizeToggle");
  await page.locator(".mapExpanded").waitFor({state:"detached"});
  assert.equal((await state()).history.length,5);
  await page.close();
  report.views.push(run);
  console.log(engine,size,"PASS",run.targets.length,"map targets",run.views.length,"mounted lenses");
}

await mkdir(dir,{recursive:true});
report.manifest_sha256=await manifest();
const defaults=engine==="firefox" ? ["1280x720","844x390","1440x900"] :
  ["320x640","390x844","568x320","667x375","844x390","1280x720","1440x900"];
for (const size of screens.length?screens:defaults) {
  const [width,height]=size.split("x").map(Number);
  const options={};
  if(engine==="chromium" && process.env.CHROME_PATH) options.executablePath=process.env.CHROME_PATH;
  // Gecko enters native fullscreen on the headless display. Match the display
  // itself to the viewport so the PNG and hit tests cover the very same area.
  if(engine==="firefox") options.env={...process.env,MOZ_HEADLESS_WIDTH:String(width),MOZ_HEADLESS_HEIGHT:String(height)};
  const browser=await runner.launch(options);
  try {
    report.version=browser.version();
    await exercise(browser,width,height);
  } finally {
    await browser.close();
  }
}
assert.deepEqual(report.errors,[]);
assert.deepEqual(report.writes,[]);
assert.equal(await manifest(),report.manifest_sha256);
await writeFile(join(dir,"receipt.json"),JSON.stringify(report,null,2)+"\n");
