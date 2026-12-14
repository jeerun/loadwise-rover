// Exercise the real hosted route and the normal clamped animation loop.
// node operator_ui/check_rack_carrier_desk.mjs chromium|webkit URL OUTPUT [WIDTHxHEIGHT]
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {testClock} from "./fleet_review_clock.mjs";

const [engine,root,out,size="1440x900"]=process.argv.slice(2);
assert.ok(out&&root.endsWith("/"),"Expected engine, URL with trailing slash, output and optional viewport");
const [width,height]=size.split("x").map(Number);
const touch=width<900 && engine!=="firefox";
const runner=createRequire(import.meta.url)("playwright")[engine];
const sha=b=>createHash("sha256").update(b).digest("hex");
const browser=await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const report={schema:"loadwise-browser-handoff-check/1",engine,version:browser.version(),width,height,touch,
  scope:"Interactive browser kinematics. Fixed animation timestamps. No QNX connection or contact simulation.",
  root,errors:[],images:{},events:[],started_utc:new Date().toISOString()};
const item="F-N2-L3-B5", desk="#rackRelay ",cell=slot=>desk+'[data-slot="'+slot+'"]';
await mkdir(out,{recursive:true});
const page=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
const manifest=async()=>{
  const r=await page.request.get(new URL("manifest.json",root).href);
  assert.ok(r.ok());return sha(await r.body());
};
const assets=new Set(), names=["factory-relay.js","relay-rollers.js","relay-freight.js","relay-balance.js"];
page.on("pageerror",e=>report.errors.push(e.stack||e.message));
page.on("response",res=>{
  const {pathname,hostname}=new URL(res.url());
  if(res.status()===404 && ["127.0.0.1","localhost"].includes(hostname) && pathname==="/api/square/status")return;
  if(res.status()>=400)report.errors.push(res.status()+" "+pathname);
  if(names.includes(pathname.split("/").at(-1)))assets.add(pathname.split("/").at(-1));
});
page.on("request",r=>{if(!["GET","HEAD"].includes(r.method()))report.errors.push("Unexpected "+r.method()+" "+new URL(r.url()).pathname);});
const click=s=>touch?page.locator(s).tap():page.locator(s).click();
const text=s=>page.locator(s).innerText();
const state=()=>page.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery);
const stock=()=>page.evaluate(()=>window.shippingRackMap.rack.snapshot().slots.filter(s=>s.cargo_id).length);
async function capture(name){
  const bytes=await page.screenshot({type:"jpeg",quality:94,path:join(out,name+".jpg")});
  report.images[name]=sha(bytes);
  // A composited canvas can go blank even when WebGL readback and all
  // buttons are functional. Inspect the browser screenshot, including CSS.
  if(await page.isVisible("#rackRelay[open]")){
    const rect=await page.locator("#rackRelay .relayViewport").boundingBox();
    const score=await page.evaluate(async ({bytes,rect})=>{
      const image=new Image();image.src="data:image/jpeg;base64,"+bytes;
      await image.decode();
      const c=document.createElement("canvas");
      c.width=84;c.height=52;
      const ctx=c.getContext("2d");
      ctx.drawImage(image,rect.x+.12*rect.width,rect.y+.24*rect.height,.76*rect.width,.46*rect.height,
        0,0,c.width,c.height);
      const raw=ctx.getImageData(0,0,c.width,c.height).data, bins=new Map();
      for(let i=0;i<raw.length;i+=4){
        const k=(raw[i]>>4)*256+(raw[i+1]>>4)*16+(raw[i+2]>>4);
        bins.set(k,(bins.get(k)??0)+1);
      }
      return {colours:bins.size,flat:Math.max(...bins.values())/(c.width*c.height)};
    },{bytes:bytes.toString("base64"),rect});
    assert.ok(score.colours>18&&score.flat<.81,name+" blank lens "+JSON.stringify(score));
    (report.imageChecks??={})[name]=score;
  }
  const overflow=await page.evaluate(()=>[document.documentElement,...document.querySelectorAll("#rackRelay[open],#rackRelay .relayBody,#rackRelay .relaySide")]
    .filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>[el.id||el.className,el.scrollWidth,el.clientWidth]));
  assert.deepEqual(overflow,[],name+" width overflow "+JSON.stringify(overflow));
  assert.deepEqual(report.errors,[]);
}
const advance=async seconds=>{
  const end=await page.evaluate(t=>window.opticsClock.target+=Math.round(t*1000),seconds);
  await page.waitForFunction(t=>Math.abs(window.opticsClock.stamp-t)<1e-5,end,{timeout:95000});
};
async function sample(target,phase){
  const before=await state();
  assert.equal(await page.inputValue("#fleetRate"),"12");
  assert.ok(target>before.elapsed_s);
  await advance((target-before.elapsed_s)/12);
  const s=await state();
  assert.equal(s.phase,phase,phase+" at "+s.elapsed_s);
  report.events.push({phase,seconds:s.elapsed_s,owner:s.owner,mast:s.cart.mast_m,carton:s.cart.cargo_center_xyz_m});
  return s;
}
// A view change must preserve the owner, physical coordinates and clock.
// Verify the projected carton and the scene after the render, independently
// of button labels. Nothing in the desk may leave the secondary lighting on.
async function closeUp(name) {
  const command=desk+"[data-magnify]",before=await state();
  const projection=async()=>page.evaluate(async()=>{
    await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
    const {T,world}=window.fleetVehicleCameraScene();
    const view=document.querySelector("#rackRelay .relayFrame");
    const lens=window.rackRelayCamera(view.clientWidth,view.clientHeight);
    const job=window.factoryWorkcells.inspection().direct_delivery;
    const p=new T.Vector3(...job.cart.cargo_center_xyz_m);
    const distance=lens.position.distanceTo(p);
    return {centre:p.project(lens).toArray(),distance,
      stale:world.getObjectByName("Shipping F / receiving light")?.visible,
      panels:world.getObjectByName("Outbound E / court cladding")?.geometry.attributes.position.count,
      lamps:world.children.filter(o=>o.isLight).map(o=>[o.intensity,o.color.getHex(),...o.position.toArray()])};
  });
  const wide=await projection();
  assert.equal(wide.stale,false);
  assert.ok(wide.panels>=12);
  await click(command);
  assert.equal(await page.getAttribute(command,"aria-pressed"),"true");
  const detail=await projection();
  assert.equal(detail.stale,false);
  assert.ok(detail.distance<wide.distance,name+" not closer");
  assert.ok(detail.centre.every(n=>Number.isFinite(n)&&Math.abs(n)<1));
  assert.deepEqual(detail.lamps,wide.lamps);
  await capture(name);
  await click(command);
  assert.equal(await page.getAttribute(command,"aria-pressed"),"false");
  assert.deepEqual(await projection(),wide);
  assert.deepEqual(await state(),before);
}
async function overview(name){
  await click(desk+"[data-lens]");
  await page.waitForFunction(()=>document.querySelector("#rackRelay .relayRoadPath").hasAttribute("d"));
  assert.equal(await text(desk+"[data-lens]"),"Follow box");
  assert.ok(await page.isHidden(desk+"[data-magnify]"));
  assert.deepEqual(await page.locator(desk+".relayPoint text").allTextContents(),[item.slice(2),"Handoff","West"]);
  assert.ok((await page.getAttribute(desk+".relayRoadPath","d")).length>500);
  await capture(name);
  await click(desk+"[data-lens]");
  assert.equal(await text(desk+"[data-lens]"),"Whole map");
}
try {
  report.manifest=await manifest();
  await page.addInitScript(testClock);
  await page.goto(root);
  await page.waitForFunction(()=>window.opticsClock?.matched>2&&document.documentElement.dataset.factoryEquipment==="ready"&&
    !document.querySelector("[data-loadwise-intro]"));
  assert.equal(assets.size,0,"Relay must not delay first paint");
  assert.equal(await stock(),30);
  const cameras=()=>page.evaluate(()=>document.getElementById("fleetCameras")?.childElementCount);
  const original=await cameras();
  await capture("map");
  await click("#deliveryRelay");
  await page.waitForSelector("#rackRelay[open]");
  await page.waitForFunction(()=>window.fleetVehicleCameraScene().world.getObjectByName("F-RT/fork")?.children.length>0);
  assert.deepEqual([...assets].sort(),names.sort());
  await click(desk+'[data-rack="N1"]');
  await click(cell("F-N1-L1-B2"));
  assert.match(await text(desk+"[data-bay]"),/^F-N1-L1-B2/);
  await click(desk+'[data-rack="N2"]');
  await click(cell(item));
  assert.equal(await text(desk+"[data-net]"),"12 kg");
  assert.equal(await text(desk+"[data-stack]"),"16 kg");
  assert.equal(await text(desk+"[data-gross]"),"36 kg");
  await capture("choose");
  await click(desk+".relayEvidence summary");
  const proof=await page.locator(desk+".relayEvidence tbody tr").evaluateAll(rows=>
    rows.map(row=>Array.from(row.cells,c=>c.textContent)));
  assert.deepEqual(proof,[
    ["1.50 s","2.832 m","0.65","0.00","0.00"],
    ["13.72 s","0.455 m","0.65","0.65","0.00"],
    ["15.08 s","0.455 m","0.65","0.65","0.64"]
  ]);
  await page.locator(desk+".relayEvidence table").scrollIntoViewIfNeeded();
  await capture("qnx");
  await click(desk+".relayEvidence summary");
  await page.locator(desk+"[data-rack]").first().scrollIntoViewIfNeeded();
  await overview("plan");
  await click(desk+"[data-start]");
  await advance(.5);
  assert.ok((await state()).elapsed_s>0);
  await click(desk+"[data-pause]");
  const held=await state();
  await advance(1.2);
  assert.deepEqual(await state(),held,"Pause did not freeze both vehicles");
  await click(desk+"[data-pause]");
  await page.selectOption(desk+"[data-rate]","4");
  await page.selectOption(desk+"[data-rate]","12");
  const lifted=await sample(73,"extract");
  assert.equal(lifted.owner,"F-RT");
  assert.ok(lifted.cart.mast_m>lifted.height_m&&lifted.cart.on_forks);
  assert.equal(await stock(),29);
  await capture("lift");
  await closeUp("lift-detail");
  await click(desk+"[data-close]");
  assert.equal(await cameras(),original,"Lost the fleet camera controls");
  assert.ok(await page.isVisible("#trackRackRelay"));
  await click("#trackRackRelay");
  assert.equal((await state()).unit_id,item);
  const turn=await sample(128,"turn");
  assert.ok(turn.cart.mast_m<=turn.travel_mast_m+1e-8);
  const loaded=await sample(148.2,"release");
  assert.ok(loaded.seated&&!loaded.clear&&!loaded.released&&!loaded.cart.on_forks);
  assert.equal(loaded.owner,"PT1");
  assert.ok(await page.isDisabled(desk+"[data-start]"));
  await capture("handoff");
  await closeUp("handoff-detail");
  const handoff=await sample(178,"check");
  assert.ok(handoff.clear&&handoff.seated&&!handoff.released);
  assert.equal(handoff.feeder.carrying_id,item);
  await advance(1.5);
  assert.deepEqual(await state(),handoff,"A wait must never release the vehicle");
  await capture("release");
  await click(desk+"[data-start]");
  // Check the actual moving lens relative to PT1, including both corners
  // and the door lintel. Do not alter the clock or the registered truck pose.
  const crossing=[];
  for(let sec=180;sec<=206;sec++){
    const s=await sample(sec,"transit");
    assert.equal(s.feeder.carrying_id,item);
    const pose=await page.evaluate(()=>{
      const el=document.querySelector("#rackRelay .relayFrame");
      const lens=window.rackRelayCamera(el.clientWidth,el.clientHeight);
      const {T}=window.fleetVehicleCameraScene();
      const job=window.factoryWorkcells.inspection().direct_delivery;
      const cargo=new T.Vector3(...job.cart.cargo_center_xyz_m);
      const f=job.feeder;
      const offset=lens.position.clone().sub(new T.Vector3(f.x_m,f.y_m,.55));
      return {q:lens.quaternion.toArray(),offset:offset.toArray(),projection:cargo.project(lens).toArray()};
    });
    assert.ok(pose.projection.every(x=>Number.isFinite(x)&&Math.abs(x)<1),"Lost the carton at "+sec);
    const prev=crossing.at(-1);
    if(prev){
      const dot=prev.q.reduce((n,x,i)=>n+x*pose.q[i],0);
      assert.ok(2*Math.acos(Math.min(1,Math.abs(dot)))<.55,"Abrupt angle change at "+sec);
      assert.ok(Math.hypot(...pose.offset.map((x,i)=>x-prev.offset[i]))<1.8,"Abrupt camera cut at "+sec);
    }
    crossing.push({sec,...pose});
    if([185,186,189,202].includes(sec))await capture("door-"+sec);
  }
  report.crossing=crossing;
  const carrier=await sample(222,"transit");
  assert.ok(carrier.released&&carrier.feeder.station_m>0);
  await capture("carrier");
  await closeUp("carrier-detail");
  await overview("route");
  const landed=await sample(275,"setdown");
  assert.ok(landed.feeder.speed_m_s===0);
  await capture("west");
  await closeUp("west-detail");
  const delivered=await sample(282,"delivered");
  assert.equal(delivered.owner,"West receiving");
  assert.equal(delivered.feeder.carrying_id,null);
  assert.equal(delivered.board_xyz_m[2],0);
  await capture("arrived");
  const downloading=page.waitForEvent("download");
  await click(desk+"[data-log]");
  const file=await downloading;
  const ticket=JSON.parse(await readFile(await file.path(),"utf8"));
  assert.equal(ticket.unit_id,item);
  assert.equal(ticket.transport_kg,36);
  assert.equal(ticket.authority,"browser kinematics");
  assert.equal(ticket.schema,"loadwise-browser-relay/1");
  assert.deepEqual(ticket.events,delivered.events);
  await file.saveAs(join(out,"receipt.json"));
  report.ticket=file.suggestedFilename();
  await click(desk+"[data-start]");
  assert.equal(await state(),null);
  assert.equal(await stock(),29);
  assert.ok(await page.isDisabled(cell(item)));
  assert.equal(await page.evaluate(()=>window.factoryWorkcells.inspection().west_receipts.length),1);
  await click(desk+'[data-rack="N1"]');
  await click(cell("F-N1-L1-B1"));
  await click(desk+"[data-start]");
  assert.equal((await state()).phase,"return");
  assert.equal((await state()).board_xyz_m,null);
  await advance(.8);
  assert.equal((await state()).feeder.carrying_id,null);
  await capture("next");
  if(touch)await click(desk+"[data-close]");else await page.keyboard.press("Escape");
  await page.waitForSelector("#trackRackRelay");
  assert.equal(await cameras(),original);
  await capture("resume");
  assert.equal(await manifest(),report.manifest);
  report.pass=true;
  await writeFile(join(out,"check.json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",engine,size,report.ticket,report.manifest);
} catch(error) {
  await page.screenshot({path:join(out,"error.jpg")}).catch(()=>{});
  console.error("browser errors",report.errors.slice(0,3),await state().then(s=>[s?.phase,s?.elapsed_s]).catch(()=>null));
  throw error;
} finally {
  await browser.close();
}
